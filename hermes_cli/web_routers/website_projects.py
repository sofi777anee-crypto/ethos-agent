"""Isolated Website Builder projects for the web dashboard.

Projects live below HERMES_HOME/website-projects and never share the managed
files root. Builds are bounded subprocesses and deployment is hidden behind a
small provider interface. Secrets are read only from environment variables.
"""
from __future__ import annotations

import json
import asyncio
import os
import re
import shutil
import subprocess
import time
import uuid
import base64
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse

from hermes_cli.config import get_hermes_home
from hermes_cli.web_routers.website_task_orchestrator import run_task
from hermes_cli.web_routers import website_job_queue

router = APIRouter()
_PROJECT_ID = re.compile(r"^[a-f0-9]{16,64}$")
_ALLOWED_STATUS = {"Draft", "Generating", "Building", "Paused", "Preview ready", "Deploying", "Published", "Failed"}
_MAX_PROJECT_BYTES = 25 * 1024 * 1024
_BUILD_TIMEOUT = 90
_LLM_TIMEOUT = 300
_GENERATED_TEXT_SUFFIXES = {
    ".html", ".htm", ".css", ".scss", ".sass", ".less", ".js", ".mjs", ".cjs",
    ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".astro", ".json", ".map", ".md",
    ".txt", ".xml", ".svg", ".webmanifest", ".yaml", ".yml", ".toml",
}
_GENERATED_TEXT_FILENAMES = {"readme", "robots.txt", "sitemap.xml", "manifest"}
_RECOVERED_ROOTS: set[str] = set()


def _root() -> Path:
    root = (get_hermes_home() / "website-projects").resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    _recover_interrupted_projects(root)
    return root


def _project_dir(project_id: str) -> Path:
    if not _PROJECT_ID.fullmatch(project_id):
        raise HTTPException(400, "Invalid project id")
    root = _root()
    target = (root / project_id).resolve()
    if target.parent != root:
        raise HTTPException(400, "Invalid project path")
    return target


def _safe_file(project: Path, relative: str) -> Path:
    relative = str(relative or "").replace("\\", "/").strip("/")
    if not relative or relative.startswith(".") or ".." in relative.split("/"):
        raise HTTPException(400, "Invalid project file path")
    target = (project / "source" / relative).resolve()
    source = (project / "source").resolve()
    if source not in target.parents or target == source:
        raise HTTPException(400, "Invalid project file path")
    if target.suffix.lower() in {".env", ".pem", ".key"} or target.name.startswith(".env"):
        raise HTTPException(400, "Sensitive files are not allowed")
    return target


