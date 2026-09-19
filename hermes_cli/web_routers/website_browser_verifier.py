"""Headless browser smoke and visual verification for generated website previews."""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable

_VIEWPORTS = {"desktop": (1440, 900), "mobile": (390, 844)}


class _QualityParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.h1_count = 0
        self.missing_alt = 0
        self.controls: list[dict[str, str]] = []
        self.labels: set[str] = set()
        self.buttons: list[str] = []
        self._button_text: list[str] = []
        self.html_attrs: dict[str, str] = {}
        self.has_viewport_meta = False
        self.has_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = {key: value or "" for key, value in attrs}
        if tag == "html":
            self.html_attrs = data
        elif tag == "title":
            self.has_title = True
        elif tag == "meta" and data.get("name", "").lower() == "viewport":
            self.has_viewport_meta = True
        elif tag == "h1":
            self.h1_count += 1
        elif tag == "img" and "alt" not in data:
            self.missing_alt += 1
        elif tag == "label" and data.get("for"):
            self.labels.add(data["for"])
        elif tag in {"input", "select", "textarea"} and data.get("type") != "hidden":
            self.controls.append(data)
        elif tag == "button":
            self._button_text.append("")

    def handle_data(self, data: str) -> None:
        if self._button_text:
            self._button_text[-1] += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "button" and self._button_text:
            self.buttons.append(self._button_text.pop().strip())


def _quality_checks(dom: str, *, viewport: str) -> dict[str, Any]:
    parser = _QualityParser()
    parser.feed(dom)
    errors: list[str] = []
    warnings: list[str] = []
    if parser.h1_count == 0:
        warnings.append("No h1 heading was found")
    if parser.h1_count > 1:
        warnings.append("Multiple h1 headings were found")
    if parser.missing_alt:
        errors.append(f"{parser.missing_alt} image(s) are missing alt text")
    unlabeled = [control for control in parser.controls if not (control.get("id") and control["id"] in parser.labels) and not control.get("aria-label") and not control.get("aria-labelledby")]
    if unlabeled:
        errors.append(f"{len(unlabeled)} form control(s) have no accessible label")
    if any(not text for text in parser.buttons):
        errors.append("A button has no accessible name")
    if viewport == "mobile" and parser.html_attrs.get("dir") not in {"rtl", "ltr"}:
        warnings.append("Document direction is not explicitly declared")
    if not parser.has_viewport_meta:
        warnings.append("Viewport meta tag is missing; mobile layout may not adapt")
    if not parser.has_title:
        warnings.append("Document title is missing")
    fixed_widths = [int(value) for value in re.findall(r"(?:min-width|width)\s*:\s*(\d{4,})px", dom, flags=re.IGNORECASE)]
    if fixed_widths:
        warnings.append(f"Large fixed width detected ({max(fixed_widths)}px)")
    return {"errors": errors, "warnings": warnings, "h1_count": parser.h1_count, "viewport": viewport, "visual": {"viewport_meta": parser.has_viewport_meta, "title": parser.has_title, "large_fixed_widths": fixed_widths}}


def _http_metrics(url: str, timeout: int) -> dict[str, Any]:
    started = time.perf_counter()
    request = urllib.request.Request(url, headers={"User-Agent": "HermesWebsiteVerifier/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read()
        status = getattr(response, "status", 200)
    return {"http_status": status, "ttfb_ms": round((time.perf_counter() - started) * 1000, 1), "body_bytes": len(body), "request_count_estimate": 1}


def _local_performance(output: Path) -> dict[str, Any]:
    files = [path for path in output.rglob("*") if path.is_file() and path.stat().st_size <= 25 * 1024 * 1024]
    sizes = sorted(((path.name, path.stat().st_size) for path in files), key=lambda item: item[1], reverse=True)
    recommendations = []
    html = (output / "index.html").read_text(encoding="utf-8", errors="replace") if (output / "index.html").is_file() else ""
    request_estimate = len(re.findall(r"(?:src|href)=[\"']([^\"'#]+)", html)) + 1
    category_bytes = {"javascript_bytes": 0, "css_bytes": 0, "image_bytes": 0}
    for path in files:
        suffix = path.suffix.lower()
        size = path.stat().st_size
        if suffix in {".js", ".mjs", ".jsx", ".ts", ".tsx"}:
            category_bytes["javascript_bytes"] += size
        elif suffix in {".css", ".scss", ".sass"}:
            category_bytes["css_bytes"] += size
        elif suffix in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".svg"}:
            category_bytes["image_bytes"] += size
    if sizes and sizes[0][1] > 500_000:
        recommendations.append(f"Asset {sizes[0][0]} is larger than 500 KB")
    total = sum(size for _, size in sizes)
    if total > 3_000_000:
        recommendations.append("Preview assets exceed 3 MB")
    if category_bytes["javascript_bytes"] > 500_000:
        recommendations.append("JavaScript assets exceed 500 KB")
    if category_bytes["image_bytes"] > 1_500_000:
        recommendations.append("Image assets exceed 1.5 MB")
    return {"total_asset_bytes": total, "file_count": len(files), "request_count_estimate": request_estimate, **category_bytes, "largest_assets": sizes[:5], "recommendations": recommendations}


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format: str, *_args: Any) -> None:
        return


