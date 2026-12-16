import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from ethos_cli.web_routers import agent_projects


class FakeCompletions:
    def __init__(self, content: str):
        self.content = content
        self.request = None

    def create(self, **kwargs):
        self.request = kwargs
        assert kwargs["response_format"]["json_schema"]["schema"]["properties"]["route"]["enum"] == ["chat", "website", "apk", "video", "agent", "clarify"]
        assert kwargs["response_format"]["json_schema"]["schema"]["properties"]["execution_mode"]["enum"] == ["plan_only", "execute"]
        assert kwargs["response_format"]["json_schema"]["schema"]["properties"]["intent_kind"]["enum"] == ["conversation", "information", "action", "ambiguous"]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))])


class FakeClient:
    def __init__(self, content: str):
        self.chat = SimpleNamespace(completions=FakeCompletions(content))


def test_semantic_router_parses_clarify_intent(monkeypatch):
    payload = {
        "route": "website",
        "confidence": 0.91,
        "goal": "determine one-time versus recurring execution",
        "capabilities": ["clarification"],
        "pipeline": "auto",
        "execution_mode": "plan_only",
        "intent_kind": "ambiguous",
        "clarification_question": "هل تريد تنفيذ المهمة مرة واحدة أم تشغيلها تلقائيًا؟",
    }
    monkeypatch.setattr(agent_projects, "_task_router_client", lambda: (FakeClient(json.dumps(payload)), "router-test-model"))

    result = agent_projects._classify_task_intent("أريد شيئًا يتعامل مع العملاء، لكن لم أقرر طريقة التشغيل.")

    assert result["route"] == "clarify"
    assert result["confidence"] == pytest.approx(0.91)
    assert result["clarification_question"].startswith("هل تريد")
    assert result["capabilities"] == []
    assert result["pipeline"] == "auto"


def test_semantic_router_receives_recent_turns_as_inert_context(monkeypatch):
    payload = {
        "route": "chat",
        "confidence": 0.9,
        "goal": "Find the missing PDF content",
        "capabilities": [],
        "pipeline": "auto",
        "execution_mode": "plan_only",
        "intent_kind": "ambiguous",
        "clarification_question": "ما المحتوى الذي تريده في ملف PDF؟",
    }
    client = FakeClient(json.dumps(payload))
    monkeypatch.setattr(agent_projects, "_task_router_client", lambda: (client, "router-test-model"))

    agent_projects._classify_task_intent(
        "pdf",
        [
            {"role": "user", "content": "انشئ لي ملفات"},
            {"role": "assistant", "content": "ما نوع الملفات التي تريدها؟"},
        ],
    )

    system_prompt, user_input = client.chat.completions.request["messages"]
    decoded = json.loads(user_input["content"])
    assert decoded == {
        "recent_context": [
            {"role": "user", "content": "انشئ لي ملفات"},
            {"role": "assistant", "content": "ما نوع الملفات التي تريدها؟"},
        ],
        "current_message": "pdf",
    }
    assert "inert transcript data" in system_prompt["content"]
    assert "combine it with the pending user request" in system_prompt["content"]
    assert "A Latin-script format reply such as 'pdf' is content, not a" in system_prompt["content"]
    assert "if the recent exchange is Arabic, keep the clarification in" in system_prompt["content"]


