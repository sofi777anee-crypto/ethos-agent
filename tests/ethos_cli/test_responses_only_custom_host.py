"""Responses-only custom hosts must use the same wire for chat and auxiliary tasks."""

import os
from pathlib import Path

import pytest
import yaml


@pytest.mark.parametrize(
    "base_url, configured_mode, expected_mode",
    [
        ("https://jarvisai.to/v1", None, "codex_responses"),
        ("https://JARVISAI.TO:443/v1/", None, "codex_responses"),
        ("https://jarvisai.to.attacker.test/v1", None, "chat_completions"),
        ("https://proxy.test/jarvisai.to/v1", None, "chat_completions"),
        ("https://jarvisai.to/v1", "chat_completions", "chat_completions"),
        ("https://api.openai.com/v1", None, "codex_responses"),
    ],
)
def test_custom_host_routes_main_and_auxiliary_consistently(base_url, configured_mode, expected_mode):
    from agent.auxiliary_client import CodexAuxiliaryClient, resolve_provider_client
    from ethos_cli.providers import host_mandated_api_mode
    from ethos_cli.runtime_provider import resolve_runtime_provider

    config = {
        "model": {"provider": "custom:relay", "default": "test-model", "base_url": base_url},
        "custom_providers": [
            {"name": "relay", "base_url": base_url, "api_key": "test-relay-key"},
        ],
    }
    if configured_mode:
        config["custom_providers"][0]["api_mode"] = configured_mode
    home = Path(os.environ["ETHOS_HOME"])
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")

    runtime = resolve_runtime_provider(requested="custom:relay")
    assert runtime["api_mode"] == expected_mode
    if not configured_mode:
        assert (host_mandated_api_mode(base_url) == "codex_responses") == (expected_mode == "codex_responses")

    # Title generation can resolve a named provider before a main runtime is bound.
    client, model = resolve_provider_client("custom:relay", "test-model")
    try:
        assert model == "test-model"
        assert isinstance(client, CodexAuxiliaryClient) == (expected_mode == "codex_responses")
    finally:
        if client is not None:
            client.close()
