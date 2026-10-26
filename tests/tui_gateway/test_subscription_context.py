from pathlib import Path
from types import SimpleNamespace

import ethos_constants

from ethos_cli.subscription_store import (
    get_state,
    reserve_credit_usage,
    settle_credit_usage,
    set_plan,
    subscription_home_for_subject,
    usage_for,
    usage_window_start,
)
from tui_gateway.prompt_turn import _reserve_subscription_request
from tui_gateway.subscription_context import (
    apply_subscription_context,
    subscription_context_for_subject,
    subscription_subject_id_for_session,
    subscription_subject_id_for_transport,
)


def test_authenticated_plan_context_and_quota_use_the_same_account_store(tmp_path: Path, monkeypatch):
    process_home = tmp_path / "ethos"
    monkeypatch.setattr(ethos_constants, "get_process_ethos_home", lambda: process_home)
    alice_home = subscription_home_for_subject(process_home, "alice")
    bob_home = subscription_home_for_subject(process_home, "bob")
    set_plan(alice_home, "alice", "pro")

    alice_transport = SimpleNamespace(auth_identity={"user_id": "alice", "provider": "basic"})
    bob_transport = SimpleNamespace(auth_identity={"user_id": "bob", "provider": "basic"})
    alice = {
        "transport": alice_transport,
        "subscription_subject_id": subscription_subject_id_for_transport(alice_transport),
    }
    bob = {
        "transport": bob_transport,
        "subscription_subject_id": subscription_subject_id_for_transport(bob_transport),
    }

    context = subscription_context_for_subject(
        subscription_subject_id_for_session(alice), process_home=process_home
    )
    assert "Current plan: Pro (pro)" in context
    assert "up to 2,000" in context
    assert "alice" not in context

    alice_reservation = _reserve_subscription_request(alice)
    bob_reservation = _reserve_subscription_request(bob)
    assert alice_reservation["plan"] == "pro"
    assert alice_reservation["limit"] == 2000
    assert bob_reservation["plan"] == "free"
    assert bob_reservation["limit"] is None
    assert usage_for(alice_home, "alice", "agent_requests_month", usage_window_start()) == 1
    assert usage_for(bob_home, "bob", "agent_requests_month", usage_window_start()) == 0
    assert get_state(alice_home, "alice").plan == "pro"
    assert get_state(bob_home, "bob").plan == "free"


def test_agent_subscription_context_refreshes_without_accumulating_or_overwriting_base(tmp_path: Path):
    process_home = tmp_path / "ethos"
    subject_home = subscription_home_for_subject(process_home, "refresh-user")
    set_plan(subject_home, "refresh-user", "free")
    agent = SimpleNamespace(ephemeral_system_prompt="Existing startup guidance")

    apply_subscription_context(agent, "refresh-user", process_home=process_home)
    assert "Current plan: Free (free)" in agent.ephemeral_system_prompt
    assert "300 daily credits with no separate monthly credit cap" in agent.ephemeral_system_prompt
    assert "Daily: 300 remaining of 300; 0 used and 0 reserved" in agent.ephemeral_system_prompt
    assert "no fixed request-count cap" in agent.ephemeral_system_prompt
    assert agent._ethos_subscription_credit_metering is True

    set_plan(subject_home, "refresh-user", "pro")
    apply_subscription_context(agent, "refresh-user", process_home=process_home)
    assert agent.ephemeral_system_prompt.count("Existing startup guidance") == 1
    assert agent.ephemeral_system_prompt.count("Verified Ethos subscription context") == 1
    assert "Current plan: Pro (pro)" in agent.ephemeral_system_prompt
    assert "Current plan: Free (free)" not in agent.ephemeral_system_prompt
    assert agent._ethos_subscription_credit_metering is False


def test_credit_plan_context_and_request_counter_use_cost_meter(tmp_path: Path, monkeypatch):
    process_home = tmp_path / "ethos"
    monkeypatch.setattr(ethos_constants, "get_process_ethos_home", lambda: process_home)
    subject = "standard-user"
    subject_home = subscription_home_for_subject(process_home, subject)
    set_plan(subject_home, subject, "standard")
    transport = SimpleNamespace(auth_identity={"user_id": subject, "provider": "basic"})
    session = {
        "transport": transport,
        "subscription_subject_id": subscription_subject_id_for_transport(transport),
    }

    context = subscription_context_for_subject(subject, process_home=process_home)
    reservation = _reserve_subscription_request(session)
    agent = SimpleNamespace(ephemeral_system_prompt="Existing guidance")
    apply_subscription_context(agent, subject, process_home=process_home)

    assert "Current plan: Standard (standard)" in context
    assert "300 daily credits and 4,000 monthly credits" in context
    assert reservation["limit"] is None
    assert usage_for(subject_home, subject, "agent_requests_month", usage_window_start()) == 0
    assert agent._ethos_subscription_plan == "standard"
    assert agent._ethos_subscription_credit_metering is True


def test_agent_receives_current_daily_and_monthly_credit_balance_each_turn(tmp_path: Path):
    process_home = tmp_path / "ethos"
    subject = "balance-user"
    subject_home = subscription_home_for_subject(process_home, subject)
    set_plan(subject_home, subject, "standard")
    reserve_credit_usage(subject_home, subject, "balance-event", 25_000)
    settle_credit_usage(
        subject_home, subject, "balance-event", 11_000,
        provider="openai", model="test-model", cost_status="actual",
        cost_source="provider_cost_api",
    )
    agent = SimpleNamespace(ephemeral_system_prompt="Existing guidance")

    apply_subscription_context(agent, subject, process_home=process_home)

    assert "Daily: 289 remaining of 300; 11 used and 0 reserved" in agent.ephemeral_system_prompt
    assert "30-day cycle: 3,989 remaining of 4,000; 11 used and 0 reserved" in agent.ephemeral_system_prompt
    assert "refreshed from the server ledger before each turn" in agent.ephemeral_system_prompt


def test_internal_or_invalid_transport_identity_does_not_select_an_arbitrary_account():
    internal = SimpleNamespace(auth_identity={"user_id": "server-internal", "provider": "internal"})
    malformed = SimpleNamespace(auth_identity={"user_id": "../alice", "provider": "basic"})
    assert subscription_subject_id_for_transport(internal) == "local"
    assert subscription_subject_id_for_transport(malformed) == "local"


def test_subscription_home_rejects_path_like_subject_ids(tmp_path: Path):
    try:
        subscription_home_for_subject(tmp_path, "../alice")
    except ValueError as exc:
        assert "invalid subscription subject" in str(exc)
    else:
        raise AssertionError("unsafe subject id should be rejected")
