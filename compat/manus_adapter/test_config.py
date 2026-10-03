from __future__ import annotations

import pytest

from .config import AdapterConfig, ConfigError


def test_defaults_are_loopback_and_local(monkeypatch):
    for key in ("ETHOS_HERMES_URL", "ETHOS_PROXY_HOST", "ETHOS_PROXY_PORT", "ETHOS_ACCESS_TOKEN", "ETHOS_HERMES_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    cfg = AdapterConfig.from_env()
    cfg.require_secure_network_defaults()
    assert cfg.listen_host == "127.0.0.1"
    assert cfg.listen_port == 8787
    assert cfg.upstream_url == "http://127.0.0.1:8765"


def test_public_listener_requires_access_token(monkeypatch):
    monkeypatch.setenv("ETHOS_PROXY_HOST", "0.0.0.0")
    monkeypatch.delenv("ETHOS_ACCESS_TOKEN", raising=False)
    cfg = AdapterConfig.from_env()
    with pytest.raises(ConfigError, match="ETHOS_ACCESS_TOKEN"):
        cfg.require_secure_network_defaults()


def test_remote_insecure_upstream_is_rejected(monkeypatch):
    monkeypatch.setenv("ETHOS_HERMES_URL", "http://example.invalid:8765")
    cfg = AdapterConfig.from_env()
    with pytest.raises(ConfigError, match="insecure upstream"):
        cfg.require_secure_network_defaults()
