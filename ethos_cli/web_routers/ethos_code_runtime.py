"""User-scoped coding runtime detection and consented installation for the web dashboard."""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ethos_cli.config import get_ethos_home

router = APIRouter()
_PACKAGE = "opencode-ai"
_INSTALL_LOCK = threading.Lock()


class RuntimeInstallBody(BaseModel):
    approved: bool = False


class RuntimeQuestionBody(BaseModel):
    goal: str = Field(min_length=1, max_length=4_000)
    action: Literal["create", "edit", "android_app"]


class RuntimeQuestionChoice(BaseModel):
    value: Literal["approve", "decline"]
    label: str = Field(min_length=1, max_length=180)


class RuntimeAgentQuestion(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    question: str = Field(min_length=1, max_length=700)
    decline_reply: str = Field(min_length=1, max_length=500)
    choices: list[RuntimeQuestionChoice] = Field(min_length=2, max_length=2)


def _runtime_root() -> Path:
    root = (get_ethos_home() / "runtimes" / "ethos-code").resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def resolve_binary() -> str | None:
    configured = os.getenv("OPENCODE_BIN", "").strip()
    candidates = [configured] if configured else []
    root = _runtime_root()
    candidates.extend([
        str(root / "node_modules" / ".bin" / "opencode"),
        str(root / "node_modules" / ".bin" / "opencode.exe"),
        "opencode",
        str(Path.home() / ".opencode" / "bin" / "opencode"),
    ])
    # Node version managers install global CLI binaries under versioned NVM
    # directories rather than on PATH in some service environments. Prefer the
    # newest installed runtime when PATH has been intentionally minimized.
    nvm_bins = Path.home() / ".nvm" / "versions" / "node"
    try:
        candidates.extend(
            str(path / "bin" / "opencode")
            for path in sorted(nvm_bins.iterdir(), reverse=True)
            if (path / "bin" / "opencode").is_file()
        )
    except OSError:
        pass
    for candidate in candidates:
        if not candidate:
            continue
        path = Path(candidate).expanduser()
        if path.is_file() and (os.access(path, os.X_OK) or path.suffix.lower() in {".cmd", ".exe"}):
            return str(path)
        found = shutil.which(candidate)
        if found:
            return found
    return None


def _npm_binary() -> str | None:
    try:
        from ethos_constants import find_node_executable
        return find_node_executable("npm") or shutil.which("npm")
    except Exception:
        return shutil.which("npm")


def status() -> dict[str, Any]:
    binary = resolve_binary()
    npm = _npm_binary()
    return {
        "display_name": "Ethos Code",
        "ready": bool(binary),
        "installable": bool(npm),
        "installing": _INSTALL_LOCK.locked(),
        "message": "Ethos Code جاهز للاستخدام." if binary else (
            "يحتاج Ethos Code إلى تثبيت داخل مساحة Ethos." if npm else
            "تعذر العثور على مدير الحزم المطلوب لتثبيت Ethos Code."
        ),
    }


def _generate_agent_question(body: RuntimeQuestionBody) -> RuntimeAgentQuestion:
    if not os.getenv("OPENAI_API_KEY", "").strip():
        raise HTTPException(status_code=503, detail="Agent question generation is not configured on this server.")
    try:
        from openai import OpenAI

        client = OpenAI(timeout=30, max_retries=0)
        response = client.chat.completions.create(
            model=os.getenv("ETHOS_TASK_ROUTER_MODEL", os.getenv("ETHOS_WEBSITE_BUILDER_MODEL", "gpt-5-mini")),
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are the Ethos agent, preparing to carry out the user's coding task. "
                        "Before continuing, ask for explicit permission to install the Ethos Code runtime, "
                        "which is required for this task when it is not already installed. The task may be "
                        "creating or editing a website, or creating an Android app. Be accurate: "
                        "the package is opencode-ai; it is installed only into the user's Ethos runtime "
                        "directory and does not require administrator privileges. Generate fresh, natural "
                        "UI copy in the same language the user used to describe this task. Infer the "
                        "language from the actual user task, not the browser, dashboard, or application "
                        "interface locale. If the task includes quoted site copy in another language, use "
                        "the language of the user's instruction. The title and question "
                        "must sound like a real agent asking the user, and must reflect the task brief; "
                        "do not use generic stored copy. Return exactly two choices: value=approve must "
                        "clearly mean allow the installation, and value=decline must clearly mean do not "
                        "install. Keep all copy concise and do not claim installation has already happened. "
                        "Also generate a task-aware decline_reply in the same language. It is shown only if "
                        "the user declines; acknowledge that no installation will occur and explain that "
                        "this coding task cannot continue without the runtime. "
                        "Return only the requested JSON object."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"User action: {'create a new website' if body.action == 'create' else 'edit an existing website' if body.action == 'edit' else 'create an Android app'}\n"
                        f"Actual user task: {body.goal.strip()}"
                    ),
                },
            ],
            max_completion_tokens=1500,
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "ethos_runtime_question",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "question": {"type": "string"},
                            "decline_reply": {"type": "string"},
                            "choices": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "value": {"type": "string", "enum": ["approve", "decline"]},
                                        "label": {"type": "string"},
                                    },
                                    "required": ["value", "label"],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": ["title", "question", "decline_reply", "choices"],
                        "additionalProperties": False,
                    },
                },
            },
        )
        content = response.choices[0].message.content or "{}"
        question = RuntimeAgentQuestion.model_validate_json(content)
        if {choice.value for choice in question.choices} != {"approve", "decline"}:
            raise ValueError("Agent did not return both decision choices")
        return question
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail="The agent could not generate a question. Please retry.") from exc


def _install() -> dict[str, Any]:
    npm = _npm_binary()
    if not npm:
        return {**status(), "ready": False, "installable": False, "error": "تعذر العثور على مدير الحزم لتثبيت Ethos Code."}
    root = _runtime_root()
    env = os.environ.copy()
    env.update({"HOME": str(root), "NPM_CONFIG_PREFIX": str(root), "NPM_CONFIG_AUDIT": "false", "NPM_CONFIG_FUND": "false"})
    try:
        subprocess.run(
            [npm, "install", "--prefix", str(root), "--no-package-lock", "--no-audit", "--no-fund", "--progress=false", _PACKAGE],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=900,
            check=True,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
        return {**status(), "ready": False, "error": "تعذر تثبيت Ethos Code. تحقق من اتصال الإنترنت ثم حاول مرة أخرى."}
    result = status()
    if not result["ready"]:
        result["error"] = "اكتمل التثبيت، لكن تعذر التحقق من جاهزية Ethos Code."
    return result


@router.get("/api/ethos-code/runtime")
def get_runtime_status() -> dict[str, Any]:
    return status()


@router.post("/api/ethos-code/runtime/question", response_model=RuntimeAgentQuestion)
def create_runtime_question(body: RuntimeQuestionBody) -> RuntimeAgentQuestion:
    current = status()
    if current["ready"]:
        raise HTTPException(status_code=409, detail="Ethos Code is already ready.")
    if not current["installable"]:
        raise HTTPException(status_code=409, detail=current["message"])
    return _generate_agent_question(body)


@router.post("/api/ethos-code/runtime/install")
def install_runtime(body: RuntimeInstallBody) -> dict[str, Any]:
    if not body.approved:
        return {**status(), "requires_confirmation": True}
    if resolve_binary():
        return status()
    if not _INSTALL_LOCK.acquire(blocking=False):
        return {**status(), "installing": True}
    try:
        result = _install()
    finally:
        _INSTALL_LOCK.release()
    return {**result, "installing": False}
