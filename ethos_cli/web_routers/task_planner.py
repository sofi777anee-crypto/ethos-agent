"""Deterministic plan compiler for the web Task Runtime.

The planner deliberately does not invent execution steps with an LLM. It
validates an explicit plan, rejects unsafe graph shapes, and produces a
stable, auditable representation that can be approved before execution.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any

_KEY = re.compile(r"^[a-z][a-z0-9_-]{0,79}$")
_MAX_STEPS = 50


class PlanValidationError(ValueError):
    """Raised when a plan cannot be safely compiled into a task graph."""


def _normalize_steps(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(steps, list) or not steps or len(steps) > _MAX_STEPS:
        raise PlanValidationError(f"Plan must contain between 1 and {_MAX_STEPS} steps")
    normalized: list[dict[str, Any]] = []
    keys: set[str] = set()
    for position, raw in enumerate(steps):
        if not isinstance(raw, dict):
            raise PlanValidationError(f"Step {position + 1} must be an object")
        key = str(raw.get("key") or raw.get("step_key") or "").strip().lower()
        if not _KEY.fullmatch(key):
            raise PlanValidationError(f"Invalid step key: {key or '<empty>'}")
        if key in keys:
            raise PlanValidationError(f"Duplicate step key: {key}")
        keys.add(key)
        dependencies = [str(dep).strip().lower() for dep in (raw.get("depends_on") or [])]
        if len(dependencies) != len(set(dependencies)):
            raise PlanValidationError(f"Duplicate dependency in step: {key}")
        if key in dependencies:
            raise PlanValidationError(f"Step cannot depend on itself: {key}")
        normalized.append({
            "key": key,
            "title": str(raw.get("title") or key.replace("_", " ").title()).strip()[:240],
            "tool": str(raw.get("tool") or "runtime.checkpoint").strip()[:120],
            "input": raw.get("input") if isinstance(raw.get("input"), dict) else {},
            "repair_tool": str(raw.get("repair_tool") or "").strip()[:120] or None,
            "repair_input": raw.get("repair_input") if isinstance(raw.get("repair_input"), dict) else {},
            "depends_on": dependencies,
            "max_attempts": max(1, min(int(raw.get("max_attempts", 2)), 5)),
            "completion_contract": raw.get("completion_contract") or raw.get("contract") or {},
            "position": position,
        })
    for step in normalized:
        unknown = sorted(set(step["depends_on"]) - keys)
        if unknown:
            raise PlanValidationError(f"Unknown dependency for {step['key']}: {', '.join(unknown)}")
    return normalized


def topological_order(steps: list[dict[str, Any]]) -> list[str]:
    """Return a stable topological order, raising for cycles."""
    by_key = {step["key"]: step for step in steps}
    visiting: set[str] = set()
    visited: set[str] = set()
    ordered: list[str] = []

    def visit(key: str) -> None:
        if key in visiting:
            raise PlanValidationError(f"Circular dependency detected at: {key}")
        if key in visited:
            return
        visiting.add(key)
        for dependency in by_key[key]["depends_on"]:
            visit(dependency)
        visiting.remove(key)
        visited.add(key)
        ordered.append(key)

    for step in steps:
        visit(step["key"])
    return ordered


def compile_plan(*, goal: str, steps: list[dict[str, Any]], approval_required: bool = True) -> dict[str, Any]:
    goal = str(goal or "").strip()
    if not goal or len(goal) > 4000:
        raise PlanValidationError("Plan goal must contain 1-4000 characters")
    normalized = _normalize_steps(steps)
    order = topological_order(normalized)
    by_key = {step["key"]: step for step in normalized}
    compiled_steps = [{**by_key[key], "position": position} for position, key in enumerate(order)]
    unsigned = {"goal": goal, "steps": compiled_steps, "approval_required": bool(approval_required)}
    canonical = json.dumps(unsigned, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {
        "version": 1,
        "goal": goal,
        "steps": compiled_steps,
        "order": order,
        "approval_required": bool(approval_required),
        "approval_status": "pending" if approval_required else "not_required",
        "plan_hash": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "created_at": time.time(),
    }


__all__ = ["PlanValidationError", "compile_plan", "topological_order"]
