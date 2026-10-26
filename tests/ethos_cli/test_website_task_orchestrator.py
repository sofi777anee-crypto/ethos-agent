from pathlib import Path
import json
import subprocess
import sys
import threading

import pytest

from ethos_cli.web_routers import website_task_orchestrator as orchestrator


def test_simple_task_routes_to_opencode():
    assert orchestrator.choose_engine("change the title text") == "opencode"


def test_complex_task_routes_to_opencode():
    assert orchestrator.choose_engine("create a React app with tests") == "opencode"


def test_complex_arabic_website_task_routes_to_opencode():
    instruction = (
        "أنشئ موقعًا عربيًا RTL لمنصة تعليمية باسم مسار. أضف مكوّن تفاعلي "
        "ونموذج تسجيل مع تحقق من الحقول ووضع داكن وتصميم متجاوب، ثم نفّذ build "
        "وتحقق من عدم وجود أخطاء."
    )
    assert orchestrator.choose_engine(instruction) == "opencode"


def test_opencode_uses_project_directory_and_allowlisted_environment(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    captured = {}

    def fake_runner(command, **kwargs):
        captured.update(command=command, kwargs=kwargs)
        (source / "index.html").write_text("<main>ok</main>")
        return subprocess.CompletedProcess(command, 0, stdout='{"type":"text"}', stderr="")

    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: "/usr/bin/opencode")
    result = orchestrator.run_opencode(tmp_path, "create a React app", runner=fake_runner)
    assert result["files"]["index.html"] == "<main>ok</main>"
    assert captured["kwargs"]["cwd"] == source.resolve()
    env = captured["kwargs"]["env"]
    assert "OPENAI_API_KEY" not in env
    assert "BUILT_IN_FORGE_API_KEY" not in env
    assert env["HOME"].startswith(str(tmp_path))
    assert "--dir" not in captured["command"]
    assert "--variant" not in captured["command"]
    assert captured["command"][0] == "/usr/bin/opencode"
    assert captured["command"][1:4] == ["run", "--model", "openai/gpt-5.5"]
    assert env["OPENCODE_CONFIG_CONTENT"]


def test_opencode_model_can_be_configured(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    captured = {}

    def fake_runner(command, **kwargs):
        captured.update(command=command, kwargs=kwargs)
        (source / "index.html").write_text("<main>ok</main>")
        return subprocess.CompletedProcess(command, 0, stdout="{}", stderr="")

    monkeypatch.setenv("ETHOS_OPENCODE_MODEL", "openai/gpt-5.4-pro")
    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: "/usr/bin/opencode")
    orchestrator.run_opencode(tmp_path, "create a React app", runner=fake_runner)
    assert captured["command"][1:4] == ["run", "--model", "openai/gpt-5.4-pro"]


def test_opencode_returns_worker_audit(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    (source / "old.html").write_text("old")

    def fake_runner(command, **kwargs):
        (source / "old.html").write_text("updated")
        (source / "new.html").write_text("new")
        return subprocess.CompletedProcess(command, 0, stdout="{}", stderr="")

    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: "/usr/bin/opencode")
    result = orchestrator.run_opencode(tmp_path, "edit site", runner=fake_runner)
    assert result["worker_audit"]["counts"] == {"added": 1, "removed": 0, "modified": 1}


def test_opencode_normalizes_json_tool_events_without_storing_payloads(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    payload = {
        "type": "tool_use",
        "timestamp": 5_000,
        "part": {
            "id": "part-1",
            "callID": "call-1",
            "type": "tool",
            "tool": "write",
            "state": {"status": "completed", "time": {"start": 3_000, "end": 5_000}, "input": {"content": "private source"}, "output": "private result"},
        },
    }
    events = []

    def fake_runner(command, **kwargs):
        (source / "index.html").write_text("<main>ok</main>")
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps(payload) + "\n", stderr="")

    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: "/usr/bin/opencode")
    orchestrator.run_opencode(tmp_path, "create a React app", runner=fake_runner, on_event=events.append)

    assert events == [{
        "id": "opencode:call-1",
        "name": "write",
        "description": "خطوة OpenCode: write",
        "status": "complete",
        "started_at_ms": 3_000,
        "duration_ms": 2_000,
    }]
    assert "private source" not in json.dumps(events)
    assert "private result" not in json.dumps(events)


