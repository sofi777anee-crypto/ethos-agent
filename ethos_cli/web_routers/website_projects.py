"""Isolated Website Builder projects for the web dashboard.

Projects live below ETHOS_HOME/website-projects and never share the managed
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
import threading
import time
import uuid
import base64
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse

from ethos_cli.config import get_ethos_home
from ethos_cli.web_routers.website_task_orchestrator import run_task
from ethos_cli.web_routers import website_job_queue
from ethos_cli.web_routers.website_browser_verifier import verify_preview, verify_published
from ethos_cli.web_routers.tool_registry import execute_tool
from ethos_cli.subscription_store import PLANS, get_state
from ethos_cli.web_routers.subscriptions import _safe_subject_home, _subject

router = APIRouter()
_PROJECT_ID = re.compile(r"^[a-f0-9]{16,64}$")
_ALLOWED_STATUS = {"Draft", "Generating", "Building", "Paused", "Preview ready", "Deploying", "Published", "Failed"}
_MAX_PROJECT_BYTES = 25 * 1024 * 1024
_BUILD_TIMEOUT = 90
_MAX_BROWSER_REPAIR_ATTEMPTS = 1
_LLM_TIMEOUT = 30
_GENERATED_TEXT_SUFFIXES = {
    ".html", ".htm", ".css", ".scss", ".sass", ".less", ".js", ".mjs", ".cjs",
    ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".astro", ".json", ".map", ".md",
    ".txt", ".xml", ".svg", ".webmanifest", ".yaml", ".yml", ".toml",
}
_GENERATED_TEXT_FILENAMES = {"readme", "robots.txt", "sitemap.xml", "manifest"}
_RECOVERED_ROOTS: set[str] = set()


def _root() -> Path:
    root = (get_ethos_home() / "website-projects").resolve()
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
    unresolved = project / "source" / relative
    source = (project / "source").resolve()
    for parent in (source / relative).parents:
        if parent == source:
            break
        if parent.is_symlink():
            raise HTTPException(400, "Symlinked project paths are not allowed")
    if unresolved.is_symlink():
        raise HTTPException(400, "Symlinked project paths are not allowed")
    target = unresolved.resolve()
    if source not in target.parents or target == source:
        raise HTTPException(400, "Invalid project file path")
    if target.suffix.lower() in {".env", ".pem", ".key"} or target.name.startswith(".env"):
        raise HTTPException(400, "Sensitive files are not allowed")
    return target


def _reject_source_symlinks(source: Path) -> None:
    """Keep generated workers from reading or copying through symlinks."""
    for path in source.rglob("*"):
        if path.is_symlink():
            raise RuntimeError(f"Symlinked website files are not allowed: {path.name}")


def _read_meta(project: Path) -> dict[str, Any]:
    try:
        return json.loads((project / "project.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise HTTPException(404, "Website project not found")


def _owner_id(request: Request) -> str:
    session = getattr(request.state, "session", None)
    if session is not None:
        return str(getattr(session, "user_id", "") or "").strip() or "local"
    ticket_identity = getattr(request.state, "preview_ticket_identity", None)
    return str((ticket_identity or {}).get("user_id") or "local").strip() or "local"


def _require_website_creation(request: Request) -> None:
    """Require an active account entitlement before changing a website project."""
    subject_id, _subject_type = _subject(request)
    state = get_state(_safe_subject_home(subject_id), subject_id)
    plan = PLANS.get(state.plan)
    if (
        state.status not in {"active", "trialing"}
        or plan is None
        or "website_creation" not in plan.get("features", ())
    ):
        raise HTTPException(status_code=403, detail="website_creation subscription feature required")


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


def _run_persisted_job(project: Path, kind: str, instruction: str, cancel_event: threading.Event | None = None) -> None:
    """Resume a persisted website job using the same bounded operations as the router."""
    meta = _read_meta(project)
    subscription_subject_id = str(meta.get("owner_id") or "local")
    subscription_session_id = f"website:{meta.get('id') or project.name}:recovered"
    try:
        if kind == "generate":
            engine, generated = run_task(
                project, instruction, _generate_site_files, cancel_event=cancel_event,
                subscription_subject_id=subscription_subject_id,
                subscription_session_id=subscription_session_id,
            )
            for relative, content in generated["files"].items():
                target = _safe_file(project, relative)
                target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            meta.update(status="Draft", name=str(generated.get("name") or meta.get("name"))[:80], prompt=instruction[:1000], agent_summary=str(generated.get("summary") or "")[:500], generation_fallback=bool(generated.get("fallback")), routing_engine=engine, project_manifest=generated.get("manifest") or _infer_project_manifest(generated["files"]), updated_at=time.time(), last_error=None)
        elif kind == "build":
            source = project / "source"
            _reject_source_symlinks(source)
            package = source / "package.json"
            if package.exists():
                subprocess.run(["npm", "run", "build", "--if-present"], cwd=source, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=_BUILD_TIMEOUT, check=True, env={"PATH": os.environ.get("PATH", ""), "NODE_ENV": "production"})
            output = source / "dist" if (source / "dist").is_dir() else source
            _verify_preview_output(output)
            source_manifest = _infer_project_manifest({path: content for path, content in _current_source(project).items() if not path.startswith("dist/")})
            source_manifest["output_directory"] = "dist" if output == source / "dist" else "."
            meta["project_manifest"] = source_manifest
            version = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"
            _copy_version_snapshot(source, output, project / "versions" / version)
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
        # The queue owns the transient job id. Do not leave a completed worker
        # looking active after a restart or after a successful retry.
        meta["job_id"] = None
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
            if meta.get("job_id"):
                if website_job_queue.claim_interrupted(str(meta["job_id"])) is False:
                    continue
            job = website_job_queue.enqueue(
                str(meta.get("id") or project.name),
                str(meta.get("owner_id") or "local"),
                kind,
                lambda cancel_event, p=project, k=kind, i=instruction: _run_persisted_job(p, k, i, cancel_event),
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


def _fallback_brand_name(prompt: str) -> str:
    """Extract a safe, user-facing brand name for the deterministic fallback."""
    text = " ".join(str(prompt or "").split())
    patterns = (
        r"(?:named|called|اسم(?:ه|ها)?|اسمه)\s+([A-Za-z][A-Za-z0-9 &'’-]{1,48})",
        r"(?:named|called|اسم(?:ه|ها)?|اسمه)\s+([\u0600-\u06ff][\u0600-\u06ff\s]{1,38})",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            candidate = re.split(r"\s*(?:,|؛|،|with|with a|مع|بتصميم|and)\b", match.group(1), maxsplit=1, flags=re.IGNORECASE)[0].strip(" .:؛،,")
            if 2 <= len(candidate) <= 50:
                return candidate
    return "موقعك الجديد"


def _fallback_cafe_files(prompt: str) -> list[dict[str, str]]:
    """Return a brief but semantically aligned cafe fallback when generation is unavailable."""
    brand = escape(_fallback_brand_name(prompt))
    english = bool(re.search(r"\b(?:cafe|coffee|menu|drinks|warm)\b|باللغة\s+الإنجليزية|إنجليزي|انجليزي", prompt, re.IGNORECASE))
    if english:
        html = f'''<!doctype html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{brand} | Coffee &amp; Conversation</title><link rel="stylesheet" href="style.css"></head><body><header><strong>{brand}</strong><nav><a href="#menu">Menu</a><a href="#contact">Contact</a></nav></header><main><section class="hero"><p class="eyebrow">Warm coffee. Slow moments.</p><h1>Welcome to {brand}</h1><p>A cozy neighborhood cafe serving crafted coffee, comforting drinks, and good conversation.</p><a class="btn" href="#menu">Explore the menu</a></section><section id="menu" class="menu"><h2>Drinks menu</h2><div class="grid"><article><h3>House Latte</h3><p>Silky espresso with steamed milk.</p><b>$5.50</b></article><article><h3>Cold Brew</h3><p>Slow-steeped, smooth, and refreshing.</p><b>$4.50</b></article><article><h3>Hot Chocolate</h3><p>Rich cocoa with a soft finish.</p><b>$4.00</b></article></div></section><section id="contact" class="contact"><h2>Come say hello</h2><p>Open daily for your next warm cup and quiet moment.</p><a class="btn" href="mailto:hello@example.com">Contact us</a></section></main><footer>© 2026 {brand}</footer></body></html>'''
        css = '''*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;color:#3b2418;background:#fff8ef;line-height:1.7}header{display:flex;justify-content:space-between;align-items:center;padding:1.2rem 8%;background:#fff8ef}header strong{font-size:1.5rem;color:#7a3e22}nav a{margin-inline-start:1.2rem;color:#5c3828;text-decoration:none}.hero{padding:8rem 8%;background:linear-gradient(135deg,#4b2418,#a7643d);color:#fff}.hero h1{max-width:850px;font-size:clamp(3rem,8vw,7rem);line-height:1.05;margin:.2em 0}.hero p{max-width:650px;font-size:1.2rem}.eyebrow{letter-spacing:.12em;text-transform:uppercase;opacity:.8}.btn{display:inline-block;margin-top:1rem;padding:.8rem 1.2rem;border-radius:999px;background:#f5c27c;color:#3b2418;text-decoration:none;font-weight:700}.menu,.contact{padding:5rem 8%;max-width:1200px;margin:auto}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:1.2rem}.grid article{padding:1.8rem;border-radius:20px;background:#fff;box-shadow:0 12px 35px #5b2e1c18}.grid b{color:#a05532}.contact{margin-top:2rem;border-radius:28px;background:#ead0b1}@media(max-width:700px){.grid{grid-template-columns:1fr}nav a{margin-inline-start:.5rem}}'''
        return [{"path": "index.html", "content": html}, {"path": "style.css", "content": css}]
    files = _fallback_complex_files(prompt, cafe_only=False)
    brand = _fallback_brand_name(prompt)
    return [{"path": item["path"], "content": item["content"].replace("نواة", brand).replace("إدارة مشاريعك بوضوح", "قهوة ومشروبات بلحظات دافئة")} for item in files]


def _fallback_complex_files(prompt: str, cafe_only: bool = True) -> list[dict[str, str]]:
    """Return a useful offline landing page when the model connection is unavailable."""
    if cafe_only and re.search(r"cafe|coffee|menu|drinks|مقهى|قهوة|مشروبات", prompt, re.IGNORECASE):
        return _fallback_cafe_files(prompt)
    html = '''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>نواة | إدارة مشاريعك بوضوح</title><link rel="stylesheet" href="style.css"></head><body><header><strong>نواة</strong><nav><a href="#features">الميزات</a><a href="#pricing">الأسعار</a><a href="#faq">الأسئلة</a><a class="btn" href="#contact">ابدأ مجانًا</a></nav></header><main><section class="hero"><div><span>إدارة أذكى. إنجاز أسرع.</span><h1>اجعل كل مشروع يتحرك إلى الأمام.</h1><p>مساحة عمل عربية تجمع فريقك ومهامك ونتائجك في مكان واحد.</p><a class="btn" href="#contact">ابدأ مجانًا</a></div><aside><small>التقدم هذا الأسبوع</small><b>84%</b><div class="bar"><i></i></div><small>+18% مقارنة بالأسبوع السابق</small></aside></section><section class="stats"><b>12K+<small>مهمة مكتملة</small></b><b>98%<small>رضا العملاء</small></b><b>3.4x<small>سرعة الإنجاز</small></b></section><section id="features"><span>كل ما تحتاجه</span><h2>أدوات بسيطة لفرق طموحة</h2><div class="grid"><article><b>لوحة موحدة</b><p>رؤية واضحة للمهام والمواعيد والمسؤوليات.</p></article><article><b>تعاون فوري</b><p>تعليقات وملفات وتحديثات في سياق العمل.</p></article><article><b>تقارير ذكية</b><p>قرارات أفضل ببيانات سهلة القراءة.</p></article></div></section><section id="pricing"><span>خطط مرنة</span><h2>اختر ما يناسب فريقك</h2><div class="grid"><article><h3>البداية</h3><b>مجاني</b><p>لثلاثة أعضاء ومشروعين.</p></article><article class="featured"><h3>النمو</h3><b>49 ر.س / شهر</b><p>لفرق صغيرة مع تقارير متقدمة.</p></article><article><h3>الاحتراف</h3><b>99 ر.س / شهر</b><p>للمؤسسات مع أذونات كاملة.</p></article></div></section><section id="faq"><h2>أسئلة شائعة</h2><details open><summary>هل يمكن تجربة نواة مجانًا؟</summary><p>نعم، ابدأ دون بطاقة ائتمانية.</p></details><details><summary>هل تعمل على الهاتف؟</summary><p>نعم، التصميم متجاوب.</p></details></section><section id="contact" class="contact"><div><span>لنبدأ</span><h2>جاهز لتنظيم عملك؟</h2></div><form><input placeholder="الاسم الكامل" required><input type="email" placeholder="البريد الإلكتروني" required><button class="btn">أرسل الطلب</button></form></section></main><footer>© 2026 نواة — إدارة مشاريع بوضوح</footer><script src="script.js"></script></body></html>'''
    css = '''*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;color:#102a43;background:#f6fbf9;line-height:1.7}header{position:sticky;top:0;z-index:2;display:flex;justify-content:space-between;align-items:center;padding:1rem 7%;background:#ffffffee;backdrop-filter:blur(12px)}header strong{font-size:1.5rem;color:#087f5b}nav a{margin-inline-start:1rem;color:#24445e;text-decoration:none}.btn{display:inline-block;border:0;border-radius:12px;padding:.7rem 1.2rem;background:#087f5b;color:white!important;text-decoration:none;cursor:pointer}.hero{display:grid;grid-template-columns:1.3fr .7fr;gap:3rem;align-items:center;padding:7rem 7%;background:linear-gradient(135deg,#102a43,#087f5b);color:white}.hero h1{font-size:clamp(2.5rem,6vw,5.5rem);line-height:1.1}.hero aside,article{padding:2rem;border-radius:24px;background:white;color:#102a43;box-shadow:0 20px 60px #102a4322}.hero aside b{display:block;font-size:4rem;color:#087f5b}.bar{height:12px;background:#dcece6;border-radius:99px}.bar i{display:block;width:84%;height:100%;background:#087f5b;border-radius:inherit}.stats,.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:1.3rem}.stats{padding:2rem 7%;background:white;text-align:center}.stats b{font-size:2rem;color:#087f5b}.stats small{display:block;color:#617587;font-size:.9rem}main>section:not(.hero){padding:5rem 7%;max-width:1200px;margin:auto}h2{font-size:clamp(2rem,4vw,3.5rem)}article b{color:#087f5b;font-size:1.3rem}.featured{border:3px solid #36b37e}.contact{margin:2rem 7% 5rem!important;max-width:none!important;display:grid;grid-template-columns:1fr 1fr;background:#102a43;color:white;border-radius:30px}.contact form{display:grid;gap:1rem}.contact input{padding:1rem;border:0;border-radius:10px}footer{text-align:center;padding:2rem;background:#071c2e;color:#b8d3c9}@media(max-width:700px){nav a:not(.btn){display:none}.hero,.contact{grid-template-columns:1fr}.stats,.grid{grid-template-columns:1fr}}'''
    js = "document.querySelector('form')?.addEventListener('submit',e=>{e.preventDefault();alert('شكرًا! سيتواصل معك فريق نواة قريبًا.')});"
    return [{"path":"index.html","content":html},{"path":"style.css","content":css},{"path":"script.js","content":js}]


def _fallback_edit_files(prompt: str, existing: dict[str, str]) -> list[dict[str, str]]:
    """Apply the supported local edit without losing the existing site."""
    files = dict(existing)
    html = files.get("index.html", "")
    if "شهادات" in prompt or "عملاء" in prompt:
        section = '<section id="testimonials" class="testimonials"><span>آراء عملائنا</span><h2>فرق تنجز أكثر مع نواة</h2><div class="grid"><article><p>"أصبح فريقنا يرى الأولويات بوضوح وينجز في وقت أقل."</p><b>سارة — مؤسسة تقنية</b></article><article><p>"واجهة بسيطة، تقارير مفيدة، ونتائج ملموسة من أول أسبوع."</p><b>محمد — مدير عمليات</b></article><article><p>"نواة جمعت كل مشاريعنا في مساحة واحدة سهلة الاستخدام."</p><b>ليان — قائدة فريق</b></article></div></section>'
        if 'id="testimonials"' not in html:
            html = html.replace('<section id="pricing"', section + '<section id="pricing"', 1)
    if "واتساب" in prompt:
        whatsapp = '<a class="whatsapp-float" href="https://wa.me/966500000000" target="_blank" rel="noreferrer" aria-label="تواصل عبر واتساب">واتساب</a>'
        if "whatsapp-float" not in html:
            html = html.replace("</body>", whatsapp + "</body>", 1)
    files["index.html"] = html
    files["style.css"] = files.get("style.css", "") + ".testimonials{padding:4rem 7%;max-width:1200px;margin:auto}.testimonials article{padding:1.5rem;border-radius:20px;background:#fff;box-shadow:0 12px 30px #102a4318}.whatsapp-float{position:fixed;bottom:22px;left:22px;z-index:5;padding:.8rem 1rem;border-radius:999px;background:#25d366;color:#fff;text-decoration:none;font-weight:700;box-shadow:0 8px 24px #102a4344}"
    return [{"path": path, "content": content} for path, content in files.items()]


def _infer_project_manifest(files: dict[str, str]) -> dict[str, Any]:
    """Describe a generated project without constraining its file layout."""
    paths = set(files)
    package_data: dict[str, Any] = {}
    if "package.json" in files:
        try:
            parsed = json.loads(files["package.json"])
            if isinstance(parsed, dict):
                package_data = parsed
        except (TypeError, ValueError):
            package_data = {}
    scripts = package_data.get("scripts") if isinstance(package_data.get("scripts"), dict) else {}
    entry_file = "index.html" if "index.html" in paths else next(
        (path for path in sorted(paths) if path.startswith("src/") and Path(path).suffix.lower() in {".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte"}),
        None,
    )
    project_type = "node" if package_data else ("source" if any(path.startswith("src/") for path in paths) else "static")
    return {
        "project_type": project_type,
        "entry_file": entry_file,
        "build_command": "npm run build" if "build" in scripts else None,
        "output_directory": "dist" if "dist/index.html" in paths else ".",
        "file_count": len(paths),
    }


def _current_source(project: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for path in (project / "source").rglob("*"):
        relative = str(path.relative_to(project / "source")).replace(os.sep, "/")
        if path.is_file() and not relative.startswith("dist/") and path.stat().st_size <= 80_000:
            files[relative] = path.read_text(encoding="utf-8", errors="replace")
    return files


class _LocalReferenceParser(HTMLParser):
    """Collect local HTML asset references without executing generated code."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.references: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if name in {"href", "src"} and value:
                self.references.append(value)


