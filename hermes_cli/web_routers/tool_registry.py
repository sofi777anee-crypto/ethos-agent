"""Small, explicit tool registry used by the web task executor.

Tools are registered with a name, capability declaration, approval policy, and
idempotency contract. Unknown tools never execute; this is the boundary that
keeps a planner from turning arbitrary text into arbitrary process execution.
"""
from __future__ import annotations

from dataclasses import dataclass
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


class ToolNotFoundError(KeyError):
    pass


class ToolApprovalRequiredError(PermissionError):
    pass


_REGISTRY: dict[str, ToolSpec] = {}
_REAL_TOOLS_LOADED = False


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
        {"name": spec.name, "description": spec.description, "capability": spec.capability, "requires_approval": spec.requires_approval, "idempotent": spec.idempotent}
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

__all__ = ["ToolApprovalRequiredError", "ToolNotFoundError", "ToolSpec", "execute_tool", "get_tool", "list_tools", "register_tool"]
