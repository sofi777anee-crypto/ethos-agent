"""Execute a short, explicit Android UI plan on the phone attached to a mobile chat.

The tool is deliberately narrow: it accepts a small allowlisted action list,
requires a one-time gateway consent for the exact plan, and never accepts shell,
ADB, code, or arbitrary Android intents.
"""
from __future__ import annotations

import json
from typing import Any

from tools.registry import registry, tool_error
from tui_gateway.mobile_actions import MobileActionError, ensure_mobile_session, request_mobile_plan, validate_plan


PLAN_SCHEMA = {
    "name": "mobile_execute_plan",
    "description": (
        "Execute a short, explicit sequence of UI actions on the Android phone attached to the current Ethos mobile "
        "chat. Use only when the user asks you to do something on their phone. Provide the complete action plan in "
        "1-8 steps; the phone will show an approval request for this exact plan before anything runs. Supported "
        "actions: launch_app(app), tap_text(text), type_text(text), press_back, open_url(url), wait(milliseconds). "
        "Include a short wait after opening an app or changing screens before targeting newly rendered text. "
        "This tool is available only from an active Ethos mobile chat; it does not support shell or arbitrary code."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "goal": {
                "type": "string",
                "description": "Short natural-language purpose shown in the approval request (1-240 characters).",
            },
            "steps": {
                "type": "array",
                "minItems": 1,
                "maxItems": 8,
                "description": "Complete ordered action plan. Each item must use one supported action and its listed fields.",
                "items": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["launch_app", "tap_text", "type_text", "press_back", "open_url", "wait"]},
                        "app": {"type": "string", "description": "Visible application name for launch_app."},
                        "text": {"type": "string", "description": "Exact visible text for tap_text, or literal input for type_text."},
                        "url": {"type": "string", "description": "Public http/https URL for open_url."},
                        "milliseconds": {"type": "integer", "description": "Delay for wait (100-5000 ms)."},
                    },
                    "required": ["action"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["goal", "steps"],
        "additionalProperties": False,
    },
}
MAX_APPROVAL_TEXT_CHARS = 3000


def _approval_text(goal: str, steps: list[dict[str, Any]]) -> str:
    lines = [f"الهدف: {goal}"]
    labels = {
        "launch_app": lambda step: f"افتح التطبيق: {step['app']}",
        "tap_text": lambda step: f"اضغط على النص: «{step['text']}»",
        "type_text": lambda step: f"اكتب النص التالي: «{step['text']}»",
        "press_back": lambda step: "اضغط رجوع",
        "open_url": lambda step: f"افتح الرابط: {step['url']}",
        "wait": lambda step: f"انتظر {step['milliseconds']} مللي ثانية",
    }
    for index, step in enumerate(steps, start=1):
        lines.append(f"{index}. {labels[step['action']](step)}")
    return "\n".join(lines)


def mobile_execute_plan(goal: str, steps: Any) -> str:
    """Validate, request exact one-time user consent, then dispatch to the same mobile chat session."""
    purpose = str(goal or "").strip()
    if not purpose or len(purpose) > 240:
        return tool_error("goal must be 1-240 characters")
    try:
        from tools.approval_context import get_current_session_key

        canonical_steps = validate_plan(steps)
        session_key = get_current_session_key(default="")
        ensure_mobile_session(session_key)
        plan_text = _approval_text(purpose, canonical_steps)
        if len(plan_text) > MAX_APPROVAL_TEXT_CHARS:
            return tool_error(
                f"خطة الهاتف طويلة جدًا لعرضها كاملة للموافقة ({MAX_APPROVAL_TEXT_CHARS} حرف كحد أقصى). "
                "قسّم المهمة إلى خطط أقصر؛ لم يُطلب الإذن ولم يُرسل أي إجراء."
            )
        from tools.approval_prompt import request_elicitation_consent
        consent = request_elicitation_consent(
            f"يطلب الوكيل تنفيذ خطة على هاتف Android المتصل بهذه المحادثة.\n{plan_text}",
            "لن يبدأ أي إجراء قبل موافقتك. ستُنفّذ الخطوات المعروضة فقط، بهذا الترتيب، مرة واحدة.",
            surface="mobile-action-plan",
        )
        if consent != "accept":
            return tool_error("لم يوافق المستخدم على خطة الهاتف؛ لم يُرسل أي إجراء إلى الجهاز. لا تعاود المحاولة من دون طلب صريح جديد.")
        result = request_mobile_plan(session_key, canonical_steps)
        return json.dumps({"goal": purpose, **result}, ensure_ascii=False)
    except (ValueError, MobileActionError) as exc:
        return tool_error(str(exc))
    except Exception:
        return tool_error("تعذر إرسال خطة الهاتف بأمان. لم تُنفّذ الخطة؛ تحقق من اتصال تطبيق Ethos ثم أعد المحاولة عند الطلب.")


registry.register(
    name="mobile_execute_plan",
    toolset="mobile_device",
    schema=PLAN_SCHEMA,
    handler=lambda args, **kwargs: mobile_execute_plan(
        goal=args.get("goal", ""), steps=args.get("steps")),
    emoji="📱",
)
