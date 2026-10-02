from pathlib import Path
import yaml

for path in [Path.home() / ".hermes" / "config.yaml", Path.home() / ".hermes" / "users" / "admin" / "config.yaml"]:
    config = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    model = config.get("model") if isinstance(config.get("model"), dict) else {}
    model["default"] = "gpt-5-mini"
    model["provider"] = "custom:manus-proxy"
    model["api_mode"] = "chat_completions"
    config["model"] = model
    providers = config.get("providers") if isinstance(config.get("providers"), dict) else {}
    provider = providers.get("manus-proxy") if isinstance(providers.get("manus-proxy"), dict) else {}
    provider["default_model"] = "gpt-5-mini"
    provider["api_mode"] = "chat_completions"
    providers["manus-proxy"] = provider
    config["providers"] = providers
    config.pop("agent", None)
    path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    path.chmod(0o600)
    print(f"updated {path}")
