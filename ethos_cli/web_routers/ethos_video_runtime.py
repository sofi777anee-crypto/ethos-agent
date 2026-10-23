"""User-scoped runtime control for the local Ethos Motion video backend.
The upstream checkpoint is an implementation detail; the user-facing runtime is
Ethos Motion. Installation is deliberately opt-in and command-configured:
GPU stacks and checkpoint licenses vary by host, so Ethos never guesses a
package command or downloads model weights silently.
"""
from __future__ import annotations

import os
import shlex
import subprocess
import threading
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ethos_cli.config import get_ethos_home

router = APIRouter()
_INSTALL_LOCK = threading.Lock()
_RUNTIME_NAME = "ethos_motion"
_DISPLAY_NAME = "Ethos Motion"
_PROVIDER = "ethos_motion_local"
_DEFAULT_URL = "http://127.0.0.1:30010/v1"


class RuntimeInstallBody(BaseModel):
    approved: bool = False


def runtime_root() -> Path:
    root = (get_ethos_home() / "runtimes" / _RUNTIME_NAME).resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def _base_url() -> str:
    return os.getenv("ETHOS_H3_BASE_URL", _DEFAULT_URL).strip().rstrip("/")


def _health_ready() -> bool:
    try:
        import requests
        response = requests.get(f"{_base_url()}/health", timeout=1.5)
        return response.ok
    except Exception:
        return False


def _configured(command_env: str) -> bool:
    return bool(os.getenv(command_env, "").strip())


def status() -> dict[str, Any]:
    installed_marker = runtime_root() / "runtime.ready"
    server_ready = _health_ready()
    return {
        "display_name": _DISPLAY_NAME,
        "provider": _PROVIDER,
        "runtime": _RUNTIME_NAME,
        "ready": server_ready,
        "installed": installed_marker.is_file(),
        "server_ready": server_ready,
        "installable": _configured("ETHOS_VIDEO_RUNTIME_INSTALL_COMMAND"),
        "startable": _configured("ETHOS_VIDEO_RUNTIME_START_COMMAND"),
        "installing": _INSTALL_LOCK.locked(),
        "base_url": _base_url(),
        "message": (
            f"{_DISPLAY_NAME} جاهز للاستخدام." if server_ready else
            f"يحتاج {_DISPLAY_NAME} إلى إعداد runtime وخادم استدلال محلي."
        ),
        "setup_note": (
            "لا يوجد أمر تثبيت افتراضي: اضبط ETHOS_VIDEO_RUNTIME_INSTALL_COMMAND "
            "وETHOS_VIDEO_RUNTIME_START_COMMAND بعد التحقق من توافق GPU وترخيص الأوزان."
        ),
    }


def _run_configured(command_env: str, timeout: int) -> tuple[bool, str]:
    raw = os.getenv(command_env, "").strip()
    if not raw:
        return False, f"{command_env} is not configured"
    try:
        completed = subprocess.run(
            shlex.split(raw), cwd=runtime_root(), env={**os.environ, "ETHOS_VIDEO_RUNTIME_ROOT": str(runtime_root())},
            capture_output=True, text=True, timeout=timeout, check=False,
        )
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return False, f"{command_env} failed: {type(exc).__name__}"
    if completed.returncode != 0:
        return False, (completed.stderr or completed.stdout or f"{command_env} failed")[-1000:]
    return True, "ok"


def _start_configured() -> tuple[bool, str]:
    raw = os.getenv("ETHOS_VIDEO_RUNTIME_START_COMMAND", "").strip()
    if not raw:
        return True, "no start command configured"
    log_path = runtime_root() / "server.log"
    try:
        log = log_path.open("ab")
        try:
            subprocess.Popen(
                shlex.split(raw), cwd=runtime_root(),
                env={**os.environ, "ETHOS_VIDEO_RUNTIME_ROOT": str(runtime_root())},
                stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
            )
        finally:
            log.close()
        # The caller performs the final health check; do not sleep for a fixed
        # interval because model loading time varies by GPU and checkpoint cache.
        return True, "started"
    except (OSError, ValueError) as exc:
        return False, f"ETHOS_VIDEO_RUNTIME_START_COMMAND failed: {type(exc).__name__}"


def install_runtime() -> dict[str, Any]:
    if _health_ready():
        return status()
    if not _configured("ETHOS_VIDEO_RUNTIME_INSTALL_COMMAND"):
        return {**status(), "error": "Configure ETHOS_VIDEO_RUNTIME_INSTALL_COMMAND before installation."}
    if not _INSTALL_LOCK.acquire(blocking=False):
        return {**status(), "installing": True}
    try:
        ok, detail = _run_configured("ETHOS_VIDEO_RUNTIME_INSTALL_COMMAND", timeout=7200)
        if not ok:
            return {**status(), "ready": False, "error": detail}
        (runtime_root() / "runtime.ready").write_text("configured\n", encoding="utf-8")
        if _configured("ETHOS_VIDEO_RUNTIME_START_COMMAND"):
            ok, detail = _start_configured()
            if not ok:
                return {**status(), "ready": False, "error": detail}
        result = status()
        if not result["ready"]:
            result["error"] = "Runtime setup completed, but the local inference server is not ready."
        return result
    finally:
        _INSTALL_LOCK.release()


@router.get("/api/ethos-motion/runtime")
def get_runtime_status() -> dict[str, Any]:
    return status()


@router.post("/api/ethos-motion/runtime/question")
def create_runtime_question() -> dict[str, Any]:
    current = status()
    if current["ready"]:
        raise HTTPException(status_code=409, detail="Ethos Motion is already ready.")
    if not current["installable"]:
        raise HTTPException(status_code=409, detail=current["setup_note"])
    return {
        "title": "إعداد Ethos Motion",
        "question": (
            "محرك الفيديو المحلي Ethos Motion غير جاهز. قد يتطلب الإعداد GPU ومساحة تخزين "
            "وتنزيل أوزان نموذج كبيرة. هل تسمح ببدء الإعداد؟"
        ),
        "decline_reply": "لم يتم تثبيت أو تحميل أي مكوّن، ولا يمكن متابعة التوليد المحلي.",
        "choices": [
            {"value": "approve", "label": "السماح بإعداد Ethos Motion"},
            {"value": "decline", "label": "لا، لا تقم بالإعداد"},
        ],
    }


@router.post("/api/ethos-motion/runtime/install")
def install_runtime_route(body: RuntimeInstallBody) -> dict[str, Any]:
    if not body.approved:
        return {**status(), "requires_confirmation": True}
    return {**install_runtime(), "installing": False}
