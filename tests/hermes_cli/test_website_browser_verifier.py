import subprocess
import threading

import pytest

from hermes_cli.web_routers import website_browser_verifier as verifier


def test_browser_verification_passes_with_rendered_dom(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<html><body><h1>Ready</h1></body></html>", encoding="utf-8")
    monkeypatch.setattr(verifier, "_chromium_binary", lambda: "/usr/bin/chromium")

    def runner(command, **kwargs):
        screenshot = next((value for value in command if value.startswith("--screenshot=")), None)
        if screenshot:
            open(screenshot.split("=", 1)[1], "wb").write(b"png")
        else:
            return subprocess.CompletedProcess(command, 0, stdout='<html><body data-hermes-layout="{&quot;scroll_width&quot;:390,&quot;client_width&quot;:390,&quot;outside_count&quot;:0}"></body></html>', stderr="")
        return subprocess.CompletedProcess(command, 0, stdout="<html><body>Ready</body></html>", stderr="")

    report = verifier.verify_preview(tmp_path, runner=runner)
    assert report["status"] == "passed"
    assert set(report["viewports"]) == {"desktop", "mobile"}
    assert set(report["layout"]) == {"desktop", "mobile"}
    assert report["layout"]["mobile"]["status"] == "passed"
    assert report["viewports"]["mobile"]["screenshot"] == "mobile.png"


def test_browser_verification_rejects_console_errors(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<html><body>Broken</body></html>", encoding="utf-8")
    monkeypatch.setattr(verifier, "_chromium_binary", lambda: "/usr/bin/chromium")

    def runner(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout="<html><body>Broken</body></html>", stderr="CONSOLE(1): SEVERE JavaScript error")

    artifacts = tmp_path / "artifacts"
    with pytest.raises(RuntimeError, match="runtime errors"):
        verifier.verify_preview(tmp_path, artifact_dir=artifacts, runner=runner)
    assert (artifacts / "report.json").is_file()
    assert '"status": "failed"' in (artifacts / "report.json").read_text(encoding="utf-8")


def test_browser_verification_can_be_disabled(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<html><body>Skip</body></html>", encoding="utf-8")
    monkeypatch.setenv("HERMES_WEBSITE_BROWSER_VERIFY", "off")
    report = verifier.verify_preview(tmp_path)
    assert report == {"status": "skipped", "reason": "browser verification disabled"}


def test_preview_repair_stops_when_cancelled(tmp_path):
    from hermes_cli.web_routers import website_projects

    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(RuntimeError, match="cancelled"):
        website_projects._repair_preview_with_opencode(tmp_path, "broken script", cancelled)


def test_quality_checks_report_accessibility_errors():
    report = verifier._quality_checks('<html><body><h1>Home</h1><img src="hero.png"><input type="email"><button></button></body></html>', viewport="mobile")
    assert any("alt" in error for error in report["errors"])
    assert any("accessible label" in error for error in report["errors"])
    assert any("accessible name" in error for error in report["errors"])
    assert "Document direction is not explicitly declared" in report["warnings"]
    assert "Viewport meta tag is missing; mobile layout may not adapt" in report["warnings"]


def test_published_verification_checks_both_viewports(tmp_path, monkeypatch):
    monkeypatch.setattr(verifier, "_chromium_binary", lambda: "/usr/bin/chromium")
    monkeypatch.setattr(verifier, "_http_metrics", lambda *_args: {"http_status": 200, "ttfb_ms": 42.0, "body_bytes": 123})

    def runner(command, **kwargs):
        screenshot = next(value for value in command if value.startswith("--screenshot=")).split("=", 1)[1]
        open(screenshot, "wb").write(b"png")
        return subprocess.CompletedProcess(command, 0, stdout="<html dir='rtl'><body><h1>Published</h1></body></html>", stderr="")

    report = verifier.verify_published("https://published.example.test", artifact_dir=tmp_path / "published", runner=runner)
    assert report["status"] == "passed"
    assert set(report["viewports"]) == {"desktop", "mobile"}
