"""Conversation-driven Android APK projects.

OpenCode owns Android project generation. This router owns the bounded project
workspace, build lifecycle, emulator preview when available, and short-lived
artifact delivery. No shared signing key is used: the first milestone emits a
clearly labelled debug APK only.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import subprocess
import threading
import time
import uuid
import zipfile
from pathlib import Path
from contextvars import copy_context
from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
import httpx
from pydantic import BaseModel, Field

from ethos_cli.config import get_ethos_home
from ethos_cli import apk_job_queue
from ethos_cli.web_routers.website_task_orchestrator import run_opencode

router = APIRouter()
_ID = __import__("re").compile(r"^[a-f0-9]{24,64}$")
_MAX_PROMPT = 12_000
_jobs: dict[str, threading.Thread] = {}
_jobs_lock = threading.Lock()


def _context_thread(
    target: Callable[..., Any],
    *,
    args: tuple[Any, ...],
    name: str,
) -> threading.Thread:
    """Create a background worker thread that retains the request's ContextVars."""
    context = copy_context()
    return threading.Thread(
        target=context.run,
        args=(target, *args),
        daemon=True,
        name=name,
    )


def _enqueue(project_id: str, owner_id: str, kind: str, payload: dict[str, Any], *, force: bool = False) -> dict[str, Any]:
    """Persist a job before the transitional local dispatcher starts it."""
    return apk_job_queue.enqueue(project_id=project_id, owner_id=owner_id, kind=kind, payload=payload, force=force)


def _worker_url() -> str:
    return os.getenv("APK_WORKER_URL", "").strip().rstrip("/")


def _worker_headers() -> dict[str, str]:
    token = os.getenv("APK_WORKER_TOKEN", "").strip()
    return {"X-APK-Worker-Token": token} if token else {}


def _dispatch_external(job: dict[str, Any], *, owner_id: str, kind: str, approval_id: str | None = None, version_name: str | None = None) -> None:
    url = _worker_url()
    if not url:
        return
    payload = {"job_id": job["job_id"], "project_id": job["project_id"], "owner_id": owner_id, "kind": kind}
    if approval_id:
        payload["approval_id"] = approval_id
    if version_name:
        payload["version_name"] = version_name
    try:
        response = httpx.post(f"{url}/v1/jobs", json=payload, headers=_worker_headers(), timeout=10)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(503, "APK worker is unavailable") from exc


