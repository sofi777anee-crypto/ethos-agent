"""Internal routing and worker boundary for Website Builder tasks.

The selected engine is deliberately an implementation detail: callers receive only
normalized website files and a short summary. OpenCode is run as a subprocess in a
project source directory with a minimal environment and an inline deny-by-default
configuration for paths outside that directory.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable, Literal

Engine = Literal["hermes", "opencode"]

_SIMPLE_MARKERS = (
    "change text", "update title", "change color", "small css", "css tweak",
    "add a static section", "modify description", "تغيير النص", "تعديل العنوان",
    "تغيير اللون", "تعديل css", "قسم ثابت", "الوصف",
)
_COMPLEX_MARKERS = (
    "react", "vue", "svelte", "typescript", "npm install", "npm run build", "build",
    "test", "tests", "typescript error", "refactor", "multiple files", "interactive",
    "component", "form validation", "dark mode", "responsive", "filterable",
    "إعادة هيكلة", "إصلاح فشل البناء", "اختبارات", "تثبيت مكتبات", "عدة ملفات",
    "تطبيق تفاعلي", "مكوّن تفاعلي", "نموذج تسجيل", "وضع داكن", "متجاوب",
    "قائمة قابلة للفلترة", "تحقق من البناء", "نفّذ build", "تنفيذ build",
)


def choose_engine(instruction: str) -> Engine:
    """Route simple copy/style edits to Hermes and coding work to OpenCode."""
    text = " ".join(str(instruction or "").lower().split())
    if any(marker in text for marker in _COMPLEX_MARKERS):
        return "opencode"
    if any(marker in text for marker in _SIMPLE_MARKERS) or len(text) <= 240:
        return "hermes"
    return "opencode"


def _worker_env(project: Path) -> dict[str, str]:
    """Return an allowlisted environment; no application secrets enter the worker."""
    home = project / ".worker-home"
    home.mkdir(mode=0o700, exist_ok=True)
    return {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(home),
        "TMPDIR": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "NODE_ENV": "production",
        "OPENCODE_CONFIG_CONTENT": json.dumps({
            "$schema": "https://opencode.ai/config.json",
            "permission": {
                "*": "deny",
                "read": "allow",
                "glob": "allow",
                "grep": "allow",
                "edit": "allow",
                "bash": {"*": "deny", "npm *": "allow", "node *": "allow", "python *": "allow"},
                "external_directory": "deny",
                "webfetch": "deny",
                "websearch": "deny",
                "task": "deny",
            },
        }),
    }


def _opencode_binary() -> str | None:
    configured = os.getenv("OPENCODE_BIN", "").strip()
    candidates = [configured] if configured else ["opencode", str(Path.home() / ".opencode" / "bin" / "opencode")]
    for candidate in candidates:
        if candidate and (Path(candidate).is_file() or shutil.which(candidate)):
            return str(Path(candidate).expanduser()) if Path(candidate).is_file() else shutil.which(candidate)
    return None


def run_opencode(
    project: Path,
    instruction: str,
    *,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    timeout: int = 120,
) -> dict[str, Any]:
    """Run OpenCode against only ``project/source`` and return normalized files.

    OpenCode edits the workspace directly. We intentionally read the resulting files
    through the Website Builder validator instead of trusting tool output or logs.
    """
    resolved = _opencode_binary()
    if not resolved:
        raise RuntimeError("Complex website tasks are not available on this server")
    source = (project / "source").resolve()
    source.mkdir(mode=0o700, parents=True, exist_ok=True)
    prompt = (
        "Work only inside the current project directory. Implement the requested website change. "
        "Do not access parent directories, home directories, environment files, credentials, or the network. "
        "Do not install packages. Preserve existing useful files. Ensure index.html or a src entry exists.\n\n"
        f"Task: {instruction}"
    )
    try:
        result = runner(
            [resolved, "run", "--dir", str(source), "--format", "json", "--auto", prompt],
            cwd=source,
            env=_worker_env(project),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=True,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("Complex website task timed out") from None
    except subprocess.CalledProcessError:
        raise RuntimeError("Complex website task failed") from None
    files: dict[str, str] = {}
    for path in source.rglob("*"):
        if path.is_file() and not any(part.startswith(".") for part in path.relative_to(source).parts):
            if path.stat().st_size <= 1_000_000:
                files[str(path.relative_to(source)).replace(os.sep, "/")] = path.read_text(encoding="utf-8", errors="replace")
    return {"name": "Website project", "summary": "Website task completed", "files": files, "worker_output": (result.stdout or "")[-4000:]}


def run_task(project: Path, instruction: str, hermes_generator: Callable[[str, dict[str, str]], dict[str, Any]]) -> tuple[Engine, dict[str, Any]]:
    engine = choose_engine(instruction)
    if engine == "opencode":
        return engine, run_opencode(project, instruction)
    return engine, hermes_generator(instruction, _current_source(project))


def _current_source(project: Path) -> dict[str, str]:
    source = project / "source"
    return {
        str(path.relative_to(source)).replace(os.sep, "/"): path.read_text(encoding="utf-8", errors="replace")
        for path in source.rglob("*")
        if path.is_file() and path.stat().st_size <= 80_000 and not any(part.startswith(".") for part in path.relative_to(source).parts)
    }


__all__ = ["choose_engine", "run_opencode", "run_task"]
