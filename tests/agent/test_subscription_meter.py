from decimal import Decimal
from types import SimpleNamespace

from agent.subscription_meter import _credential_billing_class, record_response_cost, reserve_before_model_call
from agent.usage_pricing import estimate_usage_cost, normalize_usage
from ethos_cli.subscription_store import credit_usage_summary, get_state, set_plan


def test_provider_reported_usd_cost_takes_precedence_over_rate_estimate():
    raw_usage = SimpleNamespace(prompt_tokens=100, completion_tokens=50, cost_usd="0.012345")
    canonical = normalize_usage(raw_usage, provider="openai", api_mode="chat_completions")

    result = estimate_usage_cost(
        "gpt-4.1", canonical, provider="openai", base_url="https://api.openai.com/v1"
    )

    assert result.status == "actual"
    assert result.source == "provider_cost_api"
    assert result.amount_usd == Decimal("0.012345")


def test_openrouter_cost_field_is_used_as_actual_usd():
    raw_usage = SimpleNamespace(prompt_tokens=100, completion_tokens=50, cost="0.0042")
    canonical = normalize_usage(raw_usage, provider="openrouter", api_mode="chat_completions")

    result = estimate_usage_cost("openai/gpt-4.1", canonical, provider="openrouter")

    assert result.status == "actual"
    assert result.amount_usd == Decimal("0.0042")


def test_platform_credential_call_reserves_then_settles_provider_usage(tmp_path, monkeypatch):
    monkeypatch.setattr("ethos_cli.config.is_managed", lambda: True)
    monkeypatch.setattr("ethos_cli.config.load_config_readonly", lambda: {})
    home = tmp_path / "user-home"
    subject = "metered-user"
    set_plan(home, subject, "standard")
    agent = SimpleNamespace(
        _ethos_subscription_subject_id=subject,
        _ethos_subscription_home=str(home),
        _ethos_subscription_plan="standard",
        _credential_source="env",
        provider="openai",
        model="gpt-4.1",
        base_url="https://api.openai.com/v1",
        api_key="server-key-not-persisted",
        api_mode="chat_completions",
        max_tokens=4096,
        session_id="session-1",
    )

    assert reserve_before_model_call(agent, 1200) is None
    assert agent._ethos_credit_reservation_id
    assert agent._ethos_credit_reservation_micros > 0

    response = SimpleNamespace(
        usage=SimpleNamespace(prompt_tokens=1200, completion_tokens=250, cost_usd="0.0008")
    )
    assert record_response_cost(agent, response, event_id="request-1", turn_id="turn-1") is True
    assert agent._ethos_credit_reservation_id is None

    summary = credit_usage_summary(home, subject)
    assert summary["daily"]["used_credits"] == 0.8
    assert summary["daily"]["reserved_credits"] == 0
    assert get_state(home, subject).plan == "standard"


def test_free_platform_credential_uses_daily_credit_meter_without_monthly_cap(tmp_path, monkeypatch):
    monkeypatch.setattr("ethos_cli.config.is_managed", lambda: True)
    home = tmp_path / "user-home"
    subject = "free-metered-user"
    set_plan(home, subject, "free")
    agent = SimpleNamespace(
        _ethos_subscription_subject_id=subject,
        _ethos_subscription_home=str(home),
        _ethos_subscription_plan="free",
        _credential_source="platform",
        provider="openai",
        model="gpt-4.1",
        base_url="https://api.openai.com/v1",
        api_key="server-key-not-persisted",
        api_mode="chat_completions",
        max_tokens=4096,
        session_id="free-session-1",
    )

    assert reserve_before_model_call(agent, 1200) is None
    assert agent._ethos_credit_reservation_id
    response = SimpleNamespace(
        usage=SimpleNamespace(prompt_tokens=1200, completion_tokens=250, cost_usd="0.0008")
    )
    assert record_response_cost(agent, response, event_id="free-request-1", turn_id="free-turn-1") is True

    summary = credit_usage_summary(home, subject)
    assert summary["daily"]["used_credits"] == 0.8
    assert summary["daily"]["limit_credits"] == 300
    assert summary["monthly"]["limit_credits"] is None
    assert summary["monthly"]["remaining_credits"] is None


def test_free_user_owned_provider_key_remains_exempt_from_ethos_credits(tmp_path):
    home = tmp_path / "user-home"
    subject = "free-byok-user"
    set_plan(home, subject, "free")
    agent = SimpleNamespace(
        _ethos_subscription_subject_id=subject,
        _ethos_subscription_home=str(home),
        _ethos_subscription_plan="free",
        _credential_source="user-config",
        provider="openai",
        model="gpt-4.1",
        base_url="https://api.openai.com/v1",
        api_key="user-key-not-persisted",
        max_tokens=4096,
        session_id="free-byok-session",
    )

    assert reserve_before_model_call(agent, 1200) is None
    assert getattr(agent, "_ethos_credit_reservation_id", None) is None
    assert credit_usage_summary(home, subject)["daily"]["used_credits"] == 0


def test_user_owned_provider_key_is_exempt_from_ethos_credits(tmp_path):
    home = tmp_path / "user-home"
    subject = "byok-user"
    set_plan(home, subject, "custom")
    agent = SimpleNamespace(
        _ethos_subscription_subject_id=subject,
        _ethos_subscription_home=str(home),
        _ethos_subscription_plan="custom",
        _credential_source="user-config",
        provider="openai",
        model="gpt-4.1",
        base_url="https://api.openai.com/v1",
        api_key="user-key-not-persisted",
        max_tokens=4096,
        session_id="session-2",
    )

    assert reserve_before_model_call(agent, 1200) is None
    assert getattr(agent, "_ethos_credit_reservation_id", None) is None
    assert credit_usage_summary(home, subject)["monthly"]["used_credits"] == 0