def test_cancellable_process_streams_json_tool_events(tmp_path):
    payload = {
        "type": "tool_use",
        "timestamp": 5_000,
        "part": {"id": "part-1", "callID": "call-1", "type": "tool", "tool": "read", "state": {"status": "completed", "time": {"start": 3_000, "end": 5_000}}},
    }
    command = [sys.executable, "-c", f"import json,time; print(json.dumps({payload!r}), flush=True); time.sleep(0.6)"]
    observed = threading.Event()
    completed = threading.Event()
    events = []

    def receive(event):
        events.append(event)
        observed.set()

    def run():
        orchestrator._run_cancellable_process(command, cwd=tmp_path, env={}, timeout=3, cancel_event=None, event_callback=receive)
        completed.set()

    worker = threading.Thread(target=run)
    worker.start()
    assert observed.wait(0.4)
    assert worker.is_alive()
    assert not completed.is_set()
    worker.join(timeout=3)
    assert not worker.is_alive()
    assert events[0]["name"] == "read"


def test_opencode_desktop_tool_permissions_are_enabled(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    captured = {}

    def fake_runner(command, **kwargs):
        captured.update(command=command, kwargs=kwargs)
        (source / "index.html").write_text("<main>ok</main>")
        return subprocess.CompletedProcess(command, 0, stdout="{}", stderr="")

    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: "/usr/bin/opencode")
    orchestrator.run_opencode(tmp_path, "create a React app", runner=fake_runner)
    config = json.loads(captured["kwargs"]["env"]["OPENCODE_CONFIG_CONTENT"])
    permissions = config["permission"]
    assert permissions["*"] == "allow"
    assert permissions["webfetch"] == "allow"
    assert permissions["websearch"] == "allow"
    assert permissions["task"] == "allow"
    assert permissions["external_directory"] == "deny"
    assert "OPENAI_API_KEY" not in captured["kwargs"]["env"]


def test_missing_opencode_is_generic_and_does_not_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: None)
    monkeypatch.setenv("OPENCODE_BIN", "/definitely/missing/opencode")
    with pytest.raises(RuntimeError, match="غير متاح"):
        orchestrator.run_opencode(tmp_path, "create a Vue app")


def test_opencode_discovers_nvm_install_when_path_is_minimal(tmp_path, monkeypatch):
    nvm_binary = tmp_path / ".nvm" / "versions" / "node" / "v22.22.0" / "bin" / "opencode"
    nvm_binary.parent.mkdir(parents=True)
    nvm_binary.write_text("#!/bin/sh\n")
    nvm_binary.chmod(0o755)
    monkeypatch.setattr(orchestrator.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: None)
    monkeypatch.delenv("OPENCODE_BIN", raising=False)
    assert orchestrator._opencode_binary() == str(nvm_binary)


def test_any_task_fails_explicitly_when_opencode_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: None)
    monkeypatch.setenv("OPENCODE_BIN", "/definitely/missing/opencode")
    with pytest.raises(RuntimeError, match="غير متاح"):
        orchestrator.run_task(tmp_path, "change the title text", lambda *_args: {})


def test_timeout_is_normalized(tmp_path, monkeypatch):
    def timeout_runner(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("opencode", 1)

    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: "/usr/bin/opencode")
    with pytest.raises(RuntimeError, match="timed out"):
        orchestrator.run_opencode(tmp_path, "create an app", runner=timeout_runner)


def test_worker_rejects_sensitive_output(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / ".env").write_text("TOKEN=secret")
    with pytest.raises(RuntimeError, match="Sensitive worker file"):
        orchestrator._validate_worker_files(source)


def test_worker_rejects_executable_output(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    script = source / "run.sh"
    script.write_text("#!/bin/sh\n")
    script.chmod(0o700)
    with pytest.raises(RuntimeError, match="Executable website artifact"):
        orchestrator._validate_worker_files(source)


def test_opencode_passes_subscription_identity_to_metered_proxy(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    captured = {}

    class FakeProxyProcess:
        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(orchestrator, "_opencode_binary", lambda: "/usr/bin/opencode")
    monkeypatch.setattr(
        orchestrator, "_start_compat_proxy",
        lambda **kwargs: (captured.update(proxy_kwargs=kwargs) or FakeProxyProcess(), 8765),
    )

    def fake_process(command, **kwargs):
        captured.update(command=command, kwargs=kwargs)
        (source / "index.html").write_text("<main>metered</main>")
        return subprocess.CompletedProcess(command, 0, stdout="{}", stderr="")

    monkeypatch.setattr(orchestrator, "_run_cancellable_process", fake_process)
    result = orchestrator.run_opencode(
        tmp_path, "create a website", subscription_subject_id="account-17",
        subscription_session_id="website:project-17:generation-3",
        runner=orchestrator.subprocess.run,
    )

    assert result["files"]["index.html"] == "<main>metered</main>"
    assert captured["proxy_kwargs"] == {
        "subscription_subject_id": "account-17",
        "session_id": "website:project-17:generation-3",
    }
    assert "OPENAI_API_KEY" not in captured["kwargs"]["env"]