def _sync_external_job(project: Path, meta: dict[str, Any]) -> dict[str, Any]:
    url = _worker_url()
    job_id = meta.get("job_id")
    if not url or not job_id or meta.get("status") not in {"Building", "Signing"}:
        return meta
    try:
        response = httpx.get(f"{url}/v1/jobs/{job_id}", headers=_worker_headers(), timeout=5)
        response.raise_for_status()
        job = response.json()
    except (httpx.HTTPError, ValueError):
        return meta
    if job.get("status") == "succeeded":
        result = {}
        try:
            result = json.loads((project / "worker-result.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        meta.update(status="Release ready" if job.get("kind") == "release" else "Ready", phase="release-ready" if job.get("kind") == "release" else "ready", progress=100, updated_at=time.time(), artifact_url=job.get("download_url"), artifact_name=Path(job["artifact"]).name if job.get("artifact") else meta.get("artifact_name"), preview=result.get("preview", meta.get("preview")), last_error=None)
        # The local queue stores lifecycle state only; artifact metadata is
        # persisted in the project manifest and served by the worker URL.
        apk_job_queue.finish(str(job_id), success=True)
        _write_meta(project, meta)
    elif job.get("status") == "failed":
        meta.update(status="Failed", phase="failed", progress=0, updated_at=time.time(), last_error=job.get("error") or "APK worker failed")
        apk_job_queue.finish(str(job_id), success=False, error=str(job.get("error") or "APK worker failed"))
        _write_meta(project, meta)
    return meta


class ApkCreateBody(BaseModel):
    prompt: str = Field(min_length=10, max_length=_MAX_PROMPT)
    name: str | None = Field(default=None, max_length=80)


class ApkBuildBody(BaseModel):
    force: bool = False


class ApkReleaseBody(BaseModel):
    confirm: bool = False
    version_name: str | None = Field(default=None, max_length=32)


def _root() -> Path:
    root = (get_ethos_home() / "apk-projects").resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def _project_dir(project_id: str) -> Path:
    if not _ID.fullmatch(project_id):
        raise HTTPException(400, "Invalid APK project id")
    project = (_root() / project_id).resolve()
    if project.parent != _root():
        raise HTTPException(400, "Invalid APK project path")
    return project


def _owner_id(request: Request) -> str:
    session = getattr(request.state, "session", None)
    return str(getattr(session, "user_id", "local") or "local") if session else "local"


def _meta(project: Path) -> dict[str, Any]:
    try:
        return json.loads((project / "project.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise HTTPException(404, "APK project not found") from None


def _write_meta(project: Path, value: dict[str, Any]) -> None:
    temporary = project / f".project-{uuid.uuid4().hex}.tmp"
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(project / "project.json")


def _access(project: Path, request: Request) -> dict[str, Any]:
    value = _meta(project)
    if str(value.get("owner_id", "local")) != _owner_id(request):
        raise HTTPException(404, "APK project not found")
    return value


def _event(project: Path, message: str, phase: str, **details: Any) -> None:
    path = project / "events.json"
    try:
        events = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        events = []
    events.append({"id": len(events) + 1, "message": message, "phase": phase, "created_at": time.time(), "details": details})
    path.write_text(json.dumps(events[-100:], ensure_ascii=False, indent=2), encoding="utf-8")


def _timeline_event(project: Path, timeline: dict[str, Any], message: str) -> None:
    _event(project, message, "timeline", timeline=timeline)


def _files(project: Path) -> list[str]:
    source = project / "source"
    return sorted(str(path.relative_to(source)).replace(os.sep, "/") for path in source.rglob("*") if path.is_file() and not any(part.startswith(".") for part in path.relative_to(source).parts) and path.stat().st_size <= 2_000_000)


def _summary(project: Path) -> dict[str, Any]:
    value = _meta(project)
    value = _sync_external_job(project, value)
    value["files"] = _files(project)
    value["events"] = _events(project)[-12:]
    artifact = project / "artifacts" / "app-debug.apk"
    if artifact.is_file():
        value["artifact"] = {"name": artifact.name, "bytes": artifact.stat().st_size, "sha256": _sha256(artifact), "kind": "debug"}
    return value


def _events(project: Path) -> list[dict[str, Any]]:
    try:
        value = json.loads((project / "events.json").read_text(encoding="utf-8"))
        return value if isinstance(value, list) else []
    except (OSError, ValueError):
        return []


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _android_sdk() -> Path | None:
    for value in (os.getenv("ANDROID_SDK_ROOT"), os.getenv("ANDROID_HOME")):
        if value and Path(value).is_dir():
            return Path(value).resolve()
    return None


def _signing_material(owner_id: str) -> dict[str, Any]:
    root_value = os.getenv("ETHOS_APK_SIGNING_KEY_DIR", "").strip()
    if not root_value:
        return {"ready": False, "missing": ["signing_key_dir"]}
    root = Path(root_value).expanduser().resolve()
    owner_hash = hashlib.sha256(owner_id.encode("utf-8")).hexdigest()[:32]
    key = root / f"{owner_hash}.jks"
    password_file = root / f"{owner_hash}.pass"
    if not key.is_file() or not password_file.is_file() or key.is_symlink() or password_file.is_symlink():
        return {"ready": False, "missing": ["tenant_keystore"]}
    if key.stat().st_mode & 0o077 or password_file.stat().st_mode & 0o077:
        return {"ready": False, "missing": ["secure_keystore_permissions"]}
    try:
        password = password_file.read_text(encoding="utf-8").strip()
    except OSError:
        password = ""
    return {"ready": bool(password), "key": key, "password": password, "alias": os.getenv("ETHOS_APK_SIGNING_KEY_ALIAS", "ethos").strip() or "ethos", "missing": [] if password else ["keystore_password"]}


def _signing_commands(sdk: Path | None) -> tuple[str | None, str | None]:
    apksigner = shutil.which("apksigner")
    zipalign = shutil.which("zipalign")
    if sdk:
        versions = sorted((sdk / "build-tools").glob("*/apksigner"), reverse=True)
        if not apksigner and versions:
            apksigner = str(versions[0])
        versions = sorted((sdk / "build-tools").glob("*/zipalign"), reverse=True)
        if not zipalign and versions:
            zipalign = str(versions[0])
    return apksigner, zipalign


def _toolchain(owner_id: str = "local") -> dict[str, Any]:
    sdk = _android_sdk()
    java = shutil.which("java")
    gradle = shutil.which("gradle")
    adb = shutil.which("adb")
    if sdk:
        sdk_adb = sdk / "platform-tools" / "adb"
        if not adb and sdk_adb.is_file():
            adb = str(sdk_adb)
    apksigner, zipalign = _signing_commands(sdk)
    signing = _signing_material(owner_id)
    return {
        "ready": bool(java and sdk and gradle),
        "java": bool(java),
        "gradle": bool(gradle),
        "android_sdk": bool(sdk),
        "adb": bool(adb),
        "preview_ready": bool(adb),
        "apksigner": bool(apksigner),
        "zipalign": bool(zipalign),
        "release_ready": bool(java and sdk and gradle and apksigner and zipalign and signing["ready"]),
        "release_missing": [name for name, present in (("apksigner", bool(apksigner)), ("zipalign", bool(zipalign)), *[(f"signing_{item}", item not in signing["missing"]) for item in signing["missing"]]) if not present],
        "signing": "release-ready" if signing["ready"] and apksigner and zipalign else "debug-only",
        "missing": [name for name, present in (("java", bool(java)), ("android_sdk", bool(sdk)), ("gradle", bool(gradle))) if not present],
    }


def _gradle_command(source: Path) -> list[str] | None:
    wrapper = source / "gradlew"
    if wrapper.is_file() and os.access(wrapper, os.X_OK):
        return [str(wrapper), "assembleDebug"]
    binary = shutil.which("gradle")
    return [binary, "assembleDebug"] if binary else None


def _starter_files() -> dict[str, str]:
    return {
        "settings.gradle.kts": 'import org.gradle.api.initialization.resolve.RepositoriesMode\n\npluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }\ndependencyResolutionManagement { repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS); repositories { google(); mavenCentral() } }\nrootProject.name = "EthosApp"\ninclude(":app")\n',
        "build.gradle.kts": 'plugins { id("com.android.application") version "8.7.3" apply false; id("org.jetbrains.kotlin.android") version "2.0.21" apply false; id("org.jetbrains.kotlin.plugin.compose") version "2.0.21" apply false }\n',
        "gradle.properties": "org.gradle.jvmargs=-Xmx1536m\nandroid.useAndroidX=true\nkotlin.code.style=official\n",
        "app/build.gradle.kts": 'plugins { id("com.android.application"); id("org.jetbrains.kotlin.android"); id("org.jetbrains.kotlin.plugin.compose") }\n\nandroid { namespace = "com.ethos.generated"; compileSdk = 35\n    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }\n    defaultConfig { applicationId = "com.ethos.generated"; minSdk = 26; targetSdk = 35; versionCode = 1; versionName = "0.1.0" }\n    kotlinOptions { jvmTarget = "17" }\n    buildFeatures { compose = true }\n}\n\ndependencies { implementation(platform("androidx.compose:compose-bom:2024.12.01")); implementation("androidx.activity:activity-compose:1.10.0"); implementation("androidx.compose.material3:material3") }\n',
        "app/src/main/AndroidManifest.xml": '<manifest xmlns:android="http://schemas.android.com/apk/res/android"><application android:theme="@android:style/Theme.Material.Light.NoActionBar" android:label="Ethos App"><activity android:name=".MainActivity" android:exported="true"><intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter></activity></application></manifest>\n',
        "app/src/main/java/com/ethos/generated/MainActivity.kt": 'package com.ethos.generated\n\nimport android.os.Bundle\nimport androidx.activity.ComponentActivity\nimport androidx.activity.compose.setContent\nimport androidx.compose.material3.Text\n\nclass MainActivity : ComponentActivity() { override fun onCreate(state: Bundle?) { super.onCreate(state); setContent { Text("Ethos App") } } }\n',
    }


def _write_starter(project: Path) -> None:
    for relative, content in _starter_files().items():
        target = project / "source" / relative
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def _worker(project_id: str, job_id: str) -> None:
    project = _project_dir(project_id)
    meta = _meta(project)
    generation_started = int(time.time() * 1000)
    generation_id = f"apk:{project_id}:generate:{generation_started}"
    try:
        if apk_job_queue.claim(job_id) is None:
            return
        meta.update(status="Generating", phase="generating", progress=15, last_error=None, updated_at=time.time())
        _write_meta(project, meta)
        _event(project, "OpenCode بدأ بناء مشروع Android داخل workspace معزول", "generating")
        instruction = (
            "You are Ethos Android App Builder. Work only inside this project. "
            "Implement the requested Android app as a Kotlin Jetpack Compose project. "
            "Keep it buildable with the existing Gradle files, use no secrets, do not add executable files, "
            "and make the first screen represent the user's request clearly. Run formatting or static checks when available.\n\n"
            f"User request:\n{meta['prompt']}"
        )
        _timeline_event(project, {"id": generation_id, "name": "Android app generation", "description": "بدأ OpenCode توليد ملفات تطبيق Android.", "status": "running", "started_at_ms": generation_started}, "بدأ توليد التطبيق بواسطة OpenCode")

        def record_tool(activity: dict[str, Any]) -> None:
            event = dict(activity)
            event["id"] = f"apk:{project_id}:{generation_started}:{event.get('id', 'tool')}"
            _timeline_event(project, event, f"OpenCode: {event.get('name', 'tool')}")

        run_opencode(project, instruction, on_event=record_tool)
        _timeline_event(project, {"id": generation_id, "name": "Android app generation", "description": "اكتمل توليد ملفات التطبيق.", "status": "complete", "started_at_ms": generation_started, "duration_ms": max(0, int(time.time() * 1000) - generation_started)}, "اكتمل توليد التطبيق بواسطة OpenCode")
        meta.update(status="Generated", phase="generated", progress=55, updated_at=time.time(), files=_files(project))
        _write_meta(project, meta)
        _event(project, "اكتمل توليد كود التطبيق بواسطة OpenCode", "generated", files=len(_files(project)))
        apk_job_queue.finish(job_id, success=True)
    except Exception as exc:
        _timeline_event(project, {"id": generation_id, "name": "Android app generation", "description": "فشل توليد ملفات التطبيق.", "status": "failed", "started_at_ms": generation_started, "duration_ms": max(0, int(time.time() * 1000) - generation_started)}, "فشل توليد مشروع Android")
        meta.update(status="Failed", phase="failed", progress=0, last_error=str(exc)[:1000], updated_at=time.time())
        _write_meta(project, meta)
        _event(project, "فشل توليد مشروع Android", "failed", error=str(exc)[:500])
        apk_job_queue.finish(job_id, success=False, error=str(exc))


def _build_worker(project_id: str, job_id: str) -> None:
    project = _project_dir(project_id)
    meta = _meta(project)
    build_started = int(time.time() * 1000)
    build_id = f"apk:{project_id}:debug-build:{build_started}"
    try:
        if apk_job_queue.claim(job_id) is None:
            return
        meta.update(status="Building", phase="building", progress=65, last_error=None, updated_at=time.time())
        _write_meta(project, meta)
        _timeline_event(project, {"id": build_id, "name": "Build Debug APK", "description": "بدأ بناء APK باستخدام Gradle.", "status": "running", "started_at_ms": build_started}, "بدأ بناء Debug APK")
        _event(project, "بدأ بناء Debug APK", "building")
        source = project / "source"
        toolchain = _toolchain()
        meta["toolchain"] = toolchain
        _write_meta(project, meta)
        command = _gradle_command(source)
        if command is None:
            missing = ", ".join(toolchain["missing"])
            raise RuntimeError(f"Android build tools are unavailable on the APK worker (missing: {missing})")
        sdk = _android_sdk()
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(project / ".build-home")}
        for key in ("JAVA_HOME", "ANDROID_HOME", "ANDROID_SDK_ROOT"):
            if os.environ.get(key):
                env[key] = os.environ[key]
        if sdk:
            env.setdefault("ANDROID_HOME", str(sdk))
            env.setdefault("ANDROID_SDK_ROOT", str(sdk))
        (project / ".build-home").mkdir(mode=0o700, exist_ok=True)
        result = subprocess.run(command, cwd=source, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, check=True)
        apk_candidates = sorted(source.glob("app/build/outputs/apk/debug/*.apk"), key=lambda item: item.stat().st_mtime, reverse=True)
        if not apk_candidates:
            raise RuntimeError("Gradle completed but no debug APK was produced")
        artifact_dir = project / "artifacts"
        artifact_dir.mkdir(mode=0o700, exist_ok=True)
        target = artifact_dir / "app-debug.apk"
        shutil.copy2(apk_candidates[0], target)
        preview = _capture_emulator_preview(project, target)
        _timeline_event(project, {"id": f"{build_id}:preview", "name": "Android preview", "description": "المعاينة جاهزة." if preview.get("status") == "ready" else "اكتمل البناء، لكن المعاينة غير متاحة في هذه البيئة.", "status": "complete", "started_at_ms": int(time.time() * 1000)}, "اكتملت خطوة معاينة التطبيق")
        _timeline_event(project, {"id": build_id, "name": "Build Debug APK", "description": "اكتمل بناء Debug APK.", "status": "complete", "started_at_ms": build_started, "duration_ms": max(0, int(time.time() * 1000) - build_started)}, "اكتمل بناء Debug APK")
        meta.update(status="Ready", phase="ready", progress=100, updated_at=time.time(), artifact_name=target.name, preview=preview, build_output=(result.stdout or "")[-2000:])
        _write_meta(project, meta)
        _event(project, "اكتمل بناء Debug APK", "ready", artifact=target.name, preview=preview.get("status"))
        apk_job_queue.finish(job_id, success=True)
    except Exception as exc:
        _timeline_event(project, {"id": build_id, "name": "Build Debug APK", "description": "فشل بناء Debug APK.", "status": "failed", "started_at_ms": build_started, "duration_ms": max(0, int(time.time() * 1000) - build_started)}, "فشل بناء APK")
        meta.update(status="Failed", phase="failed", progress=0, last_error=str(exc)[:1000], updated_at=time.time())
        _write_meta(project, meta)
        _event(project, "فشل بناء APK", "failed", error=str(exc)[:500])
        apk_job_queue.finish(job_id, success=False, error=str(exc))


def _release_worker(project_id: str, owner_id: str, version_name: str | None, job_id: str) -> None:
    project = _project_dir(project_id)
    meta = _meta(project)
    signing_started = int(time.time() * 1000)
    signing_id = f"apk:{project_id}:release-signing:{signing_started}"
    try:
        if apk_job_queue.claim(job_id) is None:
            return
        material = _signing_material(owner_id)
        sdk = _android_sdk()
        apksigner, zipalign = _signing_commands(sdk)
        if not material.get("ready") or not apksigner or not zipalign:
            raise RuntimeError("Release signing is not configured for this tenant")
        meta.update(status="Signing", phase="signing", progress=70, last_error=None, updated_at=time.time())
        _write_meta(project, meta)
        _timeline_event(project, {"id": signing_id, "name": "Build and sign Release APK", "description": "بدأ بناء نسخة Release والتحقق من توقيعها.", "status": "running", "started_at_ms": signing_started}, "بدأ بناء Release APK وتوقيعه")
        _event(project, "بدأ بناء Release APK وتوقيعه", "signing")
        source = project / "source"
        command = _gradle_command(source)
        if command is None:
            raise RuntimeError("Gradle is unavailable on the APK worker")
        command[-1] = "assembleRelease"
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(project / ".release-home")}
        for key in ("JAVA_HOME", "ANDROID_HOME", "ANDROID_SDK_ROOT"):
            if os.environ.get(key):
                env[key] = os.environ[key]
        if sdk:
            env.setdefault("ANDROID_HOME", str(sdk))
            env.setdefault("ANDROID_SDK_ROOT", str(sdk))
        (project / ".release-home").mkdir(mode=0o700, exist_ok=True)
        subprocess.run(command, cwd=source, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, check=True)
        candidates = sorted(source.glob("app/build/outputs/apk/release/*.apk"), key=lambda item: item.stat().st_mtime, reverse=True)
        if not candidates:
            raise RuntimeError("Gradle completed but no release APK was produced")
        artifact_dir = project / "artifacts"
        artifact_dir.mkdir(mode=0o700, exist_ok=True)
        aligned = artifact_dir / "app-release-aligned.apk"
        target = artifact_dir / "app-release.apk"
        subprocess.run([zipalign, "-f", "4", str(candidates[0]), str(aligned)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=True)
        signing_env = dict(env, ETHOS_APK_KEYSTORE_PASSWORD=str(material["password"]), ETHOS_APK_KEY_PASSWORD=str(material["password"]))
        subprocess.run([apksigner, "sign", "--ks", str(material["key"]), "--ks-key-alias", str(material["alias"]), "--ks-pass", "env:ETHOS_APK_KEYSTORE_PASSWORD", "--key-pass", "env:ETHOS_APK_KEY_PASSWORD", "--out", str(target), str(aligned)], cwd=source, env=signing_env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=True)
        aligned.unlink(missing_ok=True)
        subprocess.run([apksigner, "verify", "--verbose", str(target)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=True)
        preview = _capture_emulator_preview(project, target)
        _timeline_event(project, {"id": signing_id, "name": "Build and sign Release APK", "description": "اكتمل بناء Release APK والتحقق من توقيعه.", "status": "complete", "started_at_ms": signing_started, "duration_ms": max(0, int(time.time() * 1000) - signing_started)}, "اكتمل توقيع Release APK والتحقق منه")
        meta.update(status="Release ready", phase="release-ready", progress=100, updated_at=time.time(), release_artifact={"name": target.name, "version_name": version_name or "0.1.0", "sha256": _sha256(target), "bytes": target.stat().st_size}, release_preview=preview)
        _write_meta(project, meta)
        _event(project, "اكتمل توقيع Release APK والتحقق منه", "release-ready", preview=preview.get("status"))
        apk_job_queue.finish(job_id, success=True)
    except Exception as exc:
        _timeline_event(project, {"id": signing_id, "name": "Build and sign Release APK", "description": "فشل بناء أو توقيع Release APK.", "status": "failed", "started_at_ms": signing_started, "duration_ms": max(0, int(time.time() * 1000) - signing_started)}, "فشل توقيع Release APK")
        meta.update(status="Failed", phase="failed", progress=0, last_error=str(exc)[:1000], updated_at=time.time())
        _write_meta(project, meta)
        _event(project, "فشل توقيع Release APK", "failed", error=str(exc)[:500])
        apk_job_queue.finish(job_id, success=False, error=str(exc))


def _capture_emulator_preview(project: Path, apk: Path) -> dict[str, Any]:
    adb = shutil.which("adb")
    sdk = _android_sdk()
    if not adb and sdk and (sdk / "platform-tools" / "adb").is_file():
        adb = str(sdk / "platform-tools" / "adb")
    if not adb:
        return {"status": "unavailable", "reason": "adb is not installed on the APK worker"}
    preview = project / "artifacts" / "preview.png"
    try:
        subprocess.run([adb, "install", "-r", str(apk)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=True)
        subprocess.run([adb, "shell", "monkey", "-p", "com.ethos.generated", "1"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=True)
        with preview.open("wb") as stream:
            subprocess.run([adb, "exec-out", "screencap", "-p"], stdout=stream, stderr=subprocess.PIPE, timeout=30, check=True)
        return {"status": "ready", "name": preview.name}
    except Exception as exc:
        return {"status": "unavailable", "reason": str(exc)[:300]}


@router.get("/api/apk-projects/capabilities")
def capabilities(request: Request) -> dict[str, Any]:
    """Expose readiness without leaking paths, versions, or environment values."""
    if _worker_url():
        try:
            health = httpx.get(f"{_worker_url()}/healthz", headers=_worker_headers(), timeout=5).json()
            release_ready = bool(health.get("release_signing"))
            return {"ready": True, "java": True, "gradle": True, "android_sdk": True, "adb": False, "preview_ready": False, "apksigner": release_ready, "zipalign": release_ready, "release_ready": release_ready, "release_missing": [] if release_ready else ["worker_release_signing"], "signing": "release-ready" if release_ready else "debug-only", "missing": []}
        except (httpx.HTTPError, ValueError):
            return {"ready": False, "java": False, "gradle": False, "android_sdk": False, "adb": False, "preview_ready": False, "apksigner": False, "zipalign": False, "release_ready": False, "release_missing": ["worker_unavailable"], "signing": "debug-only", "missing": ["worker_unavailable"]}
    return _toolchain(_owner_id(request))


@router.get("/api/apk-projects")
def list_projects(request: Request) -> dict[str, Any]:
    owner = _owner_id(request)
    projects = []
    for project in sorted(_root().iterdir(), key=lambda item: item.stat().st_mtime, reverse=True):
        if project.is_dir():
            try:
                if str(_meta(project).get("owner_id", "local")) == owner:
                    projects.append(_summary(project))
            except HTTPException:
                continue
    return {"projects": projects[:50]}


@router.post("/api/apk-projects")
def create_project(request: Request, body: ApkCreateBody) -> dict[str, Any]:
    project_id = uuid.uuid4().hex
    project = _root() / project_id
    project.mkdir(mode=0o700, parents=True)
    (project / "source").mkdir(mode=0o700)
    _write_starter(project)
    now = time.time()
    _write_meta(project, {"id": project_id, "owner_id": _owner_id(request), "name": body.name or "Android App", "prompt": body.prompt, "status": "Draft", "phase": "draft", "progress": 0, "created_at": now, "updated_at": now, "last_error": None, "artifact_name": None, "preview": {"status": "pending"}})
    _event(project, "تم إنشاء مساحة تطبيق Android", "draft")
    return _summary(project)


@router.get("/api/apk-projects/{project_id}")
def get_project(request: Request, project_id: str) -> dict[str, Any]:
    project = _project_dir(project_id)
    _access(project, request)
    return _summary(project)


@router.post("/api/apk-projects/{project_id}/generate")
def generate_project(request: Request, project_id: str) -> dict[str, Any]:
    project = _project_dir(project_id)
    owner_id = _owner_id(request)
    _access(project, request)
    meta = _meta(project)
    if meta.get("status") in {"Generating", "Building"}:
        return _summary(project)
    job = _enqueue(project_id, owner_id, "generate", {"prompt": meta["prompt"]}, force=meta.get("status") == "Failed")
    if job["status"] in {"running", "succeeded"}:
        return _summary(project)
    meta.update(status="Generating", phase="queued", progress=5, updated_at=time.time())
    meta["job_id"] = job["job_id"]
    _write_meta(project, meta)
    thread = _context_thread(
        _worker,
        args=(project_id, job["job_id"]),
        name=f"ethos-apk-generate-{project_id[:8]}",
    )
    with _jobs_lock:
        _jobs[project_id] = thread
    thread.start()
    return _summary(project)


@router.post("/api/apk-projects/{project_id}/build")
def build_project(request: Request, project_id: str, body: ApkBuildBody | None = None) -> dict[str, Any]:
    project = _project_dir(project_id)
    owner_id = _owner_id(request)
    _access(project, request)
    meta = _meta(project)
    if meta.get("status") in {"Generating", "Building"}:
        return _summary(project)
    job = _enqueue(project_id, owner_id, "debug", {"force": bool(body and body.force)}, force=bool(body and body.force))
    if job["status"] in {"running", "succeeded"}:
        return _summary(project)
    meta.update(status="Building", phase="queued", progress=60, updated_at=time.time())
    meta["job_id"] = job["job_id"]
    _write_meta(project, meta)
    if _worker_url():
        _dispatch_external(job, owner_id=owner_id, kind="debug")
        return _summary(project)
    thread = _context_thread(
        _build_worker,
        args=(project_id, job["job_id"]),
        name=f"ethos-apk-build-{project_id[:8]}",
    )
    with _jobs_lock:
        _jobs[project_id] = thread
    thread.start()
    return _summary(project)


@router.post("/api/apk-projects/{project_id}/release")
def release_project(request: Request, project_id: str, body: ApkReleaseBody) -> dict[str, Any]:
    project = _project_dir(project_id)
    _access(project, request)
    if not body.confirm:
        raise HTTPException(400, "Release signing requires explicit confirmation")
    owner_id = _owner_id(request)
    approval_id = secrets.token_urlsafe(24)
    if _worker_url():
        try:
            health = httpx.get(f"{_worker_url()}/healthz", headers=_worker_headers(), timeout=5).json()
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(503, "APK worker is unavailable") from exc
        if not health.get("release_signing"):
            raise HTTPException(409, "Release signing is not configured on APK worker")
    else:
        capabilities_value = _toolchain(owner_id)
        if not capabilities_value["release_ready"]:
            raise HTTPException(409, {"message": "Release signing is not available", "missing": capabilities_value["release_missing"]})
    meta = _meta(project)
    if meta.get("status") in {"Generating", "Building", "Signing"}:
        return _summary(project)
    job = _enqueue(project_id, owner_id, "release", {"version_name": body.version_name, "approval_id": approval_id})
    if job["status"] in {"running", "succeeded"}:
        return _summary(project)
    meta.update(status="Signing", phase="queued", progress=65, updated_at=time.time(), job_id=job["job_id"])
    _write_meta(project, meta)
    if _worker_url():
        _dispatch_external(job, owner_id=owner_id, kind="release", approval_id=approval_id, version_name=body.version_name)
        return _summary(project)
    thread = _context_thread(
        _release_worker,
        args=(project_id, owner_id, body.version_name, job["job_id"]),
        name=f"ethos-apk-release-{project_id[:8]}",
    )
    with _jobs_lock:
        _jobs[project_id] = thread
    thread.start()
    return _summary(project)


@router.get("/api/apk-projects/{project_id}/job")
def project_job(request: Request, project_id: str) -> dict[str, Any]:
    project = _project_dir(project_id)
    _access(project, request)
    job_id = _meta(project).get("job_id")
    if not job_id:
        raise HTTPException(404, "APK job not found")
    job = apk_job_queue.get(str(job_id))
    if not job or job["project_id"] != project_id:
        raise HTTPException(404, "APK job not found")
    job.pop("payload", None)
    job.pop("owner_id", None)
    return job


@router.get("/api/apk-projects/{project_id}/events")
def project_events(request: Request, project_id: str) -> dict[str, Any]:
    project = _project_dir(project_id)
    _access(project, request)
    return {"project_id": project_id, "events": _events(project)}


@router.get("/api/apk-projects/{project_id}/preview")
def preview(request: Request, project_id: str) -> FileResponse:
    project = _project_dir(project_id)
    _access(project, request)
    target = project / "artifacts" / "preview.png"
    if not target.is_file():
        raise HTTPException(404, "APK preview is not available")
    return FileResponse(target, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/api/apk-projects/{project_id}/download")
def download(request: Request, project_id: str) -> FileResponse:
    project = _project_dir(project_id)
    _access(project, request)
    target = project / "artifacts" / "app-debug.apk"
    if not target.is_file() or not zipfile.is_zipfile(target):
        raise HTTPException(404, "APK artifact is not available")
    return FileResponse(target, media_type="application/vnd.android.package-archive", filename=f"ethos-{project_id[:12]}-debug.apk", headers={"Cache-Control": "no-store"})


@router.get("/api/apk-projects/{project_id}/release-download")
def release_download(request: Request, project_id: str) -> FileResponse:
    project = _project_dir(project_id)
    _access(project, request)
    target = project / "artifacts" / "app-release.apk"
    if not target.is_file() or not zipfile.is_zipfile(target):
        raise HTTPException(404, "Release APK artifact is not available")
    return FileResponse(target, media_type="application/vnd.android.package-archive", filename=f"ethos-{project_id[:12]}-release.apk", headers={"Cache-Control": "no-store"})


@router.get("/api/apk-projects/{project_id}/files/{file_path:path}")
def read_file(request: Request, project_id: str, file_path: str) -> FileResponse:
    project = _project_dir(project_id)
    _access(project, request)
    relative = Path(file_path)
    if relative.is_absolute() or ".." in relative.parts or any(part.startswith(".") for part in relative.parts):
        raise HTTPException(400, "Invalid APK source path")
    target = (project / "source" / relative).resolve()
    if project / "source" not in target.parents or not target.is_file() or target.stat().st_size > 2_000_000:
        raise HTTPException(404, "APK source file not found")
    return FileResponse(target, media_type="text/plain; charset=utf-8")
