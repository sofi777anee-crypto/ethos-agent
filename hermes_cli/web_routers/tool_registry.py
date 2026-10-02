"""Small, explicit tool registry used by the web task executor.

Tools are registered with a name, capability declaration, approval policy, and
idempotency contract. Unknown tools never execute; this is the boundary that
keeps a planner from turning arbitrary text into arbitrary process execution.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Callable


ToolHandler = Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    capability: str
    requires_approval: bool
    idempotent: bool
    handler: ToolHandler
    packs: tuple[str, ...] = ()
    risk: str = "low"


class ToolNotFoundError(KeyError):
    pass


class ToolApprovalRequiredError(PermissionError):
    pass


_REGISTRY: dict[str, ToolSpec] = {}
_REAL_TOOLS_LOADED = False
_PACK_DESCRIPTIONS = {
    "browser": "Chromium navigation, DOM reading, and browser interaction",
    "files": "Workspace file inspection and mutation",
    "http": "Public HTTP/API requests",
    "git": "Local Git inspection and repository operations",
    "github": "GitHub issues and pull requests",
    "website": "Website Builder verification, versions, and repair",
    "runtime": "Task state, contracts, and deterministic transforms",
}


def _ensure_real_tools() -> None:
    global _REAL_TOOLS_LOADED
    if _REAL_TOOLS_LOADED:
        return
    from hermes_cli.web_routers.real_tools import register_real_tools

    register_real_tools()
    _REAL_TOOLS_LOADED = True


def register_tool(spec: ToolSpec) -> ToolSpec:
    if not spec.name or spec.name in _REGISTRY:
        raise ValueError(f"Tool already registered or unnamed: {spec.name!r}")
    _REGISTRY[spec.name] = spec
    return spec


def get_tool(name: str) -> ToolSpec:
    _ensure_real_tools()
    try:
        return _REGISTRY[name]
    except KeyError as exc:
        raise ToolNotFoundError(name) from exc


def list_tools() -> list[dict[str, Any]]:
    _ensure_real_tools()
    return [
        {"name": spec.name, "description": spec.description, "capability": spec.capability, "requires_approval": spec.requires_approval, "idempotent": spec.idempotent, "packs": list(spec.packs or (spec.name.split(".", 1)[0],)), "risk": spec.risk if not spec.requires_approval else "high"}
        for spec in sorted(_REGISTRY.values(), key=lambda item: item.name)
    ]


def execute_tool(name: str, payload: dict[str, Any] | None, context: dict[str, Any], *, approved: bool) -> dict[str, Any]:
    _ensure_real_tools()
    spec = get_tool(name)
    if spec.requires_approval and not approved:
        raise ToolApprovalRequiredError(f"Tool requires approval: {name}")
    result = spec.handler(payload or {}, context)
    if not isinstance(result, dict):
        raise TypeError(f"Tool returned a non-object result: {name}")
    return {"tool": name, "capability": spec.capability, **result}


def list_tool_packs() -> list[dict[str, Any]]:
    _ensure_real_tools()
    counts = {name: 0 for name in _PACK_DESCRIPTIONS}
    for spec in _REGISTRY.values():
        for pack in spec.packs or (spec.name.split(".", 1)[0],):
            counts[pack] = counts.get(pack, 0) + 1
    return [{"name": name, "description": description, "tool_count": counts.get(name, 0)} for name, description in _PACK_DESCRIPTIONS.items()]


def discover_tools(query: str = "", *, packs: list[str] | None = None, allow_mutations: bool = False, limit: int = 20) -> list[dict[str, Any]]:
    """Return the most relevant tools without exposing mutation tools by default."""
    _ensure_real_tools()
    terms = [term for term in re.findall(r"[a-z0-9_]+", str(query or "").lower()) if len(term) > 1]
    wanted = {str(pack).lower() for pack in (packs or []) if str(pack).strip()}
    ranked: list[tuple[int, dict[str, Any]]] = []
    for spec in _REGISTRY.values():
        spec_packs = set(spec.packs or (spec.name.split(".", 1)[0],))
        if wanted and not spec_packs.intersection(wanted):
            continue
        if spec.requires_approval and not allow_mutations:
            continue
        haystack = f"{spec.name} {spec.description} {spec.capability}".lower()
        score = sum((4 if term in spec.name.lower() else 2 if term in spec.capability.lower() else 1) for term in terms)
        if terms and score == 0:
            continue
        ranked.append((score, {"name": spec.name, "description": spec.description, "capability": spec.capability, "requires_approval": spec.requires_approval, "packs": list(spec_packs), "risk": spec.risk if not spec.requires_approval else "high", "relevance": score}))
    ranked.sort(key=lambda item: (-item[0], item[1]["name"]))
    return [item for _, item in ranked[:max(1, min(int(limit), 100))]]


def _checkpoint(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    return {"checkpoint": payload.get("checkpoint") or context.get("step_key"), "value": payload.get("value"), "recorded": True}


def _echo(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    return {"value": payload, "echoed": True}


def _website_contract(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """Validate a website execution result supplied by an existing adapter."""
    required = [str(item) for item in (payload.get("required") or [])]
    result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
    missing = [key for key in required if key not in result]
    if missing:
        raise ValueError(f"Website contract missing fields: {', '.join(missing)}")
    return {"validated": True, "fields": sorted(result), "result": result}


register_tool(ToolSpec("runtime.checkpoint", "Persist a deterministic execution checkpoint.", "task_state", False, True, _checkpoint))
register_tool(ToolSpec("runtime.echo", "Return structured input for deterministic adapter tests and simple transforms.", "data_transform", False, True, _echo))
register_tool(ToolSpec("website.contract", "Validate evidence returned by a Website Builder adapter.", "website_verification", False, True, _website_contract))

__all__ = ["ToolApprovalRequiredError", "ToolNotFoundError", "ToolSpec", "discover_tools", "execute_tool", "get_tool", "list_tool_packs", "list_tools", "register_tool"]
