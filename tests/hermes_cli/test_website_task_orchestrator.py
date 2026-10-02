from pathlib import Path
import json
import subprocess

import pytest

from hermes_cli.web_routers import website_task_orchestrator as orchestrator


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
    assert captured["kwargs"]["encoding"] == "utf-8"
    assert captured["kwargs"]["errors"] == "replace"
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

    monkeypatch.setenv("HERMES_OPENCODE_MODEL", "openai/gpt-5.4-pro")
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
    with pytest.raises(RuntimeError, match="not available"):
        orchestrator.run_opencode(tmp_path, "create a Vue app")


def test_opencode_discovers_nvm_install_when_path_is_minimal(tmp_path, monkeypatch):
    nvm_binary = tmp_path / ".nvm" / "versions" / "node" / "v22.22.0" / "bin" / "opencode"
    nvm_binary.parent.mkdir(parents=True)
    nvm_binary.write_text("#!/bin/sh\n")
    monkeypatch.setattr(orchestrator.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: None)
    monkeypatch.delenv("OPENCODE_BIN", raising=False)
    assert orchestrator._opencode_binary() == str(nvm_binary)


def test_any_task_fails_explicitly_when_opencode_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: None)
    monkeypatch.setenv("OPENCODE_BIN", "/definitely/missing/opencode")
    with pytest.raises(RuntimeError, match="OpenCode is required"):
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


def test_cancellable_process_uses_explicit_utf8_output_decoding(tmp_path, monkeypatch):
    captured = {}

    class FakeProcess:
        pid = 123
        returncode = 0

        def poll(self):
            return 0

        def communicate(self):
            return "ok", ""

    def fake_popen(command, **kwargs):
        captured.update(command=command, kwargs=kwargs)
        return FakeProcess()

    monkeypatch.setattr(orchestrator.subprocess, "Popen", fake_popen)
    result = orchestrator._run_cancellable_process(
        ["worker"], cwd=tmp_path, env={}, timeout=1, cancel_event=None
    )

    assert result.stdout == "ok"
    assert captured["kwargs"]["encoding"] == "utf-8"
    assert captured["kwargs"]["errors"] == "replace"


def test_windows_worker_cancellation_terminates_the_process_tree(monkeypatch):
    calls = []

    class FakeProcess:
        pid = 4321

        def wait(self, timeout):
            self.wait_timeout = timeout

        def poll(self):
            return 0

    process = FakeProcess()
    monkeypatch.setattr(
        "agent.deadline.kill_process_tree",
        lambda pid: calls.append(pid) or True,
    )

    orchestrator._terminate_process(process, os_name="nt")

    assert calls == [process.pid]
    assert process.wait_timeout == 5



def test_posix_worker_cancellation_kills_group_after_leader_exits(monkeypatch):
    calls = []

    class FakeProcess:
        pid = 5678

        def wait(self, timeout):
            self.wait_timeout = timeout

        def poll(self):
            return 0  # The leader exited; a SIGTERM-resistant child may remain.

    process = FakeProcess()
    monkeypatch.setattr(
        orchestrator.os,
        "killpg",
        lambda pgid, sig: calls.append((pgid, sig)),
        raising=False,
    )
    monkeypatch.setattr(orchestrator.signal, "SIGTERM", 15, raising=False)
    monkeypatch.setattr(orchestrator.signal, "SIGKILL", 9, raising=False)

    orchestrator._terminate_process(process, os_name="posix")

    assert calls == [(process.pid, 15), (process.pid, 9)]
    assert process.wait_timeout == 5