def _verify_preview_output(output: Path) -> None:
    """Reject a preview that cannot resolve its local entry/assets."""
    entry = output / "index.html"
    if not entry.is_file() or entry.stat().st_size == 0:
        raise RuntimeError("Website build did not produce a usable index.html")
    for html_file in output.rglob("*.html"):
        parser = _LocalReferenceParser()
        try:
            parser.feed(html_file.read_text(encoding="utf-8", errors="replace"))
        except Exception as exc:
            raise RuntimeError(f"Website HTML could not be parsed: {html_file.name}") from exc
        for reference in parser.references:
            clean = reference.split("#", 1)[0].split("?", 1)[0].strip()
            if not clean or clean.startswith(("/", "//", "http:", "https:", "mailto:", "tel:", "data:", "javascript:")):
                continue
            target = (html_file.parent / clean).resolve()
            if output.resolve() not in target.parents and target != output.resolve():
                raise RuntimeError(f"Website asset escapes the preview directory: {reference}")
            if not target.is_file():
                raise RuntimeError(f"Website asset is missing: {reference}")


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
    # A website task must never leave the chat in Generating indefinitely. One
    # bounded model attempt is enough; the local fallback can still finish the
    # requested site and move it into the normal build/preview pipeline.
    for attempt in range(1):
        try:
            from openai import OpenAI
            # Use the preconfigured Ethos OpenAI-compatible client. It reads the
            # proxy base URL and auth configuration from the runtime environment;
            # passing a manually reconstructed base URL can drop proxy auth headers.
            # The website job already owns its single bounded attempt. The SDK's
            # default retries can multiply this timeout and leave the queue in
            # Generating far beyond the advertised limit.
            client = OpenAI(timeout=_LLM_TIMEOUT, max_retries=0)
            response = client.chat.completions.create(
                model=os.getenv("ETHOS_WEBSITE_BUILDER_MODEL", "gpt-5-mini"),
                messages=[
                    {"role": "system", "content": "You are Ethos Website Builder. Generate a complete, polished, responsive website from the user's brief. Return only JSON matching the schema. Choose the project structure that fits the brief: a simple static site may use a few files, while an app or complex site should use as many HTML/CSS/JS/TS/Vue/Svelte/source/config files as needed. Preserve useful existing files when editing. Never include secrets, environment files, node_modules, or binary assets."},
                    {"role": "user", "content": json.dumps({"brief": prompt, "existing_files": existing}, ensure_ascii=False)},
                ],
                max_completion_tokens=12000,
                response_format={"type": "json_schema", "json_schema": {"name": "website_project", "strict": True, "schema": {"type": "object", "properties": {"name": {"type": "string"}, "summary": {"type": "string"}, "files": {"type": "array", "items": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"], "additionalProperties": False}}}, "required": ["name", "summary", "files"], "additionalProperties": False}}},
            )
            content = response.choices[0].message.content or "{}"
            result = json.loads(content)
            result["files"] = _validate_generated_files(result.get("files"))
            result["manifest"] = _infer_project_manifest(result["files"])
            return result
        except RuntimeError:
            if attempt == 0:
                raise
        except Exception as exc:
            if attempt == 0:
                if "APIConnectionError" in type(exc).__name__ or "Timeout" in type(exc).__name__ or "Connection error" in str(exc) or "Codex Responses stream" in str(exc):
                    fallback_files = _validate_generated_files(_fallback_edit_files(prompt, existing) if existing else _fallback_complex_files(prompt))
                    return {
                        "name": _fallback_brand_name(prompt),
                        "summary": "تعذر الوصول إلى مولد المواقع؛ تم تجهيز معاينة احتياطية مرتبطة بطلبك ويمكن إعادة التوليد لاحقًا.",
                        "files": fallback_files,
                        "manifest": _infer_project_manifest(fallback_files),
                        "fallback": True,
                    }
                detail = " ".join(str(exc).split())[:300]
                raise RuntimeError(f"Website generation failed ({type(exc).__name__}): {detail}") from None
    raise RuntimeError("Website generation failed")


@dataclass
class DeploymentResult:
    url: str
    deployment_id: str


class DeploymentProvider:
    def deploy(self, project: Path, project_id: str, version: str | None = None) -> DeploymentResult:
        raise NotImplementedError


class StaticDeploymentProvider(DeploymentProvider):
    """Deploy a static snapshot through the configured server-side provider."""
    def deploy(self, project: Path, project_id: str, version: str | None = None) -> DeploymentResult:
        endpoint = os.getenv("STATIC_DEPLOYMENT_API_URL", "https://api.vercel.com").strip().rstrip("/")
        token = os.getenv("STATIC_DEPLOYMENT_TOKEN", "").strip()
        if not token:
            raise RuntimeError("Publishing is not configured on this server")
        meta = _read_meta(project)
        versions = meta.get("versions") or []
        selected_version = version or _selected_version(meta)
        if not versions or not selected_version:
            raise RuntimeError("Publishing requires a successful build")
        snapshot = (project / "versions" / selected_version).resolve()
        files = []
        total = 0
        for path in snapshot.rglob("*"):
            if not path.is_file():
                continue
            relative = str(path.relative_to(snapshot)).replace(os.sep, "/")
            if relative.startswith(("verification/", "deployment-verification/")):
                continue
            data = path.read_bytes()
            total += len(data)
            if total > _MAX_PROJECT_BYTES:
                raise RuntimeError("Published project is too large")
            files.append({"file": relative, "data": base64.b64encode(data).decode("ascii"), "encoding": "base64"})
        payload = {"name": f"ethos-{project_id[:16]}", "files": files, "target": "production", "projectSettings": {"framework": None, "buildCommand": None, "installCommand": None, "outputDirectory": "."}}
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


def _version_info(meta: dict[str, Any], version: str) -> dict[str, Any]:
    labels = meta.get("version_labels") or {}
    created = meta.get("version_created_at") or {}
    return {"id": version, "label": str(labels.get(version) or version), "created_at": created.get(version)}


def _load_verification_report(project: Path, version: str) -> dict[str, Any] | None:
    directory = project / "versions" / version / "verification"
    reports = sorted(directory.glob("attempt-*/report.json")) if directory.is_dir() else []
    if not reports:
        return None
    try:
        value = json.loads(reports[-1].read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


def _compare_verification_reports(base: dict[str, Any] | None, current: dict[str, Any]) -> dict[str, Any]:
    if not base:
        return {"status": "baseline_missing", "issues": [], "metrics": {}}
    issues: list[str] = []
    base_perf = base.get("performance") or {}
    current_perf = current.get("performance") or {}
    metrics: dict[str, Any] = {}
    for key in ("total_asset_bytes", "ttfb_ms", "body_bytes"):
        before, after = base_perf.get(key), current_perf.get(key)
        if isinstance(before, (int, float)) and isinstance(after, (int, float)) and before > 0:
            change = round((after - before) / before * 100, 1)
            metrics[key] = {"before": before, "after": after, "change_percent": change}
            if change >= 50:
                issues.append(f"{key} increased by {change}%")
    for viewport, result in (current.get("viewports") or {}).items():
        quality = result.get("quality") or {}
        if quality.get("errors"):
            issues.append(f"{viewport} has accessibility errors")
    if current.get("status") != "passed":
        issues.append("Current verification did not pass")
    status = "regressed" if issues else ("warning" if current_perf.get("recommendations") else "passed")
    return {"status": status, "issues": issues, "metrics": metrics, "base_status": base.get("status"), "current_status": current.get("status")}


def _record_change(meta: dict[str, Any], before: set[str], after: set[str], *, operation: str) -> None:
    common = before & after
    meta["last_change"] = {
        "operation": operation,
        "changed_files": sorted(before ^ after) or sorted(common),
        "preserved_files": len(common),
        "updated_at": time.time(),
    }


def _copy_version_snapshot(source: Path, output: Path, snapshot: Path) -> None:
    """Persist source files alongside built assets so users can inspect all files."""
    snapshot.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    snapshot.mkdir(mode=0o700, parents=True, exist_ok=True)
    shutil.copytree(source, snapshot, dirs_exist_ok=True, ignore=shutil.ignore_patterns("node_modules", "dist"))
    if output != source and output.is_dir():
        shutil.copytree(output, snapshot, dirs_exist_ok=True)


def _project_summary(project: Path) -> dict[str, Any]:
    meta = _read_meta(project)
    files = sorted(str(path.relative_to(project / "source")).replace(os.sep, "/") for path in (project / "source").rglob("*") if path.is_file())
    versions = [str(version) for version in (meta.get("versions") or [])]
    job_id = meta.get("job_id")
    job = website_job_queue.get(str(job_id)) if job_id else None
    job_status = job.status if job else None
    return {**{k: meta.get(k) for k in ("id", "name", "prompt", "status", "phase", "progress", "created_at", "updated_at", "published_url", "versions", "active_version", "last_good_version", "last_good_verification", "verification_comparison", "last_good_deployment", "last_worker_audit", "last_error", "agent_summary", "generation_fallback", "job_id", "routing_engine", "project_manifest", "last_change")}, "job_status": job_status, "queue_stats": website_job_queue.stats(), "version_details": [_version_info(meta, version) for version in versions], "files": files}


def _record_project_event(project: Path, event_type: str, message: str, *, phase: str | None = None, details: dict[str, Any] | None = None) -> None:
    job_id = _read_meta(project).get("job_id")
    if job_id:
        website_job_queue.record_event(str(job_id), event_type, message, phase=phase, details=details)


def _record_job_timeline(job_ref: dict[str, str | None], timeline: dict[str, Any]) -> None:
    job_id = job_ref.get("id")
    if not job_id:
        return
    status = str(timeline.get("status") or "running")
    name = str(timeline.get("name") or "Project step")
    message = str(timeline.get("description") or name)
    website_job_queue.record_event(
        job_id,
        "timeline_step",
        message,
        phase=status,
        details={"timeline": timeline},
    )


def _repair_preview_with_opencode(project: Path, failure: str, cancel_event: threading.Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise RuntimeError("Website job cancelled")
    instruction = (
        "The generated website failed its headless Chromium preview verification. Fix the existing project in place. "
        "Do not delete useful files, do not add dependencies unless necessary, keep all changes inside the project, and do not expose secrets. "
        f"Verification failure: {failure[:4000]}"
    )
    owner_id = str(_read_meta(project).get("owner_id") or "local")
    run_task(
        project, instruction, _generate_site_files, existing=_current_source(project), cancel_event=cancel_event,
        subscription_subject_id=owner_id, subscription_session_id=f"website:{project.name}:preview-repair",
    )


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
    _require_website_creation(request)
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
    meta = {"id": project_id, "owner_id": _owner_id(request), "name": name, "prompt": prompt, "status": "Draft", "phase": "ready", "progress": 0, "created_at": now, "updated_at": now, "published_url": None, "versions": [], "version_labels": {}, "version_created_at": {}, "active_version": None, "last_error": None, "project_manifest": _infer_project_manifest(files)}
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
    meta.update(status="Generating", phase="analyzing", progress=5, updated_at=time.time(), last_error=None)
    _write_meta(project, meta)
    job_ref: dict[str, str | None] = {"id": None}

    def record_worker_event(activity: dict[str, Any]) -> None:
        event = dict(activity)
        event["id"] = f"website:{job_ref.get('id') or project_id}:{event.get('id', 'tool')}"
        _record_job_timeline(job_ref, event)

    def work(cancel_event: threading.Event | None = None) -> None:
        generation_started = int(time.time() * 1000)
        generation_id = f"website:{project_id}:{job_ref.get('id') or 'generation'}"
        _record_job_timeline(job_ref, {"id": generation_id, "name": "Website generation", "description": "بدأ Ethos Code توليد ملفات الموقع.", "status": "running", "started_at_ms": generation_started})
        try:
            meta.update(phase="generating", progress=25, updated_at=time.time())
            _write_meta(project, meta)
            _record_project_event(project, "generating", "OpenCode is generating the website", phase="generating")
            before_files = set(_current_source(project))
            try:
                is_first_generation = not (meta.get("versions") or []) and str(meta.get("prompt") or "") == instruction
                if cancel_event is None:
                    engine, generated = run_task(
                        project, instruction, _generate_site_files,
                        existing={} if is_first_generation else None, on_event=record_worker_event,
                        subscription_subject_id=owner_id,
                        subscription_session_id=f"website:{project_id}:{job_ref.get('id') or 'generation'}",
                    )
                else:
                    engine, generated = run_task(
                        project, instruction, _generate_site_files,
                        existing={} if is_first_generation else None, cancel_event=cancel_event,
                        on_event=record_worker_event, subscription_subject_id=owner_id,
                        subscription_session_id=f"website:{project_id}:{job_ref.get('id') or 'generation'}",
                    )
            except Exception as exc:
                detail = str(exc)
                if "Codex Responses stream" not in detail:
                    _record_job_timeline(job_ref, {"id": generation_id, "name": "Website generation", "description": "فشل توليد ملفات الموقع.", "status": "failed", "started_at_ms": generation_started, "duration_ms": max(0, int(time.time() * 1000) - generation_started)})
                    raise
                existing = _current_source(project)
                generated = {
                    "name": str(meta.get("name") or "موقع جديد"),
                    "summary": "تم تطبيق التعديل محليًا بعد تعذر إكمال بث Codex.",
                    "files": _validate_generated_files(_fallback_edit_files(instruction, existing)),
                }
                engine = "local-fallback"
            _record_job_timeline(job_ref, {"id": generation_id, "name": "Website generation", "description": "اكتمل توليد ملفات الموقع.", "status": "complete", "started_at_ms": generation_started, "duration_ms": max(0, int(time.time() * 1000) - generation_started)})
            for relative, content in generated["files"].items():
                _safe_file(project, relative).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                _safe_file(project, relative).write_text(content, encoding="utf-8")
            after_files = set(_current_source(project))
            _record_change(meta, before_files, after_files, operation="generate" if not before_files else "edit")
            meta["last_worker_audit"] = generated.get("worker_audit")
            meta.update(status="Draft", phase="draft_ready", progress=60, name=str(generated.get("name") or meta.get("name"))[:80], prompt=instruction[:1000], agent_summary=str(generated.get("summary") or "")[:500], generation_fallback=bool(generated.get("fallback")), routing_engine=engine, updated_at=time.time(), last_error=None)
            _record_project_event(project, "draft_ready", "Website draft files are ready", phase="draft_ready", details={"engine": engine, "file_count": len(generated["files"]), "worker_audit": generated.get("worker_audit")})
        except asyncio.TimeoutError:
            meta.update(status="Failed", phase="timed_out", progress=0, last_error="انتهت مهلة توليد الموقع. يمكنك استكمال المشروع أو إعادة المحاولة.", updated_at=time.time())
            raise RuntimeError("Website generation timed out") from None
        except RuntimeError as exc:
            meta.update(status="Failed", phase="failed", progress=0, last_error=str(exc), updated_at=time.time())
            raise
        except Exception as exc:
            _record_job_timeline(job_ref, {"id": generation_id, "name": "Website generation", "description": "تعذر إكمال توليد ملفات الموقع.", "status": "failed", "started_at_ms": generation_started, "duration_ms": max(0, int(time.time() * 1000) - generation_started)})
            meta.update(status="Failed", phase="failed", progress=0, last_error=str(exc)[:4000], updated_at=time.time())
            raise
        finally:
            meta["job_id"] = None
            _write_meta(project, meta)
    if background:
        meta["job_kind"] = "generate"
        meta["job_instruction"] = instruction
        _write_meta(project, meta)
        job = website_job_queue.enqueue(project_id, owner_id, "generate", work, on_created=lambda created: job_ref.update(id=created.id))
        latest = _read_meta(project)
        latest["job_id"] = job.id if job.status in {"queued", "running", "paused"} else None
        _write_meta(project, latest)
        return _project_summary(project)
    try:
        await asyncio.to_thread(work)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from None
    return _project_summary(project)


@router.post("/api/website-projects/{project_id}/generate")
async def generate_project(request: Request, project_id: str, body: dict[str, Any]) -> dict[str, Any]:
    _require_website_creation(request)
    instruction = str(body.get("prompt") or body.get("message") or "أنشئ موقعًا احترافيًا").strip()[:4000]
    return await _run_generation(project_id, instruction, _owner_id(request), background=bool(body.get("background")))


@router.post("/api/website-projects/{project_id}/agent-edit")
async def agent_edit_project(request: Request, project_id: str, body: dict[str, Any]) -> dict[str, Any]:
    _require_website_creation(request)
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


@router.get("/api/website-projects/{project_id}/jobs/{job_id}/events")
async def get_project_job_events(request: Request, project_id: str, job_id: str) -> dict[str, Any]:
    project = _project_dir(project_id)
    _require_owned(project, request)
    job = website_job_queue.get(job_id)
    if job is None or job.project_id != project_id or job.owner_id != _owner_id(request):
        raise HTTPException(404, "Job not found")
    try:
        limit = int(request.query_params.get("limit", "200"))
    except ValueError:
        limit = 200
    return {"job_id": job_id, "events": website_job_queue.list_events(job_id, limit=limit)}


@router.get("/api/website-projects/{project_id}/events")
async def get_project_events(request: Request, project_id: str) -> dict[str, Any]:
    project = _project_dir(project_id)
    _require_owned(project, request)
    try:
        limit = int(request.query_params.get("limit", "500"))
    except ValueError:
        limit = 500
    return {"project_id": project_id, "events": website_job_queue.list_events_for_project(project_id, _owner_id(request), limit=limit)}


@router.post("/api/website-projects/{project_id}/jobs/{job_id}/pause")
async def pause_project_job(request: Request, project_id: str, job_id: str) -> dict[str, Any]:
    _require_website_creation(request)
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


@router.post("/api/website-projects/{project_id}/jobs/{job_id}/cancel")
async def cancel_project_job(request: Request, project_id: str, job_id: str) -> dict[str, Any]:
    _require_website_creation(request)
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    job = website_job_queue.get(job_id)
    if job is None or job.project_id != project_id or job.owner_id != _owner_id(request):
        raise HTTPException(404, "Job not found")
    cancelled = website_job_queue.cancel(job_id)
    if cancelled is None or cancelled.status not in {"cancelled", "cancelling"}:
        raise HTTPException(409, "This job cannot be cancelled")
    meta.update(status="Failed", phase="cancelled", progress=0, job_id=None, last_error="تم إلغاء المهمة بناءً على طلبك.", updated_at=time.time())
    _write_meta(project, meta)
    return _project_summary(project)


@router.post("/api/website-projects/{project_id}/jobs/{job_id}/resume")
async def resume_project_job(request: Request, project_id: str, job_id: str) -> dict[str, Any]:
    _require_website_creation(request)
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
    _require_website_creation(request)
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    old = website_job_queue.get(job_id)
    if old is not None and (old.project_id != project_id or old.owner_id != _owner_id(request)):
        raise HTTPException(404, "Job not found")
    # The queue is process-local, but project.json survives restarts. Rebuild a
    # lost failed job from its persisted kind/instruction instead of making the
    # user lose the Retry action after a dashboard restart.
    old_kind = old.kind if old is not None else str(meta.get("job_kind") or "")
    old_status = old.status if old is not None else "failed"
    if old_status not in {"failed", "paused"}:
        raise HTTPException(409, "Only failed or paused jobs can be retried")
    instruction = str(meta.get("job_instruction") or meta.get("prompt") or "").strip()
    if old_kind == "generate" and not instruction:
        raise HTTPException(409, "The original generation instruction is missing")
    if old_kind not in {"generate", "build", "deploy"}:
        raise HTTPException(409, "The original website job kind is missing")
    callback = lambda cancel_event, p=project, k=old_kind, i=instruction: _run_persisted_job(p, k, i, cancel_event)
    job = website_job_queue.enqueue(project_id, _owner_id(request), old_kind, callback)
    status_by_kind = {"generate": "Generating", "build": "Building", "deploy": "Deploying"}
    meta.update(status=status_by_kind[old_kind], job_id=job.id, job_kind=old_kind, updated_at=time.time(), last_error=None)
    _write_meta(project, meta)
    return _project_summary(project)


@router.get("/api/website-projects/{project_id}/versions/{version}/verification/report")
async def get_verification_report(request: Request, project_id: str, version: str) -> dict[str, Any]:
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    if version not in (meta.get("versions") or []):
        raise HTTPException(404, "Project version not found")
    report = (project / "versions" / version / "verification").resolve()
    reports = sorted(report.glob("attempt-*/report.json")) if report.is_dir() else []
    if not reports:
        raise HTTPException(404, "Verification report not found")
    try:
        report = json.loads(reports[-1].read_text(encoding="utf-8"))
        deployment_report = project / "versions" / version / "deployment-verification" / "report.json"
        if deployment_report.is_file():
            report["published"] = json.loads(deployment_report.read_text(encoding="utf-8"))
        return report
    except (OSError, ValueError):
        raise HTTPException(500, "Verification report is invalid") from None


@router.get("/api/website-projects/{project_id}/versions/{version}/verification/{asset_path:path}")
async def get_verification_asset(request: Request, project_id: str, version: str, asset_path: str) -> FileResponse:
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    if version not in (meta.get("versions") or []):
        raise HTTPException(404, "Project version not found")
    relative = Path(asset_path)
    if relative.is_absolute() or ".." in relative.parts or relative.suffix.lower() not in {".png", ".json"}:
        raise HTTPException(400, "Invalid verification asset")
    base = (project / "versions" / version / "verification").resolve()
    attempts = sorted(base.glob("attempt-*")) if base.is_dir() else []
    target = ((attempts[-1] if attempts else base) / relative).resolve()
    if base not in target.parents or not target.is_file():
        raise HTTPException(404, "Verification asset not found")
    media_type = "image/png" if target.suffix.lower() == ".png" else "application/json"
    return FileResponse(target, media_type=media_type)


@router.get("/api/website-projects/{project_id}/versions/{version}/compare/{base_version}")
async def compare_project_versions(request: Request, project_id: str, version: str, base_version: str) -> dict[str, Any]:
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    versions = meta.get("versions") or []
    if version not in versions or base_version not in versions:
        raise HTTPException(404, "Project version not found")
    current = _load_verification_report(project, version)
    base = _load_verification_report(project, base_version)
    if current is None:
        raise HTTPException(404, "Current verification report not found")
    return {"base_version": base_version, "version": version, "comparison": _compare_verification_reports(base, current)}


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
    _require_website_creation(request)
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
    _require_website_creation(request)
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    source = project / "source"
    baseline_version = str(meta.get("last_good_version") or "").strip() or None
    meta.update(status="Building", phase="building", progress=75, updated_at=time.time(), last_error=None)
    _write_meta(project, meta)
    job_ref: dict[str, str | None] = {"id": None}
    def work(_cancel_event: threading.Event | None = None) -> None:
        build_started = int(time.time() * 1000)
        build_id = f"website:{project_id}:{job_ref.get('id') or build_started}:build"
        verify_started: int | None = None
        verify_id = f"{build_id}:browser-verification"
        _record_job_timeline(job_ref, {"id": build_id, "name": "Build website", "description": "بدأ بناء نسخة الموقع.", "status": "running", "started_at_ms": build_started})
        try:
            _record_project_event(project, "building", "Building website preview", phase="building")
            _reject_source_symlinks(source)
            package = source / "package.json"
            if package.exists():
                npm_started = int(time.time() * 1000)
                npm_id = f"{build_id}:npm-build"
                _record_job_timeline(job_ref, {"id": npm_id, "name": "npm build", "description": "بدأ تشغيل أمر بناء المشروع.", "status": "running", "started_at_ms": npm_started})
                try:
                    subprocess.run(["npm", "run", "build", "--if-present"], cwd=source, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=_BUILD_TIMEOUT, check=True, env={"PATH": os.environ.get("PATH", ""), "NODE_ENV": "production"})
                except Exception:
                    _record_job_timeline(job_ref, {"id": npm_id, "name": "npm build", "description": "فشل أمر بناء المشروع.", "status": "failed", "started_at_ms": npm_started, "duration_ms": max(0, int(time.time() * 1000) - npm_started)})
                    raise
                _record_job_timeline(job_ref, {"id": npm_id, "name": "npm build", "description": "اكتمل أمر بناء المشروع.", "status": "complete", "started_at_ms": npm_started, "duration_ms": max(0, int(time.time() * 1000) - npm_started)})
            output = source / "dist" if (source / "dist").is_dir() else source
            _verify_preview_output(output)
            version = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"
            snapshot = project / "versions" / version
            browser_report = None
            browser_context = {"task_id": str(_read_meta(project).get("job_id") or project.name), "project_path": str(project)}
            verification_contract = (body or {}).get("verification_contract") if isinstance((body or {}).get("verification_contract"), dict) else None
            verify_started = int(time.time() * 1000)
            _record_job_timeline(job_ref, {"id": verify_id, "name": "Browser verification", "description": "بدأ فحص المعاينة في المتصفح.", "status": "running", "started_at_ms": verify_started})
            for repair_attempt in range(_MAX_BROWSER_REPAIR_ATTEMPTS + 1):
                try:
                    browser_result = execute_tool(
                        "website.verify_preview",
                        {"output_path": str(output), "artifact_dir": str(snapshot / "verification" / f"attempt-{repair_attempt}"), "timeout": _BUILD_TIMEOUT, "contract": verification_contract},
                        browser_context,
                        approved=True,
                    )
                    browser_report = browser_result["report"]
                    break
                except RuntimeError as browser_error:
                    if repair_attempt >= _MAX_BROWSER_REPAIR_ATTEMPTS:
                        raise
                    _record_project_event(project, "browser_verification_failed", "Browser verification failed; starting automatic repair", phase="browser_verification_failed", details={"attempt": repair_attempt, "error": str(browser_error)})
                    execute_tool("website.repair_preview", {"failure": str(browser_error)}, browser_context, approved=True)
                    if package.exists():
                        subprocess.run(["npm", "run", "build", "--if-present"], cwd=source, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=_BUILD_TIMEOUT, check=True, env={"PATH": os.environ.get("PATH", ""), "NODE_ENV": "production"})
                    output = source / "dist" if (source / "dist").is_dir() else source
                    _verify_preview_output(output)
                    _record_project_event(project, "browser_repair_applied", "Automatic preview repair completed; retrying verification", phase="repairing", details={"attempt": repair_attempt + 1})
            assert browser_report is not None
            _record_job_timeline(job_ref, {"id": verify_id, "name": "Browser verification", "description": "اجتاز الموقع فحص المعاينة.", "status": "complete", "started_at_ms": verify_started, "duration_ms": max(0, int(time.time() * 1000) - verify_started)})
            _record_project_event(project, "browser_verified", "Browser smoke verification completed", phase="browser_verified", details=browser_report)
            source_manifest = _infer_project_manifest({path: content for path, content in _current_source(project).items() if not path.startswith("dist/")})
            source_manifest["output_directory"] = "dist" if output == source / "dist" else "."
            meta["project_manifest"] = source_manifest
            _copy_version_snapshot(source, output, snapshot)
            meta["versions"] = [*meta.get("versions", []), version][-10:]
            labels = dict(meta.get("version_labels") or {})
            created = dict(meta.get("version_created_at") or {})
            labels[version] = str((body or {}).get("version_label") or f"Version {len(meta['versions'])}")[:80]
            created[version] = time.time()
            meta["version_labels"], meta["version_created_at"] = labels, created
            baseline_report = _load_verification_report(project, baseline_version) if baseline_version else None
            comparison = _compare_verification_reports(baseline_report, browser_report)
            if comparison["status"] == "regressed":
                _record_project_event(project, "verification_regressed", "New version failed the quality baseline", phase="regressed", details=comparison)
                raise RuntimeError(f"Verification regression: {'; '.join(comparison['issues'])}")
            meta["verification_comparison"] = {"base_version": baseline_version, "current_version": version, **comparison}
            meta["last_good_version"] = version
            meta["last_good_verification"] = browser_report
            meta["active_version"] = version
            meta.update(status="Preview ready", phase="preview_ready", progress=100, updated_at=time.time(), last_error=None)
            _record_job_timeline(job_ref, {"id": f"{build_id}:preview-ready", "name": "Preview ready", "description": "حُفظ إصدار المعاينة وأصبح جاهزًا للمراجعة.", "status": "complete", "started_at_ms": int(time.time() * 1000)})
            _record_job_timeline(job_ref, {"id": build_id, "name": "Build website", "description": "اكتمل بناء الموقع والتحقق منه.", "status": "complete", "started_at_ms": build_started, "duration_ms": max(0, int(time.time() * 1000) - build_started)})
            _record_project_event(project, "preview_ready", "Website preview is ready", phase="preview_ready", details={"version": version})
        except subprocess.TimeoutExpired:
            _record_job_timeline(job_ref, {"id": build_id, "name": "Build website", "description": "انتهت مهلة بناء الموقع.", "status": "failed", "started_at_ms": build_started, "duration_ms": max(0, int(time.time() * 1000) - build_started)})
            if verify_started is not None:
                _record_job_timeline(job_ref, {"id": verify_id, "name": "Browser verification", "description": "لم يكتمل فحص المعاينة.", "status": "failed", "started_at_ms": verify_started, "duration_ms": max(0, int(time.time() * 1000) - verify_started)})
            meta.update(status="Failed", phase="timed_out", progress=0, last_error="انتهت مهلة البناء. يمكنك إعادة المحاولة.", updated_at=time.time())
        except subprocess.CalledProcessError as exc:
            _record_job_timeline(job_ref, {"id": build_id, "name": "Build website", "description": "فشل بناء الموقع.", "status": "failed", "started_at_ms": build_started, "duration_ms": max(0, int(time.time() * 1000) - build_started)})
            if verify_started is not None:
                _record_job_timeline(job_ref, {"id": verify_id, "name": "Browser verification", "description": "فشل فحص المعاينة.", "status": "failed", "started_at_ms": verify_started, "duration_ms": max(0, int(time.time() * 1000) - verify_started)})
            meta.update(status="Failed", phase="failed", progress=0, last_error=(exc.stderr or exc.stdout or "فشل البناء")[-4000:], updated_at=time.time())
        except OSError as exc:
            _record_job_timeline(job_ref, {"id": build_id, "name": "Build website", "description": "تعذر تشغيل أدوات بناء الموقع.", "status": "failed", "started_at_ms": build_started, "duration_ms": max(0, int(time.time() * 1000) - build_started)})
            meta.update(status="Failed", phase="failed", progress=0, last_error=str(exc)[-4000:], updated_at=time.time())
        except RuntimeError as exc:
            _record_job_timeline(job_ref, {"id": build_id, "name": "Build website", "description": "فشل التحقق من الموقع.", "status": "failed", "started_at_ms": build_started, "duration_ms": max(0, int(time.time() * 1000) - build_started)})
            if verify_started is not None:
                _record_job_timeline(job_ref, {"id": verify_id, "name": "Browser verification", "description": "فشل فحص المعاينة.", "status": "failed", "started_at_ms": verify_started, "duration_ms": max(0, int(time.time() * 1000) - verify_started)})
            meta.update(status="Failed", phase="browser_verification_failed", progress=0, last_error=str(exc)[-4000:], updated_at=time.time())
        except Exception as exc:
            _record_job_timeline(job_ref, {"id": build_id, "name": "Build website", "description": "تعذر إكمال بناء الموقع.", "status": "failed", "started_at_ms": build_started, "duration_ms": max(0, int(time.time() * 1000) - build_started)})
            if verify_started is not None:
                _record_job_timeline(job_ref, {"id": verify_id, "name": "Browser verification", "description": "تعذر إكمال فحص المعاينة.", "status": "failed", "started_at_ms": verify_started, "duration_ms": max(0, int(time.time() * 1000) - verify_started)})
            meta.update(status="Failed", phase="failed", progress=0, last_error=str(exc)[-4000:], updated_at=time.time())
        finally:
            meta["job_id"] = None
            _write_meta(project, meta)
    if body and body.get("background"):
        meta["job_kind"] = "build"
        meta["job_instruction"] = ""
        _write_meta(project, meta)
        job = website_job_queue.enqueue(project_id, _owner_id(request), "build", work, on_created=lambda created: job_ref.update(id=created.id))
        latest = _read_meta(project)
        latest["job_id"] = job.id if job.status in {"queued", "running", "paused"} else None
        _write_meta(project, latest)
        return _project_summary(project)
    work()
    return _project_summary(project)


_PREVIEW_HTML_HEADERS = {
    "Content-Security-Policy": (
        "sandbox allow-scripts; default-src 'self' data: blob:; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; "
        "font-src 'self' data: https:; connect-src 'none'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store, max-age=0",
}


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
    if target.suffix.lower() == ".html":
        content = target.read_text(encoding="utf-8", errors="replace")
        ticket = request.query_params.get("ticket", "")
        version = request.query_params.get("version", "")
        if ticket:
            suffix = f"?version={urllib.parse.quote(version)}&ticket={urllib.parse.quote(ticket)}" if version else f"?ticket={urllib.parse.quote(ticket)}"
            asset_pattern = re.compile(r'((?:href|src)=")((?!https?://|/|#)[^"]+\.(?:css|js|html)(?:\?[^" ]*)?)(")', re.IGNORECASE)
            content = asset_pattern.sub(lambda match: f"{match.group(1)}{match.group(2).split('?')[0]}{suffix}{match.group(3)}", content)
        return HTMLResponse(content, headers=_PREVIEW_HTML_HEADERS)
    return FileResponse(target, headers=_PREVIEW_HTML_HEADERS)


@router.post("/api/website-projects/{project_id}/deploy")
async def deploy_project(request: Request, project_id: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    _require_website_creation(request)
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    if meta.get("status") not in {"Preview ready", "Published"}:
        raise HTTPException(409, "Build the project before publishing it")
    meta.update(status="Deploying", updated_at=time.time())
    _write_meta(project, meta)
    job_ref: dict[str, str | None] = {"id": None}
    def work(_cancel_event: threading.Event | None = None) -> None:
        publish_started = int(time.time() * 1000)
        publish_id = f"website:{project_id}:{job_ref.get('id') or publish_started}:publish"
        verify_started: int | None = None
        upload_started: int | None = None
        upload_completed = False
        upload_id = f"{publish_id}:upload"
        verify_id = f"{publish_id}:published-verification"
        _record_job_timeline(job_ref, {"id": publish_id, "name": "Publish website", "description": "بدأ نشر إصدار الموقع.", "status": "running", "started_at_ms": publish_started})
        try:
            _record_project_event(project, "deploying", "Publishing website", phase="deploying")
            upload_started = int(time.time() * 1000)
            _record_job_timeline(job_ref, {"id": upload_id, "name": "Deployment upload", "description": "جارٍ رفع ملفات الموقع.", "status": "running", "started_at_ms": upload_started})
            result = StaticDeploymentProvider().deploy(project, project_id)
            _record_job_timeline(job_ref, {"id": upload_id, "name": "Deployment upload", "description": "اكتمل رفع ملفات الموقع إلى مزود النشر.", "status": "complete", "started_at_ms": upload_started, "duration_ms": max(0, int(time.time() * 1000) - upload_started)})
            upload_completed = True
            active_version = _selected_version(meta)
            verification_dir = project / "versions" / active_version / "deployment-verification" if active_version else project / "deployment-verification"
            verify_started = int(time.time() * 1000)
            _record_job_timeline(job_ref, {"id": verify_id, "name": "Published-site verification", "description": "بدأ التحقق من رابط الموقع المنشور.", "status": "running", "started_at_ms": verify_started})
            published_report = verify_published(result.url, timeout=_BUILD_TIMEOUT, artifact_dir=verification_dir)
            _record_job_timeline(job_ref, {"id": verify_id, "name": "Published-site verification", "description": "اجتاز الموقع المنشور التحقق.", "status": "complete", "started_at_ms": verify_started, "duration_ms": max(0, int(time.time() * 1000) - verify_started)})
            _record_project_event(project, "published_verified", "Published website verification completed", phase="published_verified", details=published_report)
            meta["last_good_deployment"] = {"version": active_version, "url": result.url, "deployment_id": result.deployment_id, "verification": published_report, "updated_at": time.time()}
            meta.update(status="Published", published_url=result.url, deployment_id=result.deployment_id, updated_at=time.time(), last_error=None)
            _record_job_timeline(job_ref, {"id": publish_id, "name": "Publish website", "description": "اكتمل النشر والتحقق من الموقع.", "status": "complete", "started_at_ms": publish_started, "duration_ms": max(0, int(time.time() * 1000) - publish_started)})
            _record_project_event(project, "published", "Website published successfully", phase="published", details={"url": result.url})
        except RuntimeError as exc:
            _record_job_timeline(job_ref, {"id": publish_id, "name": "Publish website", "description": "تعذر إكمال نشر الموقع.", "status": "failed", "started_at_ms": publish_started, "duration_ms": max(0, int(time.time() * 1000) - publish_started)})
            if upload_started is not None and not upload_completed:
                _record_job_timeline(job_ref, {"id": upload_id, "name": "Deployment upload", "description": "تعذر رفع ملفات الموقع.", "status": "failed", "started_at_ms": upload_started, "duration_ms": max(0, int(time.time() * 1000) - upload_started)})
            if verify_started is not None:
                _record_job_timeline(job_ref, {"id": verify_id, "name": "Published-site verification", "description": "تعذر التحقق من الموقع المنشور.", "status": "failed", "started_at_ms": verify_started, "duration_ms": max(0, int(time.time() * 1000) - verify_started)})
            meta.update(status="Failed", last_error=str(exc), updated_at=time.time())
            raise RuntimeError("Publishing is not configured on this server") from exc
        except Exception:
            _record_job_timeline(job_ref, {"id": publish_id, "name": "Publish website", "description": "فشل نشر الموقع.", "status": "failed", "started_at_ms": publish_started, "duration_ms": max(0, int(time.time() * 1000) - publish_started)})
            if upload_started is not None and not upload_completed:
                _record_job_timeline(job_ref, {"id": upload_id, "name": "Deployment upload", "description": "فشل رفع ملفات الموقع.", "status": "failed", "started_at_ms": upload_started, "duration_ms": max(0, int(time.time() * 1000) - upload_started)})
            if verify_started is not None:
                _record_job_timeline(job_ref, {"id": verify_id, "name": "Published-site verification", "description": "فشل التحقق من الموقع المنشور.", "status": "failed", "started_at_ms": verify_started, "duration_ms": max(0, int(time.time() * 1000) - verify_started)})
            raise
        finally:
            meta["job_id"] = None
            _write_meta(project, meta)
    if body and body.get("background"):
        meta["job_kind"] = "deploy"
        meta["job_instruction"] = ""
        _write_meta(project, meta)
        job = website_job_queue.enqueue(project_id, _owner_id(request), "deploy", work, on_created=lambda created: job_ref.update(id=created.id))
        latest = _read_meta(project)
        latest["job_id"] = job.id if job.status in {"queued", "running", "paused"} else None
        _write_meta(project, latest)
        return _project_summary(project)
    try:
        work()
    except RuntimeError:
        raise HTTPException(503, "Publishing is not configured on this server") from None
    return _project_summary(project)


@router.post("/api/website-projects/{project_id}/rollback")
async def rollback_project(request: Request, project_id: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    _require_website_creation(request)
    project = _project_dir(project_id)
    meta = _require_owned(project, request)
    versions = meta.get("versions") or []
    requested = str((body or {}).get("version") or "").strip()
    if requested not in versions:
        raise HTTPException(404, "Version not found")
    previous_active = meta.get("active_version")
    meta["active_version"] = requested
    if meta.get("published_url"):
        try:
            meta.update(status="Deploying", phase="rollback_deploying", updated_at=time.time(), last_error=None)
            _write_meta(project, meta)
            result = StaticDeploymentProvider().deploy(project, project_id, requested)
            verification_dir = project / "versions" / requested / "deployment-verification-rollback"
            report = verify_published(result.url, timeout=_BUILD_TIMEOUT, artifact_dir=verification_dir)
            meta["last_good_deployment"] = {"version": requested, "url": result.url, "deployment_id": result.deployment_id, "verification": report, "updated_at": time.time()}
            meta.update(status="Published", phase="rollback_verified", published_url=result.url, deployment_id=result.deployment_id, updated_at=time.time(), last_error=None)
            _write_meta(project, meta)
        except RuntimeError as exc:
            meta.update(status="Failed", phase="rollback_failed", active_version=previous_active, last_error=str(exc)[-4000:], updated_at=time.time())
            _write_meta(project, meta)
            raise HTTPException(503, "Rollback verification failed") from None
    else:
        meta.update(status="Preview ready", phase="rollback_local", updated_at=time.time(), last_error=None)
        _write_meta(project, meta)
    return _project_summary(project)
