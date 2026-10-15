"""Deterministic contracts for verifying generated website requirements."""
from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any


class VerificationContractError(RuntimeError):
    pass


class _ContractParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str]]] = []
        self.links: set[str] = set()
        self.title = ""
        self._in_title = False
        self._title_parts: list[str] = []
        self._text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = {key.lower(): value or "" for key, value in attrs}
        tag = tag.lower()
        self.tags.append((tag, data))
        if tag == "a" and data.get("href"):
            self.links.add(data["href"].strip())
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text:
            return
        self._text_parts.append(text)
        if self._in_title:
            self._title_parts.append(text)

    @property
    def text(self) -> str:
        return " ".join(self._text_parts)

    def has_selector(self, selector: str) -> bool:
        selector = str(selector or "").strip()
        if not selector or any(char in selector for char in (" ", ">", "+", "~", ":")):
            return False
        match = re.fullmatch(r"(?:(?P<tag>[a-zA-Z][\w-]*)|)(?:(?P<id>#[\w-]+)|)(?:(?P<class>\.[\w-]+)|)(?:\[(?P<attr>[\w-]+)(?:=[\"']?(?P<value>[^\"']+)[\"']?)?\])?", selector)
        if not match:
            return False
        tag = (match.group("tag") or "").lower()
        wanted_id = (match.group("id") or "")[1:]
        wanted_class = (match.group("class") or "")[1:]
        attr = match.group("attr")
        value = match.group("value")
        for current_tag, attrs in self.tags:
            if tag and current_tag != tag:
                continue
            if wanted_id and attrs.get("id") != wanted_id:
                continue
            if wanted_class and wanted_class not in attrs.get("class", "").split():
                continue
            if attr and attr not in attrs:
                continue
            if attr and value is not None and attrs.get(attr) != value:
                continue
            return True
        return False


def verify_contract(html: str, contract: dict[str, Any] | None) -> dict[str, Any]:
    """Verify explicit, deterministic requirements against rendered-source HTML."""
    if not contract:
        return {"status": "not_requested", "checks": [], "errors": []}
    if not isinstance(contract, dict):
        raise VerificationContractError("Verification contract must be an object")
    parser = _ContractParser()
    parser.feed(str(html))
    errors: list[str] = []
    checks: list[dict[str, Any]] = []

    def check_list(name: str, values: Any, predicate, label: str) -> None:
        if not isinstance(values, list):
            errors.append(f"{name} must be a list")
            return
        for value in values:
            text = str(value)
            passed = bool(predicate(text))
            checks.append({"type": name, "value": text, "passed": passed})
            if not passed:
                errors.append(f"Missing {label}: {text}")

    check_list("required_text", contract.get("required_text", []), lambda value: value in parser.text, "text")
    check_list("required_selectors", contract.get("required_selectors", []), parser.has_selector, "selector")
    check_list("required_links", contract.get("required_links", []), lambda value: value in parser.links, "link")
    check_list("required_fields", contract.get("required_fields", []), lambda value: any(attrs.get("id") == value or attrs.get("name") == value for _, attrs in parser.tags), "field")
    title = contract.get("title_contains")
    if title is not None:
        expected = str(title)
        passed = expected.lower() in " ".join(parser._title_parts).lower()
        checks.append({"type": "title_contains", "value": expected, "passed": passed})
        if not passed:
            errors.append(f"Page title does not contain: {expected}")
    result = {"status": "failed" if errors else "passed", "checks": checks, "errors": errors, "links": sorted(parser.links), "title": " ".join(parser._title_parts)}
    if errors:
        raise VerificationContractError("; ".join(errors[:8]))
    return result


__all__ = ["VerificationContractError", "verify_contract"]
