"""Shared platform registry for Ethos Agent."""

from collections import OrderedDict
from typing import NamedTuple


class PlatformInfo(NamedTuple):
    """Metadata for a single platform entry."""
    label: str
    default_toolset: str


# Ordered so that TUI menus are deterministic.
PLATFORMS: OrderedDict[str, PlatformInfo] = OrderedDict([
    ("cli",            PlatformInfo(label="🖥️  CLI",            default_toolset="ethos-cli")),
    ("mobile",         PlatformInfo(label="📱 Ethos Android",   default_toolset="ethos-mobile")),
    ("telegram",       PlatformInfo(label="📱 Telegram",        default_toolset="ethos-telegram")),
    ("discord",        PlatformInfo(label="💬 Discord",         default_toolset="ethos-discord")),
    ("slack",          PlatformInfo(label="💼 Slack",           default_toolset="ethos-slack")),
    ("whatsapp",       PlatformInfo(label="📱 WhatsApp",        default_toolset="ethos-whatsapp")),
    ("whatsapp_cloud", PlatformInfo(label="📱 WhatsApp Business (Cloud)", default_toolset="ethos-whatsapp")),
    ("signal",         PlatformInfo(label="📡 Signal",          default_toolset="ethos-signal")),
    ("bluebubbles",    PlatformInfo(label="💙 BlueBubbles",     default_toolset="ethos-bluebubbles")),
    ("email",          PlatformInfo(label="📧 Email",           default_toolset="ethos-email")),
    ("homeassistant",  PlatformInfo(label="🏠 Home Assistant",  default_toolset="ethos-homeassistant")),
    ("mattermost",     PlatformInfo(label="💬 Mattermost",      default_toolset="ethos-mattermost")),
    ("matrix",         PlatformInfo(label="💬 Matrix",          default_toolset="ethos-matrix")),
    ("dingtalk",       PlatformInfo(label="💬 DingTalk",        default_toolset="ethos-dingtalk")),
    ("feishu",         PlatformInfo(label="🪽 Feishu",          default_toolset="ethos-feishu")),
    ("wecom",          PlatformInfo(label="💬 WeCom",           default_toolset="ethos-wecom")),
    ("wecom_callback", PlatformInfo(label="💬 WeCom Callback",  default_toolset="ethos-wecom-callback")),
    ("weixin",         PlatformInfo(label="💬 Weixin",          default_toolset="ethos-weixin")),
    ("qqbot",          PlatformInfo(label="💬 QQBot",           default_toolset="ethos-qqbot")),
    ("yuanbao",        PlatformInfo(label="🤖 Yuanbao",         default_toolset="ethos-yuanbao")),
    ("webhook",        PlatformInfo(label="🔗 Webhook",         default_toolset="ethos-webhook")),
    ("api_server",     PlatformInfo(label="🌐 API Server",      default_toolset="ethos-api-server")),
    ("cron",           PlatformInfo(label="⏰ Cron",            default_toolset="ethos-cron")),
])


def _plugin_label(entry) -> str:
    return f"{entry.emoji}  {entry.label}" if entry.emoji else entry.label


def platform_label(key: str, default: str = "") -> str:
    """Return the display label for a platform key (builtin, then plugin registry), or *default*."""
    info = PLATFORMS.get(key)
    if info is not None:
        return info.label
    try:
        from gateway.platform_registry import platform_registry
        entry = platform_registry.get(key)
        if entry:
            return _plugin_label(entry)
    except Exception:
        pass
    return default


def get_all_platforms() -> "OrderedDict[str, PlatformInfo]":
    """PLATFORMS plus plugin-registered platforms (appended after builtins) — use for menus."""
    merged = OrderedDict(PLATFORMS)
    try:
        from gateway.platform_registry import platform_registry
        for entry in platform_registry.plugin_entries():
            if entry.name not in merged:
                merged[entry.name] = PlatformInfo(_plugin_label(entry), f"ethos-{entry.name}")
    except Exception:
        pass
    return merged