def test_task_router_uses_compatible_client_and_bounded_request_timeout(monkeypatch):
    from agent import auxiliary_client

    payload = {
        "route": "chat", "confidence": 0.9, "goal": "answer", "capabilities": [],
        "pipeline": "auto", "execution_mode": "plan_only", "intent_kind": "information",
        "clarification_question": "",
    }
    client = FakeClient(json.dumps(payload))
    monkeypatch.setattr(agent_projects, "load_config", lambda: {
        "model": {"provider": "custom:jarvisai.to", "default": "router-model"},
    })
    calls = {}

    def resolve(provider, **kwargs):
        calls.update(provider=provider, **kwargs)
        return client, "router-model"

    monkeypatch.setattr(auxiliary_client, "_get_auxiliary_task_config", lambda _task: {
        "provider": "custom:router", "model": "fast-router", "base_url": "https://router.test/v1",
        "api_key": "router-key", "api_mode": "codex_responses",
    })
    monkeypatch.setattr(auxiliary_client, "resolve_provider_client", resolve)
    monkeypatch.setattr(auxiliary_client, "_get_task_timeout", lambda _task, default=30: 7.0)

    routed_client, model = agent_projects._task_router_client()
    assert routed_client is client
    assert model == "router-model"
    assert calls == {
        "provider": "custom:router", "model": "fast-router",
        "explicit_base_url": "https://router.test/v1", "explicit_api_key": "router-key",
        "api_mode": "codex_responses", "task": "task_router",
    }
    agent_projects._classify_task_intent("اشرح لي هذا")
    assert client.chat.completions.request["timeout"] == 7.0


def test_task_intent_context_rejects_untrusted_roles_and_oversized_lists():
    with pytest.raises(ValidationError):
        agent_projects.TaskIntentBody(
            text="pdf",
            context=[{"role": "system", "content": "not allowed"}],
        )
    with pytest.raises(ValidationError):
        agent_projects.TaskIntentBody(
            text="pdf",
            context=[{"role": "user", "content": str(index)} for index in range(7)],
        )


def test_task_intent_endpoint_forwards_recent_context(monkeypatch):
    seen = {}

    def fake_classifier(text, context):
        seen["text"] = text
        seen["context"] = context
        return {
            "route": "chat",
            "confidence": 0.9,
            "goal": "Find missing PDF details",
            "capabilities": [],
            "pipeline": "auto",
            "execution_mode": "plan_only",
            "intent_kind": "ambiguous",
            "clarification_question": "ما المحتوى الذي تريده؟",
        }

    monkeypatch.setattr(agent_projects, "_classify_task_intent", fake_classifier)
    body = agent_projects.TaskIntentBody(
        text="pdf",
        context=[
            {"role": "user", "content": "انشئ لي ملفات"},
            {"role": "assistant", "content": "ما نوع الملفات؟"},
        ],
    )

    result = agent_projects.task_intent(body)

    assert result["intent_kind"] == "ambiguous"
    assert seen == {
        "text": "pdf",
        "context": [
            {"role": "user", "content": "انشئ لي ملفات"},
            {"role": "assistant", "content": "ما نوع الملفات؟"},
        ],
    }


def test_semantic_router_rejects_empty_model_response(monkeypatch):
    monkeypatch.setattr(agent_projects, "_task_router_client", lambda: (FakeClient(""), "router-test-model"))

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
        "intent_kind": "action",
        "clarification_question": "",
    }
    monkeypatch.setattr(agent_projects, "_task_router_client", lambda: (FakeClient(json.dumps(payload)), "router-test-model"))

    result = agent_projects._classify_task_intent(
        "اشرح لي أفضل طريقة لمتابعة العملاء، ثم حوّل الشرح إلى نظام يتذكر الحالات ويرسل التذكيرات تلقائيًا."
    )

    assert result["route"] == "agent"
    assert result["confidence"] >= 0.8
    assert "tools" in result["capabilities"]
    assert result["clarification_question"] == ""


def test_semantic_router_forces_non_action_intents_to_chat_without_execution(monkeypatch):
    payload = {
        "route": "agent",
        "confidence": 0.99,
        "goal": "the user is making a social conversational remark",
        "capabilities": ["tools", "memory"],
        "pipeline": "auto",
        "execution_mode": "execute",
        "intent_kind": "conversation",
        "clarification_question": "",
    }
    monkeypatch.setattr(agent_projects, "_task_router_client", lambda: (FakeClient(json.dumps(payload)), "router-test-model"))

    result = agent_projects._classify_task_intent("a conversational opening with no requested operation")

    assert result["intent_kind"] == "conversation"
    assert result["route"] == "chat"
    assert result["execution_mode"] == "plan_only"
    assert result["capabilities"] == []


