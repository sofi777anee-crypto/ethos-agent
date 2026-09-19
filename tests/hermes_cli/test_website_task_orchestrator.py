from pathlib import Path
import subprocess

import pytest

from hermes_cli.web_routers import website_task_orchestrator as orchestrator


def test_simple_task_routes_to_hermes_without_exposing_engine():
    assert orchestrator.choose_engine("change the title text") == "hermes"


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
    assert captured["command"][1:4] == ["run", "--standalone", "--model"]
    assert env["OPENCODE_CONFIG_CONTENT"]


def test_missing_opencode_is_generic_and_does_not_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: None)
    monkeypatch.setenv("OPENCODE_BIN", "/definitely/missing/opencode")
    with pytest.raises(RuntimeError, match="not available"):
        orchestrator.run_opencode(tmp_path, "create a Vue app")


def test_complex_task_falls_back_to_hermes_when_opencode_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: None)
    monkeypatch.setenv("OPENCODE_BIN", "/definitely/missing/opencode")
    source = tmp_path / "source"
    source.mkdir()
    seen = {}

    def hermes_generator(instruction, current_source):
        seen.update(instruction=instruction, current_source=current_source)
        return {"name": "Complex site", "files": {"index.html": "<main>fallback</main>"}}

    engine, result = orchestrator.run_task(tmp_path, "create a responsive React site", hermes_generator)

    assert engine == "hermes"
    assert result["files"]["index.html"] == "<main>fallback</main>"
    assert seen["instruction"] == "create a responsive React site"


def test_timeout_is_normalized(tmp_path, monkeypatch):
    def timeout_runner(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("opencode", 1)

    monkeypatch.setattr(orchestrator.shutil, "which", lambda _binary: "/usr/bin/opencode")
    with pytest.raises(RuntimeError, match="timed out"):
        orchestrator.run_opencode(tmp_path, "create an app", runner=timeout_runner)
