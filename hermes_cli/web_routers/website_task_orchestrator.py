"""Internal routing and worker boundary for Website Builder tasks.

The selected engine is deliberately an implementation detail: callers receive only
normalized website files and a short summary. OpenCode is run as a subprocess in a
project source directory with a minimal environment and an inline deny-by-default
configuration for paths outside that directory.
"""
from __future__ import annotations

import json
import os
import socket
import shutil
import subprocess
import sys
import tempfile
import time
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


def _worker_env(project: Path, *, proxy_port: int | None = None) -> dict[str, str]:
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
            "provider": {
                "hermes-proxy": {
                    "npm": "@ai-sdk/openai-compatible",
                    "name": "Hermes OpenAI-compatible proxy",
                    "options": {"baseURL": f"http://127.0.0.1:{proxy_port}/v1", "apiKey": "proxy"},
                    "models": {"gpt-5-mini": {"name": "GPT-5 mini"}},
                }
            } if proxy_port else {},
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


def _start_compat_proxy() -> tuple[subprocess.Popen[bytes], int] | None:
    upstream = (os.getenv("OPENAI_BASE_URL") or os.getenv("OPENAI_API_BASE") or "").strip().rstrip("/")
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not upstream or not api_key:
        return None
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
    proxy_home = tempfile.mkdtemp(prefix="opencode-proxy-home-")
    proxy_env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": proxy_home,
        "OPENCODE_UPSTREAM_BASE_URL": upstream,
        "OPENCODE_UPSTREAM_API_KEY": api_key,
        "OPENCODE_PROXY_PORT": str(port),
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "hermes_cli.web_routers.opencode_compat_proxy"],
        env=proxy_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(0.1)
    return process, port


def _opencode_binary() -> str | None:
    configured = os.getenv("OPENCODE_BIN", "").strip()
    candidates = [configured] if configured else ["opencode", str(Path.home() / ".opencode" / "bin" / "opencode")]
    for candidate in candidates:
        if candidate and (Path(candidate).is_file() or shutil.which(candidate)):
            return str(Path(candidate).expanduser()) if Path(candidate).is_file() else shutil.which(candidate)
    return None


def _prune_worker_artifacts(source: Path) -> None:
    """Keep dependency and build caches out of the persisted website project."""
    for name in ("node_modules", "dist"):
        artifact = source / name
        if artifact.is_dir():
            shutil.rmtree(artifact, ignore_errors=True)