def test_environment_credential_is_user_owned_in_self_managed_install(tmp_path, monkeypatch):
    monkeypatch.setattr("ethos_cli.config.is_managed", lambda: False)
    monkeypatch.setattr(
        "ethos_cli.config.load_config_readonly",
        lambda: {"billing": {"platform_credential_sources": []}},
    )
    home = tmp_path / "user-home"
    subject = "local-env-user"
    set_plan(home, subject, "standard")
    agent = SimpleNamespace(
        _ethos_subscription_subject_id=subject,
        _ethos_subscription_home=str(home),
        _ethos_subscription_plan="standard",
        _credential_source="env:OPENAI_API_KEY",
        provider="openai",
        model="gpt-4.1",
        base_url="https://api.openai.com/v1",
        api_key="user-env-key-not-persisted",
        max_tokens=4096,
        session_id="session-env-user",
    )

    assert reserve_before_model_call(agent, 1200) is None
    assert getattr(agent, "_ethos_credit_reservation_id", None) is None
    assert credit_usage_summary(home, subject)["monthly"]["used_credits"] == 0


def test_named_custom_config_source_follows_install_billing_policy(monkeypatch):
    monkeypatch.setattr("ethos_cli.config.load_config_readonly", lambda: {})
    monkeypatch.setattr("ethos_cli.config.is_managed", lambda: False)
    assert _credential_billing_class("config:local") == "user"

    monkeypatch.setattr("ethos_cli.config.is_managed", lambda: True)
    assert _credential_billing_class("config:local") == "platform"


def test_platform_env_override_uses_process_config_during_user_scoped_turn(tmp_path, monkeypatch):
    from ethos_constants import get_ethos_home, reset_ethos_home_override, set_ethos_home_override

    process_home = tmp_path / "process-home"
    user_home = tmp_path / "users" / "scoped-user"
    configs = {
        process_home: {"billing": {"platform_credential_sources": ["env:OPENAI_API_KEY"]}},
        user_home: {"billing": {"platform_credential_sources": []}},
    }
    monkeypatch.setattr("ethos_constants.get_process_ethos_home", lambda: process_home)
    monkeypatch.setattr("ethos_cli.config.is_managed", lambda: False)
    monkeypatch.setattr(
        "ethos_cli.config.load_config_readonly",
        lambda: configs.get(get_ethos_home(), {}),
    )
    home_token = set_ethos_home_override(user_home)
    try:
        assert _credential_billing_class("env:OPENAI_API_KEY") == "platform"
        assert get_ethos_home() == user_home
    finally:
        reset_ethos_home_override(home_token)


def test_explicit_platform_env_pool_source_is_metered_without_agent_source_field(tmp_path, monkeypatch):
    monkeypatch.setattr("ethos_cli.config.is_managed", lambda: False)
    monkeypatch.setattr(
        "ethos_cli.config.load_config_readonly",
        lambda: {"billing": {"platform_credential_sources": ["env:OPENAI_API_KEY"]}},
    )
    home = tmp_path / "user-home"
    subject = "platform-env-pool-user"
    set_plan(home, subject, "standard")
    pool = SimpleNamespace(
        entries=lambda: [SimpleNamespace(id="openai-entry", source="env:OPENAI_API_KEY")],
        entry_id_for_api_key=lambda _key: "openai-entry",
    )
    agent = SimpleNamespace(
        _ethos_subscription_subject_id=subject,
        _ethos_subscription_home=str(home),
        _ethos_subscription_plan="standard",
        _credential_pool=pool,
        _credential_pool_entry_id="openai-entry",
        provider="openai",
        model="gpt-4.1",
        base_url="https://api.openai.com/v1",
        api_key="platform-key-not-persisted",
        max_tokens=4096,
        session_id="platform-env-pool-session",
    )

    assert reserve_before_model_call(agent, 1200) is None
    assert agent._ethos_credit_reservation_id
    assert agent._ethos_credit_reservation_micros > 0


def test_environment_config_credential_is_metered_in_managed_install(tmp_path, monkeypatch):
    monkeypatch.setattr("ethos_cli.config.is_managed", lambda: True)
    monkeypatch.setattr("ethos_cli.config.load_config_readonly", lambda: {})
    home = tmp_path / "user-home"
    subject = "managed-env-user"
    set_plan(home, subject, "standard")
    agent = SimpleNamespace(
        _ethos_subscription_subject_id=subject,
        _ethos_subscription_home=str(home),
        _ethos_subscription_plan="standard",
        _credential_source="env/config",
        provider="openai",
        model="gpt-4.1",
        base_url="https://api.openai.com/v1",
        api_key="platform-key-not-persisted",
        max_tokens=4096,
        session_id="session-managed-env",
    )

    assert reserve_before_model_call(agent, 1200) is None
    assert agent._ethos_credit_reservation_id


def test_unknown_credential_source_is_blocked_on_credit_plan(tmp_path):
    home = tmp_path / "user-home"
    subject = "unknown-source-user"
    set_plan(home, subject, "extended")
    agent = SimpleNamespace(
        _ethos_subscription_subject_id=subject,
        _ethos_subscription_home=str(home),
        _ethos_subscription_plan="extended",
        _credential_source="mystery-source",
        provider="openai",
        model="gpt-4.1",
        base_url="https://api.openai.com/v1",
        api_key="key",
        max_tokens=4096,
        session_id="session-3",
    )

    assert "cannot verify who pays" in reserve_before_model_call(agent, 1200)
