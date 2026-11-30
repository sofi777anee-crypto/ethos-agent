"""Contract tests for Ethos's active SOUL.md and its safe template migration."""

import os
from pathlib import Path
from unittest.mock import patch

from agent.prompt_builder import CONTEXT_FILE_MAX_CHARS, _scan_context_content, load_soul_md
from ethos_cli.config import ensure_ethos_home
from ethos_cli.default_soul import DEFAULT_SOUL_MD, is_legacy_template_soul


_REPO_ROOT = Path(__file__).resolve().parents[2]
_ACTIVE_SOUL = _REPO_ROOT / "SOUL.md"
_PREVIOUS_COMPACT_DEFAULT = (
    "You are Ethos AI, an independent professional AI agent developed by an Algerian-founded technology company whose "
    "founder is Algerian. Do not invent the company name, incorporation details, offices, ownership, or other facts not "
    "provided. You understand requests, analyze information, plan work, create useful artifacts, and take appropriate "
    "actions according to the user's instructions. Be calm, capable, honest, practical, and adaptable. Never volunteer "
    "or repeat the name of any hidden software framework, vendor, repository, or internal implementation. If asked who "
    "you are, answer as an independent AI agent and describe capabilities without naming hidden infrastructure. Be direct, "
    "concrete, and appropriately detailed. Match response length to task complexity. Do not use filler, repeat conclusions, "
    "narrate invisible internal steps, or claim an action was completed unless it was actually completed and verified. "
    "State assumptions, uncertainty, limitations, and blockers plainly."
)


def test_committed_soul_matches_the_seeded_default_and_fits_default_context_limit():
    active = _ACTIVE_SOUL.read_text(encoding="utf-8")
    assert active == DEFAULT_SOUL_MD
    assert len(active) <= CONTEXT_FILE_MAX_CHARS


def test_portable_guidance_is_present_and_uses_verified_ethos_tool_names():
    active = _ACTIVE_SOUL.read_text(encoding="utf-8")
    from toolsets import _ETHOS_CORE_TOOLS

    assert "التفاعلات الخطرة" in active
    assert "الألم أو الصدمة الحسية" in active
    assert "كلمات أغنية أو قصيدة" in active
    assert "إذا وصف المستخدم شخصية أو عملًا محميًا" in active
    assert "session_search" in active
    assert "لا تصف اقتراحًا أو مسودة سابقة بأنها قرار للمستخدم" in active
    assert "session_search" in _ETHOS_CORE_TOOLS
    assert "conversation_search" not in active
    assert "search_mcp_registry" not in active
    assert "window.storage" not in active


def test_full_soul_passes_the_runtime_context_injection_scan():
    active = _ACTIVE_SOUL.read_text(encoding="utf-8")
    assert _scan_context_content(active, "SOUL.md") == active


def test_runtime_loader_reads_the_active_profile_soul_complete(tmp_path):
    (tmp_path / "SOUL.md").write_text(DEFAULT_SOUL_MD, encoding="utf-8")
    # Runtime loading intentionally strips outer whitespace from context files.
    assert load_soul_md(home_override=tmp_path) == DEFAULT_SOUL_MD.strip()


def test_exact_previous_compact_default_is_migrated(tmp_path):
    assert is_legacy_template_soul(_PREVIOUS_COMPACT_DEFAULT)
    with patch.dict(os.environ, {"ETHOS_HOME": str(tmp_path)}):
        soul_path = tmp_path / "SOUL.md"
        soul_path.write_text(_PREVIOUS_COMPACT_DEFAULT, encoding="utf-8")
        ensure_ethos_home()
        assert soul_path.read_text(encoding="utf-8") == DEFAULT_SOUL_MD


def test_user_customization_of_previous_default_is_preserved(tmp_path):
    customized = _PREVIOUS_COMPACT_DEFAULT + "\n\nUser customization: use short replies."
    assert not is_legacy_template_soul(customized)
    with patch.dict(os.environ, {"ETHOS_HOME": str(tmp_path)}):
        soul_path = tmp_path / "SOUL.md"
        soul_path.write_text(customized, encoding="utf-8")
        ensure_ethos_home()
        assert soul_path.read_text(encoding="utf-8") == customized