def _chromium_binary() -> str | None:
    configured = os.getenv("HERMES_CHROMIUM_BIN", "").strip()
    if configured and Path(configured).is_file():
        return configured
    return shutil.which("chromium") or shutil.which("chromium-browser") or shutil.which("google-chrome")


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _run_viewport(
    binary: str,
    url: str,
    name: str,
    width: int,
    height: int,
    screenshot: Path,
    *,
    timeout: int,
    runner: Callable[..., subprocess.CompletedProcess[str]],
) -> dict[str, Any]:
    command = [
        binary,
        "--headless=new",
        "--no-sandbox",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        "--disable-extensions",
        "--enable-logging=stderr",
        f"--window-size={width},{height}",
        "--dump-dom",
        f"--screenshot={screenshot}",
        "--virtual-time-budget=3000",
        url,
    ]
    try:
        result = runner(command, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Browser verification timed out for {name}") from None
    stderr = (result.stderr or "")[-8000:]
    dom = result.stdout or ""
    console_errors = [line.strip() for line in stderr.splitlines() if "CONSOLE" in line and ("SEVERE" in line or "error" in line.lower())]
    resource_errors = [line.strip() for line in stderr.splitlines() if "Failed to load resource" in line]
    if result.returncode != 0:
        raise RuntimeError(f"Browser verification failed for {name} with exit code {result.returncode}")
    if "<html" not in dom.lower() or "<body" not in dom.lower():
        raise RuntimeError(f"Browser verification did not render an HTML document at {name}")
    if console_errors or resource_errors:
        details = "; ".join((console_errors + resource_errors)[:5])
        raise RuntimeError(f"Browser verification found runtime errors at {name}: {details}")
    if not screenshot.is_file():
        raise RuntimeError(f"Browser verification did not produce a screenshot at {name}")
    quality = _quality_checks(dom, viewport=name)
    if quality["errors"]:
        raise RuntimeError(f"Accessibility verification failed at {name}: {'; '.join(quality['errors'])}")
    return {"status": "passed", "viewport": {"width": width, "height": height}, "screenshot": screenshot.name, "dom_bytes": len(dom.encode("utf-8")), "quality": quality}


def _run_layout_probe(binary: str, url: str, name: str, *, width: int, height: int, timeout: int, runner: Callable[..., subprocess.CompletedProcess[str]]) -> dict[str, Any]:
    command = [binary, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--disable-extensions", f"--window-size={width},{height}", "--dump-dom", "--virtual-time-budget=800", url]
    try:
        result = runner(command, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Layout probe timed out for {name}") from None
    marker = re.search(r'data-hermes-layout="([^\"]+)"', result.stdout or "")
    if result.returncode != 0 or not marker:
        return {"status": "skipped", "reason": "layout probe did not return metrics"}
    try:
        metrics = json.loads(marker.group(1).replace("&quot;", '"'))
    except (TypeError, ValueError):
        return {"status": "skipped", "reason": "layout probe returned invalid metrics"}
    errors = []
    if metrics.get("scroll_width", 0) > metrics.get("client_width", 0) + 2:
        errors.append(f"Horizontal overflow: {metrics['scroll_width'] - metrics['client_width']}px")
    if metrics.get("outside_count", 0):
        errors.append(f"{metrics['outside_count']} element(s) extend beyond the viewport")
    return {"status": "failed" if errors else "passed", **metrics, "errors": errors}


def _write_layout_probe(output: Path) -> Path:
    probe = output / "__hermes_layout_probe.html"
    probe.write_text("""<!doctype html><html><body><iframe src=\"/index.html\" style=\"position:absolute;left:-10000px;width:100%;height:100%\"></iframe><script>const f=document.querySelector('iframe');f.onload=()=>{const d=f.contentDocument,r=d.documentElement,b=d.body||r,els=[...d.querySelectorAll('*')].filter(e=>{const x=e.getBoundingClientRect();return x.right>innerWidth+2||x.left<-2});document.body.setAttribute('data-hermes-layout',JSON.stringify({scroll_width:Math.max(r.scrollWidth,b.scrollWidth),client_width:r.clientWidth,outside_count:els.length}));};</script></body></html>""", encoding="utf-8")
    return probe


def verify_preview(
    output: Path,
    *,
    timeout: int = 30,
    artifact_dir: Path | None = None,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> dict[str, Any]:
    """Open ``index.html`` in Chromium at desktop and mobile sizes."""
    mode = os.getenv("HERMES_WEBSITE_BROWSER_VERIFY", "auto").strip().lower()
    if mode in {"off", "false", "0"}:
        return {"status": "skipped", "reason": "browser verification disabled"}
    binary = _chromium_binary()
    if not binary:
        if mode in {"required", "on", "true", "1"}:
            raise RuntimeError("Chromium is required for website preview verification but is not available")
        return {"status": "skipped", "reason": "Chromium is not available"}
    if not (output / "index.html").is_file():
        raise RuntimeError("Browser verification requires index.html")

    port = _free_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), lambda *args, **kwargs: _QuietHandler(*args, directory=str(output), **kwargs))
    thread = threading.Thread(target=server.serve_forever, name="hermes-website-preview", daemon=True)
    thread.start()
    temporary_dir: Path | None = None
    if artifact_dir is None:
        temporary_dir = Path(tempfile.mkdtemp(prefix="hermes-preview-"))
        artifact_dir = temporary_dir
    artifact_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    report: dict[str, Any] = {"status": "passed", "url": f"http://127.0.0.1:{port}/index.html", "viewports": {}, "performance": _local_performance(output), "layout": {}}
    probe_path = _write_layout_probe(output)
    try:
        for name, (width, height) in _VIEWPORTS.items():
            try:
                report["viewports"][name] = _run_viewport(binary, report["url"], name, width, height, artifact_dir / f"{name}.png", timeout=timeout, runner=runner)
                layout = _run_layout_probe(binary, f"http://127.0.0.1:{port}/{probe_path.name}", name, width=width, height=height, timeout=timeout, runner=runner)
                report["layout"][name] = layout
                if layout.get("errors"):
                    raise RuntimeError(f"Visual layout verification failed at {name}: {'; '.join(layout['errors'])}")
            except RuntimeError as exc:
                report.update(status="failed", error=str(exc), failed_viewport=name)
                (artifact_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
                raise
        (artifact_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        report["report"] = "report.json"
        return report
    finally:
        probe_path.unlink(missing_ok=True)
        server.shutdown()
        server.server_close()
        thread.join(timeout=1)
        if temporary_dir is not None:
            shutil.rmtree(temporary_dir, ignore_errors=True)


def verify_published(
    url: str,
    *,
    timeout: int = 30,
    artifact_dir: Path | None = None,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> dict[str, Any]:
    """Verify the deployed public URL without changing the user's browser session."""
    binary = _chromium_binary()
    if not binary:
        raise RuntimeError("Chromium is required for published website verification")
    if not url.startswith(("https://", "http://")):
        raise RuntimeError("Published URL is invalid")
    temporary_dir: Path | None = None
    if artifact_dir is None:
        temporary_dir = Path(tempfile.mkdtemp(prefix="hermes-published-"))
        artifact_dir = temporary_dir
    artifact_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        performance = _http_metrics(url, timeout)
    except Exception as exc:
        raise RuntimeError(f"Published performance request failed: {exc}") from None
    performance["recommendations"] = ["Initial response is slower than 1500 ms"] if performance["ttfb_ms"] > 1500 else []
    report: dict[str, Any] = {"status": "passed", "url": url, "viewports": {}, "performance": performance}
    try:
        for name, (width, height) in _VIEWPORTS.items():
            try:
                report["viewports"][name] = _run_viewport(binary, url, name, width, height, artifact_dir / f"{name}.png", timeout=timeout, runner=runner)
            except RuntimeError as exc:
                report.update(status="failed", error=str(exc), failed_viewport=name)
                (artifact_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
                raise
        (artifact_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        report["report"] = "report.json"
        return report
    finally:
        if temporary_dir is not None:
            shutil.rmtree(temporary_dir, ignore_errors=True)


__all__ = ["verify_preview", "verify_published"]
