"""Internal routing and worker boundary for Website Builder tasks.

The selected engine is deliberately an implementation detail: callers receive only
normalized website files and a short summary. OpenCode is run as a subprocess in a
project source directory with a minimal environment and an inline deny-by-default
configuration for paths outside that directory.
"""
from __future__ import annotations

import json
import hashlib
import os
import signal
import socket
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, Literal

Engine = Literal["hermes", "opencode"]


def _opencode_model() -> str:
    """Select the coding model without hard-coding a low-capability default."""
    return os.getenv("HERMES_OPENCODE_MODEL", "openai/gpt-5.5").strip() or "openai/gpt-5.5"

def choose_engine(instruction: str) -> Engine:
    """Use OpenCode for every website coding task, regardless of complexity."""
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
                    "models": {model_name: {"name": model_name} for model_name in {_opencode_model().split("/", 1)[-1]}},
                }
            } if proxy_port else {},
            # Match the desktop OpenCode workflow: the worker may use its full
            # coding/tool set, while credentials remain excluded from its env.
            "permission": {
                "*": "allow",
                "external_directory": "deny",
                "webfetch": "allow",
                "websearch": "allow",
                "task": "allow",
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
    # Web servers are often launched by a supervisor that does not source the
    # operator's shell profile. Discover npm-installed OpenCode binaries from
    # NVM installations as well, so website tasks do not fail merely because
    # the service inherited a minimal PATH.
    nvm_root = Path.home() / ".nvm" / "versions" / "node"
    if not configured and nvm_root.is_dir():
        candidates.extend(str(path / "bin" / "opencode") for path in sorted(nvm_root.iterdir(), reverse=True) if path.is_dir())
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


def _reject_source_symlinks(source: Path) -> None:
    """Do not let worker output read files outside the project through links."""
    for path in source.rglob("*"):
        if path.is_symlink():
            raise RuntimeError(f"Symlinked website files are not allowed: {path.name}")


def _validate_worker_files(source: Path) -> None:
    """Reject credentials, private keys, and executable artifacts from worker output."""
    blocked_names = {".env", ".env.local", ".env.production", "id_rsa", "id_ed25519", "credentials.json"}
    blocked_suffixes = {".pem", ".key", ".p12", ".pfx"}
    for path in source.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(source)
        if any(part in {".git", ".ssh", ".aws", ".config"} for part in relative.parts):
            raise RuntimeError(f"Protected worker path is not allowed: {relative}")
        if path.name in blocked_names or path.suffix.lower() in blocked_suffixes:
            raise RuntimeError(f"Sensitive worker file is not allowed: {relative}")
        if path.stat().st_mode & 0o111:
            raise RuntimeError(f"Executable website artifact is not allowed: {relative}")


def _file_fingerprints(source: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in source.rglob("*"):
        if path.is_file() and not any(part.startswith(".") or part in {"node_modules", "dist"} for part in path.relative_to(source).parts) and path.stat().st_size <= 1_000_000:
            result[str(path.relative_to(source)).replace(os.sep, "/")] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def _worker_audit(before: dict[str, str], after: dict[str, str]) -> dict[str, Any]:
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    modified = sorted(path for path in set(before) & set(after) if before[path] != after[path])
    return {"added": added[:200], "removed": removed[:200], "modified": modified[:200], "counts": {"added": len(added), "removed": len(removed), "modified": len(modified)}}


def _terminate_process(process: subprocess.Popen[str], *, os_name: str | None = None) -> None:
    """Terminate the worker tree without touching unrelated processes."""
    is_posix = (os.name if os_name is None else os_name) == "posix"
    killpg = getattr(os, "killpg", None) if is_posix else None
    term_signal = getattr(signal, "SIGTERM", None) if is_posix else None
    kill_signal = getattr(signal, "SIGKILL", None) if is_posix else None

    def signal_process_group(sig: int) -> None:
        if not callable(killpg):
            return
        try:
            # Popen uses start_new_session on POSIX, so this is the worker's
            # isolated group and can never include the dashboard process.
            killpg(process.pid, sig)
        except (ProcessLookupError, PermissionError, OSError):
            pass

    try:
        if is_posix and callable(killpg) and term_signal is not None:
            signal_process_group(term_signal)
        elif is_posix:
            process.terminate()
        else:
            # Windows has no POSIX process groups. The shared helper uses taskkill
            # /T /F so descendants of the isolated worker are force-terminated too.
            from agent.deadline import kill_process_tree
            kill_process_tree(process.pid)
        process.wait(timeout=5)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        if process.poll() is None:
            if is_posix and callable(killpg) and kill_signal is not None:
                signal_process_group(kill_signal)
            elif is_posix:
                process.kill()
            else:
                from agent.deadline import kill_process_tree
                kill_process_tree(process.pid)
            process.wait(timeout=5)
    finally:
        # wait() tracks only the group leader. Escalate the isolated group even
        # if that leader exited on SIGTERM while a descendant remained alive.
        if is_posix and callable(killpg) and kill_signal is not None:
            signal_process_group(kill_signal)


def _run_cancellable_process(command: list[str], *, cwd: Path, env: dict[str, str], timeout: int, cancel_event: threading.Event | None) -> subprocess.CompletedProcess[str]:
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        start_new_session=os.name == "posix",
    )
    deadline = time.monotonic() + timeout
    while process.poll() is None:
        if cancel_event is not None and cancel_event.is_set():
            _terminate_process(process)
            raise RuntimeError("Website job cancelled")
        if time.monotonic() >= deadline:
            _terminate_process(process)
            raise subprocess.TimeoutExpired(command, timeout)
        time.sleep(0.1)
    stdout, stderr = process.communicate()
    result = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
    if process.returncode:
        raise subprocess.CalledProcessError(process.returncode, command, output=stdout, stderr=stderr)
    return result


def run_opencode(
    project: Path,
    instruction: str,
    *,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    timeout: int | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Run OpenCode against only ``project/source`` and return normalized files.

    OpenCode edits the workspace directly. We intentionally read the resulting files
    through the Website Builder validator instead of trusting tool output or logs.
    """
    # Complex website tasks may install dependencies, create many files, and run
    # a build before returning. Keep the default generous while allowing a
    # deployment to tune it without changing source code.
    if timeout is None:
        try:
            timeout = max(60, int(os.getenv("HERMES_OPENCODE_TIMEOUT_SECONDS", "1800")))
        except ValueError:
            timeout = 1800
    sandbox_mode = os.getenv("HERMES_OPENCODE_SANDBOX", "process").strip().lower()
    resolved = _opencode_binary()
    if sandbox_mode == "docker":
        image = os.getenv("HERMES_OPENCODE_SANDBOX_IMAGE", "hermes-opencode-sandbox:latest").strip()
        source = (project / "source").resolve()
        source.mkdir(mode=0o700, parents=True, exist_ok=True)
        before_files = _file_fingerprints(source)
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
        command.extend([image, "opencode", "run", "--model", _opencode_model(), "--format", "json", "--auto", prompt])
        try:
            result = _run_cancellable_process(command, cwd=source, env=_worker_env(project), timeout=timeout, cancel_event=cancel_event) if runner is subprocess.run else runner(command, cwd=source, env=_worker_env(project), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=True)
        except FileNotFoundError:
            raise RuntimeError("OpenCode Docker sandbox is unavailable") from None
        except subprocess.TimeoutExpired:
            raise RuntimeError("Complex website task timed out") from None
        except subprocess.CalledProcessError:
            raise RuntimeError("Complex website task failed inside sandbox") from None
        _prune_worker_artifacts(source)
        _reject_source_symlinks(source)
        _validate_worker_files(source)
        after_files = _file_fingerprints(source)
        return {"name": "Website project", "summary": "Website task completed in sandbox", "files": {str(p.relative_to(source)).replace(os.sep, "/"): p.read_text(encoding="utf-8", errors="replace") for p in source.rglob("*") if p.is_file() and p.stat().st_size <= 1_000_000 and not any(part.startswith(".") or part in {"node_modules", "dist"} for part in p.relative_to(source).parts)}, "worker_output": (result.stdout or "")[-4000:], "worker_audit": _worker_audit(before_files, after_files)}
    if not resolved:
        raise RuntimeError("Complex website tasks are not available on this server")
    source = (project / "source").resolve()
    source.mkdir(mode=0o700, parents=True, exist_ok=True)
    before_files = _file_fingerprints(source)
    prompt = (
        "Implement the requested website change at desktop-agent quality. You may use the available coding tools, web research, sub-tasks, and build commands when useful. "
        "Do not expose, copy, or print credentials or secrets. Keep generated website files in the current project directory, exclude node_modules and build output from the final project files, preserve useful existing files, and ensure index.html or a src entry exists.\n\n"
        f"Task: {instruction}"
    )
    proxy = _start_compat_proxy() if runner is subprocess.run else None
    proxy_port = proxy[1] if proxy else None
    try:
        command = [resolved, "run", "--model", f"hermes-proxy/{_opencode_model().split('/', 1)[-1]}" if proxy_port else _opencode_model(), "--format", "json", "--auto", prompt]
        result = _run_cancellable_process(command, cwd=source, env=_worker_env(project, proxy_port=proxy_port), timeout=timeout, cancel_event=cancel_event) if runner is subprocess.run else runner(command, cwd=source, env=_worker_env(project, proxy_port=proxy_port), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=True)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Complex website task timed out") from None
    except subprocess.CalledProcessError:
        raise RuntimeError("Complex website task failed") from None
    finally:
        if proxy:
            proxy[0].terminate()
            proxy[0].wait(timeout=5)
    _prune_worker_artifacts(source)
    _reject_source_symlinks(source)
    _validate_worker_files(source)
    files: dict[str, str] = {}
    for path in source.rglob("*"):
        if path.is_file() and not any(part.startswith(".") or part in {"node_modules", "dist"} for part in path.relative_to(source).parts):
            if path.stat().st_size <= 1_000_000:
                files[str(path.relative_to(source)).replace(os.sep, "/")] = path.read_text(encoding="utf-8", errors="replace")
    return {"name": "Website project", "summary": "Website task completed", "files": files, "worker_output": (result.stdout or "")[-4000:], "worker_audit": _worker_audit(before_files, _file_fingerprints(source))}


def run_task(project: Path, instruction: str, hermes_generator: Callable[[str, dict[str, str]], dict[str, Any]], *, existing: dict[str, str] | None = None, cancel_event: threading.Event | None = None) -> tuple[Engine, dict[str, Any]]:
    engine = choose_engine(instruction)
    current = _current_source(project) if existing is None else existing
    if engine == "opencode":
        # OpenCode is the sole coding worker. Never silently label Hermes output as
        # OpenCode when the worker is unavailable.
        sandbox_mode = os.getenv("HERMES_OPENCODE_SANDBOX", "process").strip().lower()
        if sandbox_mode != "docker" and not _opencode_binary():
            raise RuntimeError("OpenCode is required for website coding tasks but is not available on this server")
        return engine, run_opencode(project, instruction, cancel_event=cancel_event)
    return engine, hermes_generator(instruction, current)


def _current_source(project: Path) -> dict[str, str]:
    source = project / "source"
    return {
        str(path.relative_to(source)).replace(os.sep, "/"): path.read_text(encoding="utf-8", errors="replace")
        for path in source.rglob("*")
        if path.is_file() and path.stat().st_size <= 80_000 and not any(part.startswith(".") for part in path.relative_to(source).parts) and not any(part == "dist" for part in path.relative_to(source).parts)
    }


__all__ = ["choose_engine", "run_opencode", "run_task"]
