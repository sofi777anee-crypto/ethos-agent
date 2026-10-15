"""Tests for the Nous-Ethos-3/4 non-agentic warning detector.

Prior to this check, the warning fired on any model whose name contained
``"ethos"`` anywhere (case-insensitive). That false-positived on unrelated
local Modelfiles such as ``ethos-brain:qwen3-14b-ctx16k`` — a tool-capable
Qwen3 wrapper that happens to live under the "ethos" tag namespace.

``is_nous_ethos_non_agentic`` should only match the actual Ethos Technologies
Ethos-3 / Ethos-4 chat family.
"""

from __future__ import annotations

import pytest

from ethos_cli.model_switch import (
    _ETHOS_MODEL_WARNING,
    _check_ethos_model_warning,
    is_nous_ethos_non_agentic,
)


@pytest.mark.parametrize(
    "model_name",
    [
        "NousResearch/Ethos-3-Llama-3.1-70B",
        "NousResearch/Ethos-3-Llama-3.1-405B",
        "ethos-3",
        "Ethos-3",
        "ethos-4",
        "ethos-4-405b",
        "ethos_4_70b",
        "openrouter/ethos3:70b",
        "openrouter/nousresearch/ethos-4-405b",
        "NousResearch/Ethos3",
        "ethos-3.1",
    ],
)
def test_matches_real_nous_ethos_chat_models(model_name: str) -> None:
    assert is_nous_ethos_non_agentic(model_name), (
        f"expected {model_name!r} to be flagged as Nous Ethos 3/4"
    )
    assert _check_ethos_model_warning(model_name) == _ETHOS_MODEL_WARNING