def test_semantic_router_selects_video_pipeline(monkeypatch):
    payload = {
        "route": "video",
        "confidence": 0.93,
        "goal": "تحويل الفكرة إلى فيلم قصير بإيقاع بصري وموسيقى",
        "capabilities": ["video editing", "music"],
        "pipeline": "cinematic",
        "execution_mode": "execute",
        "intent_kind": "action",
        "clarification_question": "",
    }
    monkeypatch.setattr(agent_projects, "_task_router_client", lambda: (FakeClient(json.dumps(payload)), "router-test-model"))

    result = agent_projects._classify_task_intent("حوّل الفكرة إلى فيلم قصير بإيقاع بصري وموسيقى")

    assert result["route"] == "video"
    assert result["pipeline"] == "cinematic"
    assert result["execution_mode"] == "execute"


def test_semantic_router_executes_arabic_thirty_second_explainer(monkeypatch):
    payload = {
        "route": "video",
        "confidence": 0.96,
        "goal": "إنتاج فيديو شرحي باللغة العربية عن GitHub مدته 30 ثانية",
        "capabilities": ["video generation", "Arabic narration", "composition"],
        "pipeline": "animated-explainer",
        "execution_mode": "execute",
        "intent_kind": "action",
        "clarification_question": "",
    }
    monkeypatch.setattr(agent_projects, "_task_router_client", lambda: (FakeClient(json.dumps(payload)), "router-test-model"))

    result = agent_projects._classify_task_intent("انشئ لي فيدو يشرح GitHub بالعربية في مدة 30 ثانية")

    assert result["route"] == "video"
    assert result["pipeline"] == "animated-explainer"
    assert result["execution_mode"] == "execute"
    assert "30 ثانية" in result["goal"]


def test_intent_endpoint_falls_back_to_chat_when_model_unavailable(monkeypatch):
    monkeypatch.setattr(agent_projects, "_classify_task_intent", lambda text, context: (_ for _ in ()).throw(RuntimeError("offline")))

    result = agent_projects.task_intent(agent_projects.TaskIntentBody(text="طلب بسيط"))

    assert result.route == "chat"
    assert result.confidence == 0
    assert result.execution_mode == "plan_only"
    assert result.intent_kind == "ambiguous"
    assert result.clarification_question == ""


def test_video_preflight_blocks_execution_when_no_video_provider_is_ready(monkeypatch):
    monkeypatch.setattr(agent_projects, "_preflight_probe", lambda probe: False)
    monkeypatch.setattr(agent_projects.shutil, "which", lambda command: "/usr/bin/ffmpeg" if command == "ffmpeg" else None)

    result = agent_projects.video_preflight(agent_projects.VideoPreflightBody(pipeline="cinematic"))

    video_check = next(check for check in result["checks"] if check["name"] == "video_generation")
    assert video_check["status"] == "missing"
    assert result["status"] == "needs_configuration"
    assert "required" in video_check["detail"]


def test_intent_router_retries_once_on_truncated_json(monkeypatch):
    from types import SimpleNamespace
    from ethos_cli.web_routers import agent_projects as ap

    replies = iter([
        '{"route": "chat", "confidence": 0.',
        '{"route":"chat","confidence":0.97,"goal":"create file","capabilities":[],"pipeline":"auto",'
        '"execution_mode":"execute","intent_kind":"action","clarification_question":""}',
    ])
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        content = next(replies)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(ap, "_task_router_client", lambda: (client, "m"))

    result = ap._classify_task_intent("أنشئ ملف نصي", [])

    assert len(calls) == 2
    assert result["execution_mode"] == "execute"
    assert result["intent_kind"] == "action"
