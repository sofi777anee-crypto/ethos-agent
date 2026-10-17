import json
import sys
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ethos_cli.web_routers import ethos_code_runtime


@pytest.fixture()
def runtime_client(monkeypatch):
    monkeypatch.setattr(ethos_code_runtime, "resolve_binary", lambda: None)
    monkeypatch.setattr(ethos_code_runtime, "_npm_binary", lambda: "npm")
    app = FastAPI()
    app.include_router(ethos_code_runtime.router)
    return TestClient(app)


def _install_fake_model(monkeypatch, content: dict[str, object], capture: dict[str, object] | None = None):
    class Completions:
        def create(self, **kwargs):
            if capture is not None:
                capture.update(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(content, ensure_ascii=False)))])

    class Client:
        def __init__(self, **_kwargs):
            self.chat = SimpleNamespace(completions=Completions())

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=Client))


def test_runtime_question_is_generated_for_the_actual_android_task(runtime_client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "configured")
    request_capture: dict[str, object] = {}
    _install_fake_model(monkeypatch, {
        "title": "سؤال خاص بطلبك",
        "question": "هل تسمح بتثبيت بيئة Ethos Code اللازمة لإنشاء تطبيق Android الذي وصفته؟",
        "decline_reply": "لن أثبت البيئة، لذلك لن أبدأ إنشاء التطبيق.",
        "choices": [
            {"value": "approve", "label": "نعم، اسمح بالتثبيت"},
            {"value": "decline", "label": "لا، لا تثبتها"},
        ],
    }, request_capture)

    response = runtime_client.post("/api/ethos-code/runtime/question", json={
        "goal": "أنشئ تطبيقًا لإدارة المصاريف",
        "action": "android_app",
        "language": "en",
    })

    assert response.status_code == 200
    assert response.json()["question"] == "هل تسمح بتثبيت بيئة Ethos Code اللازمة لإنشاء تطبيق Android الذي وصفته؟"
    prompt = request_capture["messages"]
    assert "أنشئ تطبيقًا لإدارة المصاريف" in prompt[1]["content"]
    assert "create an Android app" in prompt[1]["content"]
    assert "same language the user used" in prompt[0]["content"]
    assert "not the browser, dashboard, or application interface locale" in prompt[0]["content"]
    assert "Language/locale: en" not in prompt[1]["content"]
    assert request_capture["max_completion_tokens"] == 1500
    assert response.json()["choices"][0]["value"] == "approve"


def test_runtime_question_does_not_use_a_static_fallback_when_model_is_unavailable(runtime_client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    response = runtime_client.post("/api/ethos-code/runtime/question", json={
        "goal": "Create a portfolio website",
        "action": "create",
        "language": "en",
    })

    assert response.status_code == 503
    assert "confirmation_message" not in response.json().get("detail", "")


def test_install_response_clears_installing_after_success(runtime_client, monkeypatch):
    class FakeLock:
        held = False

        def acquire(self, blocking=False):
            self.held = True
            return True

        def release(self):
            self.held = False

        def locked(self):
            return self.held

    lock = FakeLock()
    monkeypatch.setattr(ethos_code_runtime, "_INSTALL_LOCK", lock)
    monkeypatch.setattr(ethos_code_runtime, "_install", lambda: {"ready": True, "installable": True, "installing": True})

    response = runtime_client.post("/api/ethos-code/runtime/install", json={"approved": True})

    assert response.status_code == 200
    assert response.json()["ready"] is True
    assert response.json()["installing"] is False
    assert lock.held is False


def test_install_returns_installing_when_another_request_owns_the_lock(runtime_client, monkeypatch):
    class BusyLock:
        def acquire(self, blocking=False):
            return False

        def locked(self):
            return True

    monkeypatch.setattr(ethos_code_runtime, "_INSTALL_LOCK", BusyLock())

    response = runtime_client.post("/api/ethos-code/runtime/install", json={"approved": True})

    assert response.status_code == 200
    assert response.json()["ready"] is False
    assert response.json()["installing"] is True
