"""Regression tests for max_tokens propagation from config.yaml to AIAgent.

Covers #20741: `model.max_tokens` was silently dropped before reaching the
gateway-spawned agent, so providers without a hardcoded default (OpenRouter
free models, Ollama Cloud, custom OpenAI-compatible endpoints) truncated long
generations with `finish_reason="length"`.

Precedence verified here:
    ETHOS_MAX_TOKENS env  >  model.max_tokens  >  per-provider
    max_output_tokens  >  None
"""

import importlib
import os
import sys
import textwrap

import pytest


@pytest.fixture
def isolated_home(tmp_path, monkeypatch):
    """Isolated ETHOS_HOME with a writable config.yaml and a clean module cache.

    These tests deliberately re-import ``ethos_cli`` / ``gateway`` so each
    config write is read fresh. To avoid leaking that purge into sibling test
    files in the same worker (which breaks their import-time mocks), we snapshot
    the affected modules and restore them on teardown.
    """
    ethos_home = tmp_path / ".ethos"
    ethos_home.mkdir()
    monkeypatch.setenv("ETHOS_HOME", str(ethos_home))
    monkeypatch.delenv("ETHOS_MAX_TOKENS", raising=False)

    _saved = {
        k: v
        for k, v in sys.modules.items()
        if k.startswith(("ethos_cli", "gateway"))
    }

    def write_cfg(body: str) -> None:
        (ethos_home / "config.yaml").write_text(textwrap.dedent(body))

    def fresh_gateway():
        for mod in list(sys.modules.keys()):
            if mod.startswith(("ethos_cli", "gateway")):
                del sys.modules[mod]
        return importlib.import_module("gateway.run")

    try:
        yield write_cfg, fresh_gateway
    finally:
        # Drop anything we (re)imported, then restore the pre-test snapshot so
        # the next test file sees the module objects it was loaded with.
        for k in list(sys.modules.keys()):
            if k.startswith(("ethos_cli", "gateway")):
                del sys.modules[k]
        sys.modules.update(_saved)


def test_top_level_max_tokens_propagates(isolated_home):
    """model.max_tokens is read into the gateway runtime kwargs (#20741)."""
    write_cfg, fresh_gateway = isolated_home
    write_cfg(
        """
        model:
          default: glm-5.1
          provider: openrouter
          max_tokens: 16384
        """
    )
    grun = fresh_gateway()
    kw = grun._resolve_runtime_agent_kwargs()
    assert kw["max_tokens"] == 16384


def test_per_provider_max_output_tokens_fallback(isolated_home):
    """A custom provider's max_output_tokens fills in when no global is set."""
    write_cfg, fresh_gateway = isolated_home
    write_cfg(
        """
        model:
          default: glm-5.1
          provider: mylocal
        providers:
          mylocal:
            api: http://localhost:11434/v1
            api_key: sk-test
            default_model: glm-5.1
            max_output_tokens: 12000
        """
    )
    grun = fresh_gateway()
    kw = grun._resolve_runtime_agent_kwargs()
    assert kw["max_tokens"] == 12000


def test_custom_provider_key_env_provenance_reaches_agent_kwargs(isolated_home, monkeypatch):
    """The selected key's env-var source must survive gateway construction for billing."""
    write_cfg, fresh_gateway = isolated_home
    monkeypatch.setenv("ETHOS_TEST_PROVIDER_KEY", "test-key-not-logged")
    write_cfg(
        """
        model:
          default: gpt-4.1
          provider: sandbox
        providers:
          sandbox:
            api: https://api.manus.im/api/llm-proxy/v1
            key_env: ETHOS_TEST_PROVIDER_KEY
            default_model: gpt-4.1
        """
    )
    grun = fresh_gateway()

    kwargs = grun._resolve_runtime_agent_kwargs()

    assert kwargs["credential_source"] == "env:ETHOS_TEST_PROVIDER_KEY"
    assert "test-key-not-logged" not in kwargs["credential_source"]


def test_pooled_runtime_defers_provenance_to_selected_pool_entry(isolated_home):
    """A pool entry's own source must remain authoritative for platform billing overrides."""
    _write_cfg, fresh_gateway = isolated_home
    grun = fresh_gateway()

    kwargs = grun._runtime_agent_kwargs({
        "api_key": "test-key-not-logged",
        "credential_pool": object(),
        "source": "pool:custom:provider",
    })

    assert kwargs["credential_source"] == "unknown"
