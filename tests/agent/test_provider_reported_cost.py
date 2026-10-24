from decimal import Decimal
from types import SimpleNamespace

from agent.usage_pricing import estimate_usage_cost, normalize_usage


def test_explicit_usd_cost_from_provider_is_actual():
    usage = SimpleNamespace(prompt_tokens=120, completion_tokens=45, cost_usd="0.012345")
    canonical = normalize_usage(usage, provider="openai", api_mode="chat_completions")

    result = estimate_usage_cost("gpt-4.1", canonical, provider="openai")

    assert result.status == "actual"
    assert result.source == "provider_cost_api"
    assert result.amount_usd == Decimal("0.012345")


def test_openrouter_cost_field_is_treated_as_actual_usd():
    usage = SimpleNamespace(prompt_tokens=120, completion_tokens=45, cost="0.0042")
    canonical = normalize_usage(usage, provider="openrouter", api_mode="chat_completions")

    result = estimate_usage_cost("openai/gpt-4.1", canonical, provider="openrouter")

    assert result.status == "actual"
    assert result.amount_usd == Decimal("0.0042")


def test_ambiguous_cost_field_is_not_used_for_other_providers():
    usage = SimpleNamespace(prompt_tokens=120, completion_tokens=45, cost="0.0042")
    canonical = normalize_usage(usage, provider="openai", api_mode="chat_completions")

    result = estimate_usage_cost("gpt-4.1", canonical, provider="openai")

    assert result.status == "estimated"
    assert result.amount_usd is not None
    assert result.amount_usd != Decimal("0.0042")
