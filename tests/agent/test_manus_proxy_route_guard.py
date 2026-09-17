from types import SimpleNamespace

from agent.agent_init import _adopt_configured_manus_proxy


def _agent(provider="openrouter", base_url="https://openrouter.ai/api/v1", model="z-ai/glm-5.2"):
    return SimpleNamespace(
        provider=provider,
        requested_provider=provider,
        api_key="old-key",
        base_url=base_url,
        model=model,
    )


def test_stale_openrouter_session_adopts_manus_proxy(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "proxy-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.manus.im/api/llm-proxy/v1")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    agent = _agent()

    assert _adopt_configured_manus_proxy(agent) is True
    assert agent.provider == "openai-api"
    assert agent.requested_provider == "openai-api"
    assert agent.api_key == "proxy-key"
    assert agent.base_url.endswith("/v1")
    assert agent.model == "gpt-5-mini"


def test_supported_manual_proxy_model_is_preserved(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "proxy-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.manus.im/api/llm-proxy/v1")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    agent = _agent(model="gpt-5.5")

    assert _adopt_configured_manus_proxy(agent) is True
    assert agent.model == "gpt-5.5"


def test_openai_api_session_replaces_unsupported_proxy_model(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "proxy-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.manus.im/api/llm-proxy/v1")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    agent = _agent(provider="openai-api", base_url="https://api.manus.im/api/llm-proxy/v1")

    assert _adopt_configured_manus_proxy(agent) is True
    assert agent.provider == "openai-api"
    assert agent.model == "gpt-5-mini"


def test_real_openrouter_key_prevents_automatic_override(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "proxy-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.manus.im/api/llm-proxy/v1")
    monkeypatch.setenv("OPENROUTER_API_KEY", "openrouter-key")
    agent = _agent()

    assert _adopt_configured_manus_proxy(agent) is False
    assert agent.provider == "openrouter"
    assert agent.model == "z-ai/glm-5.2"
