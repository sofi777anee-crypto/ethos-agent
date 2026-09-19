import subprocess

import pytest

from hermes_cli.web_routers import website_browser_verifier as verifier


def test_browser_verification_passes_with_rendered_dom(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<html><body><h1>Ready</h1></body></html>", encoding="utf-8")
    monkeypatch.setattr(verifier, "_chromium_binary", lambda: "/usr/bin/chromium")

    def runner(command, **kwargs):
        screenshot = next(value for value in command if value.startswith("--screenshot=")).split("=", 1)[1]
        open(screenshot, "wb").write(b"png")
        return subprocess.CompletedProcess(command, 0, stdout="<html><body>Ready</body></html>", stderr="")

    report = verifier.verify_preview(tmp_path, runner=runner)
    assert report["status"] == "passed"
    assert set(report["viewports"]) == {"desktop", "mobile"}
    assert report["viewports"]["mobile"]["screenshot"] == "mobile.png"


def test_browser_verification_rejects_console_errors(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<html><body>Broken</body></html>", encoding="utf-8")
    monkeypatch.setattr(verifier, "_chromium_binary", lambda: "/usr/bin/chromium")

    def runner(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout="<html><body>Broken</body></html>", stderr="CONSOLE(1): SEVERE JavaScript error")

    with pytest.raises(RuntimeError, match="runtime errors"):
        verifier.verify_preview(tmp_path, runner=runner)


def test_browser_verification_can_be_disabled(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<html><body>Skip</body></html>", encoding="utf-8")
    monkeypatch.setenv("HERMES_WEBSITE_BROWSER_VERIFY", "off")
    report = verifier.verify_preview(tmp_path)
    assert report == {"status": "skipped", "reason": "browser verification disabled"}
