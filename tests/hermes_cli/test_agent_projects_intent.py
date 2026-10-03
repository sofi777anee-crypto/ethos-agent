import json
from types import SimpleNamespace

import pytest

from hermes_cli.web_routers import agent_projects


class FakeCompletions:
    def __init__(self, content: str):
        self.content = content

    def create(self, **kwargs):
        assert kwargs["response_format"]["json_schema"]["schema"]["properties"]["route"]["enum"] == ["chat", "website", "video", "agent", "clarify"]
        assert kwargs["response_format"]["json_schema"]["schema"]["properties"]["execution_mode"]["enum"] == ["plan_only", "execute"]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))])


class FakeClient:
    def __init__(self, content: str):
        self.chat = SimpleNamespace(completions=FakeCompletions(content))


def test_semantic_router_parses_clarify_intent(monkeypatch):
    payload = {
        "route": "clarify",
        "confidence": 0.91,
        "goal": "determine one-time versus recurring execution",
        "capabilities": ["clarification"],
        "pipeline": "auto",
        "execution_mode": "plan_only",
        "clarification_question": "هل تريد تنفيذ المهمة مرة واحدة أم تشغيلها تلقائيًا؟",
    }
    monkeypatch.setattr("openai.OpenAI", lambda **kwargs: FakeClient(json.dumps(payload)))

    result = agent_projects._classify_task_intent("أريد شيئًا يتعامل مع العملاء، لكن لم أقرر طريقة التشغيل.")

    assert result["route"] == "clarify"
    assert result["confidence"] == pytest.approx(0.91)
    assert result["clarification_question"].startswith("هل تريد")


def test_semantic_router_rejects_empty_model_response(monkeypatch):
    monkeypatch.setattr("openai.OpenAI", lambda **kwargs: FakeClient(""))

    with pytest.raises(RuntimeError, match="empty response"):
        agent_projects._classify_task_intent("ساعدني في ترتيب هذه المهمة")


def test_semantic_router_prioritizes_agent_for_mixed_conversation_and_build_request(monkeypatch):
    payload = {
        "route": "agent",
        "confidence": 0.88,
        "goal": "اشرح الخيارات ثم ابنِ نظامًا قابلًا لإعادة الاستخدام",
        "capabilities": ["conversation", "tools", "memory"],
        "pipeline": "auto",
        "execution_mode": "execute",
        "clarification_question": "",
    }
    monkeypatch.setattr("openai.OpenAI", lambda **kwargs: FakeClient(json.dumps(payload)))

    result = agent_projects._classify_task_intent(
        "اشرح لي أفضل طريقة لمتابعة العملاء، ثم حوّل الشرح إلى نظام يتذكر الحالات ويرسل التذكيرات تلقائيًا."
    )

    assert result["route"] == "agent"
    assert result["confidence"] >= 0.8
    assert "tools" in result["capabilities"]
    assert result["clarification_question"] == ""


def test_semantic_router_selects_video_pipeline(monkeypatch):
    payload = {
        "route": "video",
        "confidence": 0.93,
        "goal": "تحويل الفكرة إلى فيلم قصير بإيقاع بصري وموسيقى",
        "capabilities": ["video editing", "music"],
        "pipeline": "cinematic",
        "execution_mode": "execute",
        "clarification_question": "",
    }
    monkeypatch.setattr("openai.OpenAI", lambda **kwargs: FakeClient(json.dumps(payload)))

    result = agent_projects._classify_task_intent("حوّل الفكرة إلى فيلم قصير بإيقاع بصري وموسيقى")

    assert result["route"] == "video"
    assert result["pipeline"] == "cinematic"
    assert result["execution_mode"] == "execute"


def test_intent_endpoint_falls_back_to_chat_when_model_unavailable(monkeypatch):
    monkeypatch.setattr(agent_projects, "_classify_task_intent", lambda text: (_ for _ in ()).throw(RuntimeError("offline")))

    result = agent_projects.task_intent(agent_projects.TaskIntentBody(text="طلب بسيط"))

    assert result.route == "chat"
    assert result.confidence == 0
    assert result.execution_mode == "plan_only"
    assert result.clarification_question == ""
