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
import queue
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

Engine = Literal["ethos", "opencode"]


def _opencode_model() -> str:
    """Select the coding model without hard-coding a low-capability default."""
    return os.getenv("ETHOS_OPENCODE_MODEL", "openai/gpt-5.5").strip() or "openai/gpt-5.5"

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
                "ethos-proxy": {
                    "npm": "@ai-sdk/openai-compatible",
                    "name": "Ethos OpenAI-compatible proxy",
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


def _start_compat_proxy(
    *, subscription_subject_id: str, session_id: str,
) -> tuple[subprocess.Popen[bytes], int] | None:
    upstream = (os.getenv("OPENAI_BASE_URL") or os.getenv("OPENAI_API_BASE") or "").strip().rstrip("/")
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not upstream or not api_key:
        return None
    subject_id = str(subscription_subject_id or "").strip()
    if not subject_id:
        raise RuntimeError("Website generation requires a verified subscription owner for cost metering")
    from ethos_constants import get_process_ethos_home
    from ethos_cli.subscription_store import PLANS, get_state, subscription_home_for_subject
    subject_home = subscription_home_for_subject(get_process_ethos_home(), subject_id)
    state = get_state(subject_home, subject_id)
    plan = PLANS.get(state.plan) or {}
    if state.status not in {"active", "trialing"} or "website_creation" not in plan.get("features", ()):
        raise RuntimeError("website_creation subscription feature required")
    configured_model = _opencode_model()
    provider = configured_model.split("/", 1)[0] if "/" in configured_model else "openai-api"
    if provider == "openai":
        provider = "openai-api"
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
        "OPENCODE_SUBSCRIPTION_SUBJECT_ID": subject_id,
        "OPENCODE_SUBSCRIPTION_HOME": str(subject_home),
        "OPENCODE_SUBSCRIPTION_SESSION_ID": str(session_id or "website-generation"),
        "OPENCODE_METER_PROVIDER": provider,
        "OPENCODE_METER_FEATURE": "website_creation",
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "ethos_cli.web_routers.opencode_compat_proxy"],
        env=proxy_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(0.1)
    return process, port


def _opencode_binary() -> str | None:
    from ethos_cli.web_routers.ethos_code_runtime import resolve_binary
    return resolve_binary()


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


def _terminate_process(process: subprocess.Popen[str]) -> None:
    """Terminate the worker and its children without touching unrelated apps."""
    try:
        if os.name == "posix":
            getattr(os, "killpg")(process.pid, signal.SIGTERM)
        else:
            process.terminate()
        process.wait(timeout=5)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        if process.poll() is None:
            if os.name == "posix":
                getattr(os, "killpg")(process.pid, getattr(signal, "SIGKILL", signal.SIGTERM))
            else:
                process.kill()
            process.wait(timeout=5)


def _normalized_opencode_tool_event(line: str) -> dict[str, Any] | None:
    """Normalize one OpenCode JSONL tool result without retaining tool payloads."""
    try:
        event = json.loads(line)
    except (TypeError, ValueError):
        return None
    if not isinstance(event, dict) or event.get("type") != "tool_use":
        return None
    part = event.get("part")
    if not isinstance(part, dict) or part.get("type") != "tool":
        return None
    state = part.get("state")
    if not isinstance(state, dict) or state.get("status") not in {"completed", "error"}:
        return None
    name = str(part.get("tool") or "OpenCode tool").replace("\n", " ").replace("\r", " ")[:80]
    part_id = str(part.get("callID") or part.get("id") or event.get("timestamp") or name)[:160]
    timing = state.get("time") if isinstance(state.get("time"), dict) else {}
    start = timing.get("start")
    end = timing.get("end")
    started_at_ms = int(start) if isinstance(start, (int, float)) and start > 0 else int(event.get("timestamp") or time.time() * 1000)
    duration_ms = max(0, int(end - start)) if isinstance(start, (int, float)) and isinstance(end, (int, float)) else None
    status = "failed" if state.get("status") == "error" else "complete"
    return {
        "id": f"opencode:{part_id}",
        "name": name,
        "description": f"خطوة OpenCode: {name}",
        "status": status,
        "started_at_ms": started_at_ms,
        "duration_ms": duration_ms,
    }


def _emit_opencode_tool_events(output: str, callback: Callable[[dict[str, Any]], None] | None) -> None:
    if callback is None:
        return
    for line in output.splitlines():
        normalized = _normalized_opencode_tool_event(line)
        if normalized is None:
            continue
        try:
            callback(normalized)
        except Exception:
            # Observability must never turn a successful coding run into a failure.
            continue