def _read_meta(project: Path) -> dict[str, Any]:
    try:
        return json.loads((project / "project.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise HTTPException(404, "Website project not found")


def _owner_id(request: Request) -> str:
    session = getattr(request.state, "session", None)
    return str(getattr(session, "user_id", "") or "").strip() or "local"


def _require_owned(project: Path, request: Request) -> dict[str, Any]:
    meta = _read_meta(project)
    if str(meta.get("owner_id") or "local") != _owner_id(request):
        raise HTTPException(404, "Website project not found")
    return meta


def _write_meta(project: Path, meta: dict[str, Any]) -> None:
    target = project / "project.json"
    # Multiple background transitions can persist the same project concurrently. A shared
    # temporary pathname lets one writer replace the other writer's file before its own
    # replace(), producing an intermittent FileNotFoundError and a visible HTTP 500.
    temporary = project / f".project.json.{uuid.uuid4().hex}.tmp"
    try:
        temporary.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def _run_persisted_job(project: Path, kind: str, instruction: str) -> None:
    """Resume a persisted website job using the same bounded operations as the router."""
    meta = _read_meta(project)
    try:
        if kind == "generate":
            engine, generated = run_task(project, instruction, _generate_site_files)
            for relative, content in generated["files"].items():
                target = _safe_file(project, relative)
                target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            meta.update(status="Draft", name=str(generated.get("name") or meta.get("name"))[:80], prompt=instruction[:1000], agent_summary=str(generated.get("summary") or "")[:500], routing_engine=engine, updated_at=time.time(), last_error=None)
        elif kind == "build":
            source = project / "source"
            package = source / "package.json"
            if package.exists():
                subprocess.run(["npm", "run", "build", "--if-present"], cwd=source, capture_output=True, text=True, timeout=_BUILD_TIMEOUT, check=True, env={"PATH": os.environ.get("PATH", ""), "NODE_ENV": "production"})
            output = source / "dist" if (source / "dist").is_dir() else source
            version = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"
            shutil.copytree(output, project / "versions" / version)
            meta["versions"] = [*meta.get("versions", []), version][-10:]
            meta["active_version"] = version
            meta.update(status="Preview ready", updated_at=time.time(), last_error=None)
        elif kind == "deploy":
            result = StaticDeploymentProvider().deploy(project, str(meta.get("id") or project.name))
            meta.update(status="Published", published_url=result.url, deployment_id=result.deployment_id, updated_at=time.time(), last_error=None)
        else:
            raise RuntimeError(f"Unsupported persisted website job: {kind}")
    except subprocess.TimeoutExpired:
        meta.update(status="Failed", last_error="The resumed website job timed out.", updated_at=time.time())
        raise RuntimeError("Website job timed out") from None
    except (subprocess.CalledProcessError, OSError, RuntimeError) as exc:
        meta.update(status="Failed", last_error=str(exc)[-4000:], updated_at=time.time())
        raise
    finally:
        _write_meta(project, meta)


def _recover_interrupted_projects(root: Path) -> None:
    """Restore jobs interrupted by a process restart instead of leaving them stuck.

    The queue is process-local, so the durable project metadata is the source of
    truth across restarts. Jobs with enough persisted intent are re-enqueued;
    legacy/incomplete records are marked retryable instead of staying stuck.
    """
    root_key = str(root)
    if root_key in _RECOVERED_ROOTS:
        return
    _RECOVERED_ROOTS.add(root_key)
    try:
        projects = list(root.iterdir())
    except OSError:
        return
    interrupted = {"Generating", "Building", "Deploying"}
    for project in projects:
        if not project.is_dir():
            continue
        metadata = project / "project.json"
        try:
            meta = json.loads(metadata.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            continue
        if meta.get("status") not in interrupted or not meta.get("job_id"):
            continue
        kind = str(meta.get("job_kind") or "")
        instruction = str(meta.get("job_instruction") or "")
        if kind in {"generate", "build", "deploy"} and (kind != "generate" or instruction):
            job = website_job_queue.enqueue(
                str(meta.get("id") or project.name),
                str(meta.get("owner_id") or "local"),
                kind,
                lambda p=project, k=kind, i=instruction: _run_persisted_job(p, k, i),
            )
            meta["job_id"] = job.id
            try:
                _write_meta(project, meta)
            except OSError:
                continue
            continue
        meta.update(
            status="Failed",
            last_error="The background worker restarted before this job completed; retry the operation.",
            updated_at=time.time(),
            job_id=None,
        )
        try:
            _write_meta(project, meta)
        except OSError:
            continue


def _default_files(prompt: str) -> dict[str, str]:
    title = (prompt or "موقع جديد").strip()[:80] or "موقع جديد"
    return {
        "index.html": f'''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><link rel="stylesheet" href="style.css"></head><body><main class="hero"><p class="eyebrow">موقعك الجديد</p><h1>{title}</h1><p>هذه معاينة أولية قابلة للتعديل من خلال المحادثة.</p><a href="#services">اكتشف المزيد</a></main><section id="services" class="card"><h2>الخدمات</h2><p>أضف أقسامك ومحتواك من خلال طلب طبيعي.</p></section><script src="script.js"></script></body></html>''',
        "style.css": "*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;color:#12233f;background:#f5f8fc}.hero{min-height:65vh;display:grid;place-content:center;padding:3rem; background:linear-gradient(135deg,#102a43,#2364aa);color:white}.hero h1{font-size:clamp(2.5rem,8vw,6rem);max-width:900px;margin:.3em 0}.hero p{font-size:1.15rem;max-width:620px}.eyebrow{letter-spacing:.12em;text-transform:uppercase;opacity:.7}.hero a{display:inline-block;width:max-content;margin-top:1.5rem;padding:.8rem 1.2rem;border-radius:999px;background:#fff;color:#163c69;text-decoration:none;font-weight:700}.card{max-width:900px;margin:-3rem auto 5rem;padding:3rem;border-radius:24px;background:#fff;box-shadow:0 20px 50px #102a431c}",
        "script.js": "document.querySelectorAll('a[href^=\"#\"]').forEach(a=>a.addEventListener('click',e=>{e.preventDefault();document.querySelector(a.getAttribute('href'))?.scrollIntoView({behavior:'smooth'})}))",
    }


def _current_source(project: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for path in (project / "source").rglob("*"):
        if path.is_file() and path.stat().st_size <= 80_000:
            files[str(path.relative_to(project / "source")).replace(os.sep, "/")] = path.read_text(encoding="utf-8", errors="replace")
    return files


def _validate_generated_files(files: Any) -> dict[str, str]:
    if not isinstance(files, list) or not files:
        raise RuntimeError("The website agent returned no files")
    result: dict[str, str] = {}
    total = 0
    for item in files:
        if not isinstance(item, dict):
            raise RuntimeError("The website agent returned an invalid file")
        relative = str(item.get("path") or "")
        content = item.get("content")
        if not isinstance(content, str) or len(content.encode("utf-8")) > 1_000_000:
            raise RuntimeError("The website agent returned an oversized file")
        target = Path(relative)
        if not relative or target.is_absolute() or ".." in target.parts or target.parts[0] in {".", "node_modules", "dist"}:
            raise RuntimeError("The website agent returned an unsafe path")
        if target.suffix.lower() not in _GENERATED_TEXT_SUFFIXES and target.name.lower() not in _GENERATED_TEXT_FILENAMES:
            raise RuntimeError("The website agent returned an unsupported file type")
        total += len(content.encode("utf-8"))
        if total > 8 * 1024 * 1024:
            raise RuntimeError("The website agent returned too much content")
        result[relative.replace("\\", "/")] = content
    if "index.html" not in result and not any(path.startswith("src/") for path in result):
        raise RuntimeError("The website agent must return an entry page")
    return result


def _generate_site_files(prompt: str, existing: dict[str, str]) -> dict[str, Any]:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Website generation is not configured on this server")
    for attempt in range(2):
        try:
            from openai import OpenAI
            # Use the preconfigured Hermes OpenAI-compatible client. It reads the
            # proxy base URL and auth configuration from the runtime environment;
            # passing a manually reconstructed base URL can drop proxy auth headers.
            client = OpenAI(timeout=_LLM_TIMEOUT)
            response = client.chat.completions.create(
                model=os.getenv("HERMES_WEBSITE_BUILDER_MODEL", "gpt-5-mini"),
                messages=[
                    {"role": "system", "content": "You are Hermes Website Builder. Generate a complete, polished, responsive website from the user's brief. Return only JSON matching the schema. Prefer self-contained HTML, CSS, and JS with no external network dependencies. Preserve useful existing files when editing. Never include secrets, environment files, node_modules, or binary assets."},
                    {"role": "user", "content": json.dumps({"brief": prompt, "existing_files": existing}, ensure_ascii=False)},
                ],
                max_completion_tokens=12000,
                response_format={"type": "json_schema", "json_schema": {"name": "website_project", "strict": True, "schema": {"type": "object", "properties": {"name": {"type": "string"}, "summary": {"type": "string"}, "files": {"type": "array", "items": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"], "additionalProperties": False}}}, "required": ["name", "summary", "files"], "additionalProperties": False}}},
            )
            content = response.choices[0].message.content or "{}"
            result = json.loads(content)
            result["files"] = _validate_generated_files(result.get("files"))
            return result
        except RuntimeError:
            if attempt == 1:
                raise
        except Exception as exc:
            if attempt == 1:
                detail = " ".join(str(exc).split())[:300]
                raise RuntimeError(f"Website generation failed ({type(exc).__name__}): {detail}") from None
    raise RuntimeError("Website generation failed")


@dataclass
class DeploymentResult:
    url: str
    deployment_id: str


class DeploymentProvider:
    def deploy(self, project: Path, project_id: str) -> DeploymentResult:
        raise NotImplementedError


class StaticDeploymentProvider(DeploymentProvider):
    """Deploy a static snapshot through the configured server-side provider."""
    def deploy(self, project: Path, project_id: str) -> DeploymentResult:
        endpoint = os.getenv("STATIC_DEPLOYMENT_API_URL", "https://api.vercel.com").strip().rstrip("/")
        token = os.getenv("STATIC_DEPLOYMENT_TOKEN", "").strip()
        if not token:
            raise RuntimeError("Publishing is not configured on this server")
        meta = _read_meta(project)
        versions = meta.get("versions") or []
        selected_version = _selected_version(meta)
        if not versions or not selected_version:
            raise RuntimeError("Publishing requires a successful build")
        snapshot = (project / "versions" / selected_version).resolve()
        files = []
        total = 0
        for path in snapshot.rglob("*"):
            if not path.is_file():
                continue
            relative = str(path.relative_to(snapshot)).replace(os.sep, "/")
            data = path.read_bytes()
            total += len(data)
            if total > _MAX_PROJECT_BYTES:
                raise RuntimeError("Published project is too large")
            files.append({"file": relative, "data": base64.b64encode(data).decode("ascii"), "encoding": "base64"})
        payload = {"name": f"hermes-{project_id[:16]}", "files": files, "target": "production", "projectSettings": {"framework": None, "buildCommand": None, "installCommand": None, "outputDirectory": "."}}
        request = urllib.request.Request(
            f"{endpoint}/v13/deployments?forceNew=1&skipAutoDetectionConfirmation=1",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 403}:
                raise RuntimeError("Publishing authorization failed") from None
            raise RuntimeError("Publishing request failed") from None
        except (urllib.error.URLError, TimeoutError, ValueError):
            raise RuntimeError("Publishing request failed") from None
        deployment_id = str(result.get("id") or "")
        deployment_url = str(result.get("url") or "").strip()
        state = str(result.get("readyState") or "")
        deadline = time.monotonic() + 90
        while deployment_id and state not in {"READY", "ERROR", "CANCELED"} and time.monotonic() < deadline:
            time.sleep(1)
            status_request = urllib.request.Request(f"{endpoint}/v13/deployments/{deployment_id}", headers={"Authorization": f"Bearer {token}"})
            try:
                with urllib.request.urlopen(status_request, timeout=15) as response:
                    result = json.loads(response.read().decode("utf-8"))
                state = str(result.get("readyState") or "")
                deployment_url = str(result.get("url") or deployment_url).strip()
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError):
                raise RuntimeError("Publishing status could not be verified") from None
        if state != "READY" or not deployment_id or not deployment_url:
            raise RuntimeError("Publishing did not complete")
        return DeploymentResult(url=deployment_url if deployment_url.startswith("http") else f"https://{deployment_url}", deployment_id=deployment_id)


def _selected_version(meta: dict[str, Any]) -> str | None:
    """Return the active version, falling back safely to the newest build."""
    versions = meta.get("versions") or []
    active = str(meta.get("active_version") or "").strip()
    return active if active in versions else (str(versions[-1]) if versions else None)


def _project_summary(project: Path) -> dict[str, Any]:
    meta = _read_meta(project)
    files = sorted(str(path.relative_to(project / "source")).replace(os.sep, "/") for path in (project / "source").rglob("*") if path.is_file())
    return {**{k: meta.get(k) for k in ("id", "name", "prompt", "status", "created_at", "updated_at", "published_url", "versions", "active_version", "last_error", "agent_summary", "job_id")}, "files": files}


@router.get("/api/website-projects")
async def list_projects(request: Request) -> dict[str, Any]:
    projects = []
    for path in sorted(_root().iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if path.is_dir() and (path / "project.json").exists():
            try:
                if str(_read_meta(path).get("owner_id") or "local") == _owner_id(request):
                    projects.append(_project_summary(path))
            except HTTPException:
                continue
    return {"projects": projects}


@router.post("/api/website-projects")
async def create_project(request: Request, body: dict[str, Any]) -> dict[str, Any]:
    prompt = str(body.get("prompt") or "موقع جديد").strip()[:1000]
    name = str(body.get("name") or prompt[:64] or "موقع جديد").strip()[:80]
    project_id = uuid.uuid4().hex
    project = _project_dir(project_id)
    project.mkdir(mode=0o700, parents=True)
    (project / "source").mkdir(mode=0o700)
    (project / "versions").mkdir(mode=0o700)
    files = _default_files(prompt)
    for rel, content in files.items():
        _safe_file(project, rel).write_text(content, encoding="utf-8")
    now = time.time()
    meta = {"id": project_id, "owner_id": _owner_id(request), "name": name, "prompt": prompt, "status": "Draft", "created_at": now, "updated_at": now, "published_url": None, "versions": [], "active_version": None, "last_error": None}
    _write_meta(project, meta)
    return _project_summary(project)


@router.get("/api/website-projects/{project_id}")
async def get_project(request: Request, project_id: str) -> dict[str, Any]:
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    files = []
    for path in (project / "source").rglob("*"):
        if path.is_file():
            files.append(str(path.relative_to(project / "source")))
    return {**_project_summary(project), "files": sorted(files)}


async def _run_generation(project_id: str, instruction: str, owner_id: str, *, background: bool = False) -> dict[str, Any]:
    project = _project_dir(project_id)
    meta = _read_meta(project)
    if str(meta.get("owner_id") or "local") != owner_id:
        raise HTTPException(404, "Website project not found")
    meta.update(status="Generating", updated_at=time.time(), last_error=None)
    _write_meta(project, meta)
    def work() -> None:
        try:
            engine, generated = run_task(project, instruction, _generate_site_files)
            for relative, content in generated["files"].items():
                _safe_file(project, relative).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                _safe_file(project, relative).write_text(content, encoding="utf-8")
            meta.update(status="Draft", name=str(generated.get("name") or meta.get("name"))[:80], prompt=instruction[:1000], agent_summary=str(generated.get("summary") or "")[:500], routing_engine=engine, updated_at=time.time(), last_error=None)
        except asyncio.TimeoutError:
            meta.update(status="Failed", last_error="انتهت مهلة توليد الموقع.", updated_at=time.time())
            raise RuntimeError("Website generation timed out") from None
        except RuntimeError as exc:
            meta.update(status="Failed", last_error=str(exc), updated_at=time.time())
            raise
        finally:
            meta["job_id"] = _read_meta(project).get("job_id") or meta.get("job_id")
            _write_meta(project, meta)
    if background:
        meta["job_kind"] = "generate"
        meta["job_instruction"] = instruction
        _write_meta(project, meta)
        job = website_job_queue.enqueue(project_id, owner_id, "generate", work)
        latest = _read_meta(project)
        latest["job_id"] = job.id
        _write_meta(project, latest)
        return _project_summary(project)
    try:
        await asyncio.to_thread(work)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from None
    return _project_summary(project)


@router.post("/api/website-projects/{project_id}/generate")
async def generate_project(request: Request, project_id: str, body: dict[str, Any]) -> dict[str, Any]:
    instruction = str(body.get("prompt") or body.get("message") or "أنشئ موقعًا احترافيًا").strip()[:4000]
    return await _run_generation(project_id, instruction, _owner_id(request), background=bool(body.get("background")))


@router.post("/api/website-projects/{project_id}/agent-edit")
async def agent_edit_project(request: Request, project_id: str, body: dict[str, Any]) -> dict[str, Any]:
    instruction = str(body.get("message") or body.get("prompt") or "").strip()[:4000]
    if not instruction:
        raise HTTPException(400, "Edit instruction is required")
    return await _run_generation(project_id, instruction, _owner_id(request), background=bool(body.get("background")))


@router.get("/api/website-projects/{project_id}/jobs/{job_id}")
async def get_project_job(request: Request, project_id: str, job_id: str) -> dict[str, Any]:
    project = _project_dir(project_id)
    _require_owned(project, request)
    job = website_job_queue.get(job_id)
    if job is None or job.project_id != project_id or job.owner_id != _owner_id(request):
        raise HTTPException(404, "Job not found")
    return job.as_dict()


@router.post("/api/website-projects/{project_id}/jobs/{job_id}/pause")
async def pause_project_job(request: Request, project_id: str, job_id: str) -> dict[str, Any]:
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    job = website_job_queue.get(job_id)
    if job is None or job.project_id != project_id or job.owner_id != _owner_id(request):
        raise HTTPException(404, "Job not found")
    paused = website_job_queue.pause(job_id)
    if paused is None or paused.status != "paused":
        raise HTTPException(409, "This job is already running and cannot be paused safely")
    meta.update(status="Paused", updated_at=time.time(), last_error=None)
    _write_meta(project, meta)
    return _project_summary(project)


@router.post("/api/website-projects/{project_id}/jobs/{job_id}/resume")
async def resume_project_job(request: Request, project_id: str, job_id: str) -> dict[str, Any]:
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    job = website_job_queue.get(job_id)
    if job is None or job.project_id != project_id or job.owner_id != _owner_id(request):
        raise HTTPException(404, "Job not found")
    website_job_queue.resume(job_id)
    status_by_kind = {"generate": "Generating", "build": "Building", "deploy": "Deploying"}
    meta.update(status=status_by_kind.get(job.kind, "Generating"), updated_at=time.time())
    _write_meta(project, meta)
    return _project_summary(project)


@router.post("/api/website-projects/{project_id}/jobs/{job_id}/retry")
async def retry_project_job(request: Request, project_id: str, job_id: str) -> dict[str, Any]:
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    old = website_job_queue.get(job_id)
    if old is None or old.project_id != project_id or old.owner_id != _owner_id(request):
        raise HTTPException(404, "Job not found")
    if old.status not in {"failed", "paused"}:
        raise HTTPException(409, "Only failed or paused jobs can be retried")
    instruction = str(meta.get("job_instruction") or meta.get("prompt") or "").strip()
    if old.kind == "generate" and not instruction:
        raise HTTPException(409, "The original generation instruction is missing")
    callback = lambda p=project, k=old.kind, i=instruction: _run_persisted_job(p, k, i)
    job = website_job_queue.enqueue(project_id, _owner_id(request), old.kind, callback)
    status_by_kind = {"generate": "Generating", "build": "Building", "deploy": "Deploying"}
    meta.update(status=status_by_kind.get(old.kind, "Generating"), job_id=job.id, updated_at=time.time(), last_error=None)
    _write_meta(project, meta)
    return _project_summary(project)


@router.get("/api/website-projects/{project_id}/files/{file_path:path}")
async def read_project_file(request: Request, project_id: str, file_path: str) -> dict[str, str]:
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    requested_version = str(request.query_params.get("version") or "").strip()
    if requested_version:
        if requested_version not in (meta.get("versions") or []):
            raise HTTPException(404, "Project version not found")
        relative = str(file_path or "").replace("\\", "/").strip("/")
        candidate = Path(relative)
        if not relative or candidate.is_absolute() or ".." in candidate.parts or relative.startswith("."):
            raise HTTPException(400, "Invalid project file path")
        target = (project / "versions" / requested_version / relative).resolve()
        base = (project / "versions" / requested_version).resolve()
        if base not in target.parents:
            raise HTTPException(400, "Invalid project file path")
    else:
        target = _safe_file(project, file_path)
    if not target.is_file():
        raise HTTPException(404, "Project file not found")
    return {"content": target.read_text(encoding="utf-8")}


@router.patch("/api/website-projects/{project_id}/files/{file_path:path}")
async def write_project_file(request: Request, project_id: str, file_path: str, body: dict[str, Any]) -> dict[str, Any]:
    project = _project_dir(project_id)
    _require_owned(project, request)
    target = _safe_file(project, file_path)
    content = body.get("content")
    if not isinstance(content, str) or len(content.encode()) > _MAX_PROJECT_BYTES:
        raise HTTPException(413, "Project file is too large")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    meta = _read_meta(project)
    meta.update(status="Draft", updated_at=time.time(), last_error=None)
    _write_meta(project, meta)
    return _project_summary(project)


@router.post("/api/website-projects/{project_id}/build")
async def build_project(request: Request, project_id: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    source = project / "source"
    meta.update(status="Building", updated_at=time.time(), last_error=None)
    _write_meta(project, meta)
    def work() -> None:
        try:
            package = source / "package.json"
            if package.exists():
                subprocess.run(["npm", "run", "build", "--if-present"], cwd=source, capture_output=True, text=True, timeout=_BUILD_TIMEOUT, check=True, env={"PATH": os.environ.get("PATH", ""), "NODE_ENV": "production"})
            output = source / "dist" if (source / "dist").is_dir() else source
            version = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"
            snapshot = project / "versions" / version
            shutil.copytree(output, snapshot)
            meta["versions"] = [*meta.get("versions", []), version][-10:]
            meta["active_version"] = version
            meta.update(status="Preview ready", updated_at=time.time(), last_error=None)
        except subprocess.TimeoutExpired:
            meta.update(status="Failed", last_error="انتهت مهلة البناء.", updated_at=time.time())
        except subprocess.CalledProcessError as exc:
            meta.update(status="Failed", last_error=(exc.stderr or exc.stdout or "فشل البناء")[-4000:], updated_at=time.time())
        except OSError as exc:
            meta.update(status="Failed", last_error=str(exc)[-4000:], updated_at=time.time())
        finally:
            meta["job_id"] = _read_meta(project).get("job_id") or meta.get("job_id")
            _write_meta(project, meta)
    if body and body.get("background"):
        meta["job_kind"] = "build"
        meta["job_instruction"] = ""
        _write_meta(project, meta)
        job = website_job_queue.enqueue(project_id, _owner_id(request), "build", work)
        latest = _read_meta(project)
        latest["job_id"] = job.id
        _write_meta(project, latest)
        return _project_summary(project)
    work()
    return _project_summary(project)


@router.get("/api/website-projects/{project_id}/preview/{file_path:path}")
async def preview_project(request: Request, project_id: str, file_path: str = "index.html") -> FileResponse:
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    if meta.get("status") not in {"Preview ready", "Published", "Deploying"}:
        raise HTTPException(409, "Build the project before previewing it")
    selected_version = _selected_version(meta)
    base = project / "versions" / selected_version if selected_version else project / "source"
    relative = str(file_path or "index.html").replace("\\", "/")
    if not relative or ".." in relative.split("/") or relative.startswith("."):
        raise HTTPException(400, "Invalid preview path")
    target = (base / relative).resolve()
    if base.resolve() not in target.parents or not target.is_file():
        raise HTTPException(404, "Preview file not found")
    return FileResponse(target)


@router.post("/api/website-projects/{project_id}/deploy")
async def deploy_project(request: Request, project_id: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    if meta.get("status") not in {"Preview ready", "Published"}:
        raise HTTPException(409, "Build the project before publishing it")
    meta.update(status="Deploying", updated_at=time.time())
    _write_meta(project, meta)
    def work() -> None:
        try:
            result = StaticDeploymentProvider().deploy(project, project_id)
            meta.update(status="Published", published_url=result.url, deployment_id=result.deployment_id, updated_at=time.time(), last_error=None)
        except RuntimeError as exc:
            meta.update(status="Failed", last_error=str(exc), updated_at=time.time())
            raise RuntimeError("Publishing is not configured on this server") from exc
        finally:
            meta["job_id"] = _read_meta(project).get("job_id") or meta.get("job_id")
            _write_meta(project, meta)
    if body and body.get("background"):
        meta["job_kind"] = "deploy"
        meta["job_instruction"] = ""
        _write_meta(project, meta)
        job = website_job_queue.enqueue(project_id, _owner_id(request), "deploy", work)
        latest = _read_meta(project)
        latest["job_id"] = job.id
        _write_meta(project, latest)
        return _project_summary(project)
    try:
        work()
    except RuntimeError:
        raise HTTPException(503, "Publishing is not configured on this server") from None
    return _project_summary(project)


@router.post("/api/website-projects/{project_id}/rollback")
async def rollback_project(request: Request, project_id: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    versions = meta.get("versions") or []
    requested = str((body or {}).get("version") or "").strip()
    if requested not in versions:
        raise HTTPException(404, "Version not found")
    meta.update(status="Preview ready", updated_at=time.time(), last_error=None)
    meta["active_version"] = requested
    _write_meta(project, meta)
    return _project_summary(project)