def run_opencode(
    project: Path,
    instruction: str,
    *,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    timeout: int = 300,
) -> dict[str, Any]:
    """Run OpenCode against only ``project/source`` and return normalized files.

    OpenCode edits the workspace directly. We intentionally read the resulting files
    through the Website Builder validator instead of trusting tool output or logs.
    """
    sandbox_mode = os.getenv("HERMES_OPENCODE_SANDBOX", "process").strip().lower()
    resolved = _opencode_binary()
    if sandbox_mode == "docker":
        image = os.getenv("HERMES_OPENCODE_SANDBOX_IMAGE", "hermes-opencode-sandbox:latest").strip()
        source = (project / "source").resolve()
        source.mkdir(mode=0o700, parents=True, exist_ok=True)
        prompt = (
            "Work only inside /workspace. Implement the requested website change. "
            "Do not access outside the workspace or credentials. You may run npm install and npm run build only inside the workspace when package.json requires it. "
            "Do not include node_modules or build output in the final project files. Preserve useful files and ensure an entry page exists.\n\n"
            f"Task: {instruction}"
        )
        docker_env = {"HOME": "/tmp/opencode-home", "TMPDIR": "/tmp", "NODE_ENV": "production"}
        command = ["docker", "run", "--rm", "--network", "none", "--cpus", "0.75", "--memory", "1536m", "--pids-limit", "128", "--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=512m", "--mount", f"type=bind,src={source},dst=/workspace", "--workdir", "/workspace"]
        for key, value in docker_env.items():
            command.extend(["--env", f"{key}={value}"])
        command.extend([image, "opencode", "run", "--standalone", "--model", "openai/gpt-5-mini", "--format", "json", "--auto", prompt])
        try:
            result = runner(command, cwd=source, env=_worker_env(project), capture_output=True, text=True, timeout=timeout, check=True)
        except FileNotFoundError:
            raise RuntimeError("OpenCode Docker sandbox is unavailable") from None
        except subprocess.TimeoutExpired:
            raise RuntimeError("Complex website task timed out") from None
        except subprocess.CalledProcessError:
            raise RuntimeError("Complex website task failed inside sandbox") from None
        _prune_worker_artifacts(source)
        return {"name": "Website project", "summary": "Website task completed in sandbox", "files": {str(p.relative_to(source)).replace(os.sep, "/"): p.read_text(encoding="utf-8", errors="replace") for p in source.rglob("*") if p.is_file() and p.stat().st_size <= 1_000_000 and not any(part.startswith(".") or part in {"node_modules", "dist"} for part in p.relative_to(source).parts)}, "worker_output": (result.stdout or "")[-4000:]}
    if not resolved:
        raise RuntimeError("Complex website tasks are not available on this server")
    source = (project / "source").resolve()
    source.mkdir(mode=0o700, parents=True, exist_ok=True)
    prompt = (
        "Work only inside the current project directory. Implement the requested website change. "
        "Do not access parent directories, home directories, environment files, or credentials. You may run npm install and npm run build only inside the current project directory when package.json requires it. "
        "Do not include node_modules or build output in the final project files. Preserve existing useful files. Ensure index.html or a src entry exists.\n\n"
        f"Task: {instruction}"
    )
    proxy = _start_compat_proxy() if runner is subprocess.run else None
    proxy_port = proxy[1] if proxy else None
    try:
        result = runner(
            [resolved, "run", "--standalone", "--model", "hermes-proxy/gpt-5-mini" if proxy_port else "openai/gpt-5-mini", "--format", "json", "--auto", prompt],
            cwd=source,
            env=_worker_env(project, proxy_port=proxy_port),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=True,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("Complex website task timed out") from None
    except subprocess.CalledProcessError:
        raise RuntimeError("Complex website task failed") from None
    finally:
        if proxy:
            proxy[0].terminate()
            proxy[0].wait(timeout=5)
    _prune_worker_artifacts(source)
    files: dict[str, str] = {}
    for path in source.rglob("*"):
        if path.is_file() and not any(part.startswith(".") or part in {"node_modules", "dist"} for part in path.relative_to(source).parts):
            if path.stat().st_size <= 1_000_000:
                files[str(path.relative_to(source)).replace(os.sep, "/")] = path.read_text(encoding="utf-8", errors="replace")
    return {"name": "Website project", "summary": "Website task completed", "files": files, "worker_output": (result.stdout or "")[-4000:]}


def run_task(project: Path, instruction: str, hermes_generator: Callable[[str, dict[str, str]], dict[str, Any]], *, existing: dict[str, str] | None = None) -> tuple[Engine, dict[str, Any]]:
    engine = choose_engine(instruction)
    current = _current_source(project) if existing is None else existing
    if engine == "opencode":
        # OpenCode is the preferred isolated coding worker, but it is optional on
        # lightweight deployments. Keep complex website creation usable by falling
        # back to the configured Hermes generator instead of returning a hard 500.
        sandbox_mode = os.getenv("HERMES_OPENCODE_SANDBOX", "process").strip().lower()
        if sandbox_mode != "docker" and not _opencode_binary():
            return "hermes", hermes_generator(instruction, current)
        return engine, run_opencode(project, instruction)
    return engine, hermes_generator(instruction, current)


def _current_source(project: Path) -> dict[str, str]:
    source = project / "source"
    return {
        str(path.relative_to(source)).replace(os.sep, "/"): path.read_text(encoding="utf-8", errors="replace")
        for path in source.rglob("*")
        if path.is_file() and path.stat().st_size <= 80_000 and not any(part.startswith(".") for part in path.relative_to(source).parts) and not any(part == "dist" for part in path.relative_to(source).parts)
    }


__all__ = ["choose_engine", "run_opencode", "run_task"]