def _run_cancellable_process(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: int,
    cancel_event: threading.Event | None,
    event_callback: Callable[[dict[str, Any]], None] | None = None,
) -> subprocess.CompletedProcess[str]:
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        start_new_session=os.name == "posix",
    )
    deadline = time.monotonic() + timeout
    output_queue: queue.Queue[tuple[str, str | None]] = queue.Queue()
    stdout_lines: list[str] = []
    stderr_lines: list[str] = []

    def read_stream(name: str, stream: Any) -> None:
        try:
            for line in iter(stream.readline, ""):
                output_queue.put((name, line))
        finally:
            output_queue.put((name, None))

    readers = [
        threading.Thread(target=read_stream, args=("stdout", process.stdout), daemon=True),
        threading.Thread(target=read_stream, args=("stderr", process.stderr), daemon=True),
    ]
    for reader in readers:
        reader.start()

    open_streams = len(readers)
    termination_error: RuntimeError | subprocess.TimeoutExpired | None = None
    while open_streams:
        if termination_error is None and cancel_event is not None and cancel_event.is_set():
            _terminate_process(process)
            termination_error = RuntimeError("Website job cancelled")
        elif termination_error is None and time.monotonic() >= deadline:
            _terminate_process(process)
            termination_error = subprocess.TimeoutExpired(command, timeout)
        try:
            name, line = output_queue.get(timeout=0.1)
        except queue.Empty:
            continue
        if line is None:
            open_streams -= 1
            continue
        if name == "stdout":
            stdout_lines.append(line)
            normalized = _normalized_opencode_tool_event(line)
            if normalized is not None and event_callback is not None:
                try:
                    event_callback(normalized)
                except Exception:
                    continue
        else:
            stderr_lines.append(line)
    for reader in readers:
        reader.join(timeout=1)
    stdout, stderr = "".join(stdout_lines), "".join(stderr_lines)
    if termination_error is not None:
        raise termination_error
    returncode = process.wait()
    result = subprocess.CompletedProcess(command, returncode, stdout, stderr)
    if returncode:
        raise subprocess.CalledProcessError(returncode, command, output=stdout, stderr=stderr)
    return result


def run_opencode(
    project: Path,
    instruction: str,
    *,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    timeout: int | None = None,
    cancel_event: threading.Event | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    subscription_subject_id: str | None = None,
    subscription_session_id: str | None = None,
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
            timeout = max(60, int(os.getenv("ETHOS_OPENCODE_TIMEOUT_SECONDS", "1800")))
        except ValueError:
            timeout = 1800
    sandbox_mode = os.getenv("ETHOS_OPENCODE_SANDBOX", "process").strip().lower()
    resolved = _opencode_binary()
    if sandbox_mode == "docker":
        image = os.getenv("ETHOS_OPENCODE_SANDBOX_IMAGE", "ethos-opencode-sandbox:latest").strip()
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
            result = _run_cancellable_process(command, cwd=source, env=_worker_env(project), timeout=timeout, cancel_event=cancel_event, event_callback=on_event) if runner is subprocess.run else runner(command, cwd=source, env=_worker_env(project), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=True)
            if runner is not subprocess.run:
                _emit_opencode_tool_events(result.stdout or "", on_event)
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
        raise RuntimeError("Ethos Code غير متاح على هذا الخادم")
    source = (project / "source").resolve()
    source.mkdir(mode=0o700, parents=True, exist_ok=True)
    before_files = _file_fingerprints(source)
    prompt = (
        "Implement the requested website change at desktop-agent quality. You may use the available coding tools, web research, sub-tasks, and build commands when useful. "
        "Do not expose, copy, or print credentials or secrets. Keep generated website files in the current project directory, exclude node_modules and build output from the final project files, preserve useful existing files, and ensure index.html or a src entry exists.\n\n"
        f"Task: {instruction}"
    )
    proxy = (_start_compat_proxy(
        subscription_subject_id=str(subscription_subject_id or ""),
        session_id=str(subscription_session_id or project.name),
    ) if runner is subprocess.run else None)
    proxy_port = proxy[1] if proxy else None
    try:
        command = [resolved, "run", "--model", f"ethos-proxy/{_opencode_model().split('/', 1)[-1]}" if proxy_port else _opencode_model(), "--format", "json", "--auto", prompt]
        result = _run_cancellable_process(command, cwd=source, env=_worker_env(project, proxy_port=proxy_port), timeout=timeout, cancel_event=cancel_event, event_callback=on_event) if runner is subprocess.run else runner(command, cwd=source, env=_worker_env(project, proxy_port=proxy_port), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=True)
        if runner is not subprocess.run:
            _emit_opencode_tool_events(result.stdout or "", on_event)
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


def run_task(project: Path, instruction: str, ethos_generator: Callable[[str, dict[str, str]], dict[str, Any]], *, existing: dict[str, str] | None = None, cancel_event: threading.Event | None = None, on_event: Callable[[dict[str, Any]], None] | None = None, subscription_subject_id: str | None = None, subscription_session_id: str | None = None) -> tuple[Engine, dict[str, Any]]:
    engine = choose_engine(instruction)
    current = _current_source(project) if existing is None else existing
    if engine == "opencode":
        # OpenCode is the sole coding worker. Never silently label Ethos output as
        # OpenCode when the worker is unavailable.
        sandbox_mode = os.getenv("ETHOS_OPENCODE_SANDBOX", "process").strip().lower()
        if sandbox_mode != "docker" and not _opencode_binary():
            raise RuntimeError("Ethos Code مطلوب لمهام إنشاء المواقع لكنه غير متاح على هذا الخادم")
        return engine, run_opencode(
            project, instruction, cancel_event=cancel_event, on_event=on_event,
            subscription_subject_id=subscription_subject_id,
            subscription_session_id=subscription_session_id,
        )
    return engine, ethos_generator(instruction, current)


def _current_source(project: Path) -> dict[str, str]:
    source = project / "source"
    return {
        str(path.relative_to(source)).replace(os.sep, "/"): path.read_text(encoding="utf-8", errors="replace")
        for path in source.rglob("*")
        if path.is_file() and path.stat().st_size <= 80_000 and not any(part.startswith(".") for part in path.relative_to(source).parts) and not any(part == "dist" for part in path.relative_to(source).parts)
    }


__all__ = ["choose_engine", "run_opencode", "run_task"]
