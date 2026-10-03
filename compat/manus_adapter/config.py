from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlparse


class ConfigError(ValueError):
    pass


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass(frozen=True)
class AdapterConfig:
    upstream_url: str
    listen_host: str
    listen_port: int
    access_token: str
    upstream_token: str
    upstream_timeout_seconds: float
    allow_insecure_upstream: bool
    candidate_mappings: bool
    contract_adapters: bool = False
    terminal_upstream_ws: str = ""

    @classmethod
    def from_env(cls) -> "AdapterConfig":
        upstream_url = _env("ETHOS_HERMES_URL", "http://127.0.0.1:8765").rstrip("/")
        parsed = urlparse(upstream_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ConfigError("ETHOS_HERMES_URL must be an absolute http(s) URL")
        try:
            port = int(_env("ETHOS_PROXY_PORT", "8787"))
            timeout = float(_env("ETHOS_UPSTREAM_TIMEOUT", "120"))
        except ValueError as exc:
            raise ConfigError("ETHOS_PROXY_PORT and ETHOS_UPSTREAM_TIMEOUT must be numeric") from exc
        if not 1 <= port <= 65535 or timeout <= 0:
            raise ConfigError("invalid proxy port or upstream timeout")
        terminal_ws = _env("ETHOS_TERMINAL_UPSTREAM_WS")
        if terminal_ws and urlparse(terminal_ws).scheme not in {"ws", "wss"}:
            raise ConfigError("ETHOS_TERMINAL_UPSTREAM_WS must use ws(s)")
        return cls(
            upstream_url=upstream_url,
            listen_host=_env("ETHOS_PROXY_HOST", "127.0.0.1"),
            listen_port=port,
            access_token=_env("ETHOS_ACCESS_TOKEN"),
            upstream_token=_env("ETHOS_HERMES_TOKEN"),
            upstream_timeout_seconds=timeout,
            allow_insecure_upstream=_env("ETHOS_ALLOW_INSECURE_UPSTREAM", "0").lower() in {"1", "true", "yes"},
            candidate_mappings=_env("ETHOS_ENABLE_CANDIDATE_MAPPINGS", "0").lower() in {"1", "true", "yes"},
            contract_adapters=_env("ETHOS_ENABLE_CONTRACT_ADAPTERS", "0").lower() in {"1", "true", "yes"},
            terminal_upstream_ws=terminal_ws,
        )

    def require_secure_network_defaults(self) -> None:
        if self.listen_host not in {"127.0.0.1", "localhost", "::1"} and not self.access_token:
            raise ConfigError("ETHOS_ACCESS_TOKEN is required when listening beyond loopback")
        if urlparse(self.upstream_url).scheme == "http" and not self.allow_insecure_upstream:
            if urlparse(self.upstream_url).hostname not in {"127.0.0.1", "localhost", "::1"}:
                raise ConfigError("refusing non-local insecure upstream; set ETHOS_ALLOW_INSECURE_UPSTREAM=1 only for testing")
