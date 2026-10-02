from __future__ import annotations

import pytest

from hermes_cli.web_routers.website_contracts import VerificationContractError, verify_contract


HTML = """<!doctype html><html><head><title>Hermes Cafe</title></head><body><h1>Welcome to Hermes Cafe</h1><a href='/menu'>Menu</a><form><input id='email' name='email'></form><section id='services'></section></body></html>"""


def test_verification_contract_checks_explicit_website_requirements():
    result = verify_contract(
        HTML,
        {
            "title_contains": "Cafe",
            "required_text": ["Welcome to Hermes Cafe"],
            "required_selectors": ["h1", "#services", "form"],
            "required_links": ["/menu"],
            "required_fields": ["email"],
        },
    )
    assert result["status"] == "passed"
    assert all(check["passed"] for check in result["checks"])


def test_verification_contract_fails_with_actionable_error():
    with pytest.raises(VerificationContractError, match="Missing text"):
        verify_contract(HTML, {"required_text": ["Pricing section"]})
