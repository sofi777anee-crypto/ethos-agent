import importlib


def _load_proxy(monkeypatch):
    monkeypatch.setenv("OPENCODE_UPSTREAM_BASE_URL", "https://api.example.test/v1")
    monkeypatch.setenv("OPENCODE_UPSTREAM_API_KEY", "test-secret")
    module = importlib.import_module("ethos_cli.web_routers.opencode_compat_proxy")
    monkeypatch.setattr(module, "UPSTREAM", "https://api.example.test/v1")
    monkeypatch.setattr(module, "API_KEY", "test-secret")
    return module


def test_proxy_checks_current_website_entitlement_and_reserves_cost(tmp_path, monkeypatch):
    from ethos_cli.subscription_store import set_plan
    proxy = _load_proxy(monkeypatch)
    subject = "website-meter-user"
    home = tmp_path / "subscription-home"
    set_plan(home, subject, "standard")
    monkeypatch.setattr(proxy, "SUBJECT_ID", subject)
    monkeypatch.setattr(proxy, "SUBSCRIPTION_HOME", str(home))
    monkeypatch.setattr(proxy, "SESSION_ID", "website:project-1")
    monkeypatch.setattr(proxy, "METER_PROVIDER", "openai-api")

    captured = {}

    def reserve(agent, prompt_tokens):
        captured.update(agent=agent, prompt_tokens=prompt_tokens)
        agent._ethos_credit_reservation_id = "test-reservation"
        agent._ethos_credit_reservation_micros = 1000
        return None

    monkeypatch.setattr("agent.subscription_meter.reserve_before_model_call", reserve)
    agent, error, status = proxy._prepare_meter_agent({
        "model": "gpt-4.1",
        "max_completion_tokens": 1500,
        "messages": [{"role": "user", "content": "Build a site"}],
    })

    assert error is None
    assert status is None
    assert agent._credential_source == "platform"
    assert agent._ethos_subscription_subject_id == subject
    assert captured["prompt_tokens"] > 0
    assert agent.max_tokens == 1500

    settled = {}
    monkeypatch.setattr(
        "agent.subscription_meter.record_response_cost",
        lambda meter_agent, response, **kwargs: settled.update(
            agent=meter_agent, response=response, kwargs=kwargs) or True,
    )
    assert proxy._settle_meter_response(agent, {"usage": {"prompt_tokens": 10, "completion_tokens": 5}})
    assert settled["agent"] is agent
    assert settled["response"]["usage"]["completion_tokens"] == 5
    assert settled["kwargs"]["turn_id"] == "website:project-1"


def test_proxy_rejects_website_generation_after_entitlement_is_removed(tmp_path, monkeypatch):
    from ethos_cli.subscription_store import set_plan
    proxy = _load_proxy(monkeypatch)
    subject = "website-revoked-user"
    home = tmp_path / "subscription-home"
    set_plan(home, subject, "free")
    monkeypatch.setattr(proxy, "SUBJECT_ID", subject)
    monkeypatch.setattr(proxy, "SUBSCRIPTION_HOME", str(home))
    monkeypatch.setattr(
        "agent.subscription_meter.reserve_before_model_call",
        lambda *_args: (_ for _ in ()).throw(AssertionError("must not reserve")),
    )

    agent, error, status = proxy._prepare_meter_agent({
        "model": "gpt-4.1", "messages": [{"role": "user", "content": "Build a site"}],
    })

    assert agent is None
    assert status == 403
    assert "website_creation" in error
