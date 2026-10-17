"""User-scoped coding runtime detection and consented installation for the web dashboard."""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from ethos_cli.config import get_ethos_home

router = APIRouter()
_PACKAGE = "opencode-ai"
_INSTALL_LOCK = threading.Lock()


class RuntimeInstallBody(BaseModel):
    approved: bool = False


def _runtime_root() -> Path:
    root = (get_ethos_home() / "runtimes" / "ethos-code").resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def resolve_binary() -> str | None:
    configured = os.getenv("OPENCODE_BIN", "").strip()
    candidates = [configured] if configured else []
    root = _runtime_root()
    candidates.extend([
        str(root / "node_modules" / ".bin" / "opencode"),
        str(root / "node_modules" / ".bin" / "opencode.exe"),
        "opencode",
        str(Path.home() / ".opencode" / "bin" / "opencode"),
    ])
    for candidate in candidates:
        if not candidate:
            continue
        path = Path(candidate).expanduser()
        if path.is_file() and (os.access(path, os.X_OK) or path.suffix.lower() in {".cmd", ".exe"}):
            return str(path)
        found = shutil.which(candidate)
        if found:
            return found
    return None


def _npm_binary() -> str | None:
    try:
        from ethos_constants import find_node_executable
        return find_node_executable("npm") or shutil.which("npm")
    except Exception:
        return shutil.which("npm")


def status() -> dict[str, Any]:
    binary = resolve_binary()
    npm = _npm_binary()
    return {
        "display_name": "Ethos Code",
        "ready": bool(binary),
        "installable": bool(npm),
        "installing": _INSTALL_LOCK.locked(),
        "message": "Ethos Code جاهز للاستخدام." if binary else (
            "يحتاج Ethos Code إلى تثبيت داخل مساحة Ethos." if npm else
            "تعذر العثور على مدير الحزم المطلوب لتثبيت Ethos Code."
        ),
    }


def _install() -> dict[str, Any]:
    npm = _npm_binary()
    if not npm:
        return {**status(), "ready": False, "installable": False, "error": "تعذر العثور على مدير الحزم لتثبيت Ethos Code."}
    root = _runtime_root()
    env = os.environ.copy()
    env.update({"HOME": str(root), "NPM_CONFIG_PREFIX": str(root), "NPM_CONFIG_AUDIT": "false", "NPM_CONFIG_FUND": "false"})
    try:
        subprocess.run(
            [npm, "install", "--prefix", str(root), "--no-package-lock", "--no-audit", "--no-fund", "--progress=false", _PACKAGE],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=900,
            check=True,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
        return {**status(), "ready": False, "error": "تعذر تثبيت Ethos Code. تحقق من اتصال الإنترنت ثم حاول مرة أخرى."}
    result = status()
    if not result["ready"]:
        result["error"] = "اكتمل التثبيت، لكن تعذر التحقق من جاهزية Ethos Code."
    return result


@router.get("/api/ethos-code/runtime")
def get_runtime_status() -> dict[str, Any]:
    return status()


@router.post("/api/ethos-code/runtime/install")
def install_runtime(body: RuntimeInstallBody) -> dict[str, Any]:
    if not body.approved:
        return {**status(), "requires_confirmation": True, "confirmation_message": "يحتاج إنشاء المواقع إلى Ethos Code. هل تسمح بتثبيته داخل مساحة Ethos؟ لن تُستخدم صلاحيات administrator."}
    if resolve_binary():
        return status()
    if not _INSTALL_LOCK.acquire(blocking=False):
        return {**status(), "installing": True, "message": "جارٍ تجهيز Ethos Code…"}
    try:
        return _install()
    finally:
        _INSTALL_LOCK.release()
