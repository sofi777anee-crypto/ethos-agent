from pathlib import Path
import json
import sys
import threading
import time
from types import SimpleNamespace
import urllib.error

import pytest
from fastapi import FastAPI
from fastapi import Request
from fastapi.testclient import TestClient

from ethos_cli.web_routers import website_projects
from ethos_cli.web_routers import website_versions
from ethos_cli.web_routers import subscriptions
from ethos_cli.subscription_store import set_plan


def test_generation_fallback_preserves_requested_brand_and_language(monkeypatch):
    class FailingCompletions:
        def create(self, **_kwargs):
            raise TimeoutError("model timed out")

    class FailingClient:
        def __init__(self, **_kwargs):
            self.chat = SimpleNamespace(completions=FailingCompletions())

    monkeypatch.setenv("OPENAI_API_KEY", "configured")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FailingClient))
    result = website_projects._generate_site_files(
        "Create an English website for a cafe named Blue Bean with a drinks menu and warm design.",
        {},
    )

    assert result["fallback"] is True
    assert result["name"] == "Blue Bean"
    index = result["files"]["index.html"]
    assert "Blue Bean" in index
    assert "Drinks menu" in index
    assert "موقع نواة" not in index


def test_fallback_brand_name_supports_arabic_prompt():
    assert website_projects._fallback_brand_name("أنشئ موقعًا لمقهى اسمه نواة، مع قائمة مشروبات") == "نواة"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(website_projects, "get_ethos_home", lambda: tmp_path)
    monkeypatch.setattr(subscriptions, "get_process_ethos_home", lambda: tmp_path)
    set_plan(tmp_path / "users" / "local", "local", "standard", duration_days=None)
    app = FastAPI()
    app.include_router(website_projects.router)
    app.include_router(website_versions.router)

    @app.middleware("http")
    async def authenticated_test_session(request: Request, call_next):
        request.state.session = SimpleNamespace(user_id="local")
        return await call_next(request)

    return TestClient(app)


def test_projects_are_isolated_and_buildable(client):
    first = client.post("/api/website-projects", json={"name": "one", "prompt": "personal site"}).json()
    second = client.post("/api/website-projects", json={"name": "two", "prompt": "services site"}).json()
    assert first["id"] != second["id"]
    built = client.post(f"/api/website-projects/{first['id']}/build")
    assert built.status_code == 200
    assert built.json()["status"] == "Preview ready"
    preview = client.get(f"/api/website-projects/{first['id']}/preview/index.html")
    assert preview.status_code == 200
    assert "personal site" in preview.text
    assert "sandbox allow-scripts" in preview.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in preview.headers["content-security-policy"]
    assert preview.headers["referrer-policy"] == "no-referrer"
    assert preview.headers["x-content-type-options"] == "nosniff"
    assert preview.headers["cache-control"] == "no-store, max-age=0"
    assert client.get(f"/api/website-projects/{second['id']}/files/index.html").status_code == 200


def test_free_account_cannot_create_or_mutate_but_can_read_existing_project(client, tmp_path):
    project = client.post("/api/website-projects", json={"name": "existing", "prompt": "keep this site"}).json()
    project_id = project["id"]
    built = client.post(f"/api/website-projects/{project_id}/build").json()
    version = built["active_version"]
    original = client.get(f"/api/website-projects/{project_id}/files/index.html").json()["content"]

    set_plan(tmp_path / "users" / "local", "local", "free", duration_days=None)

    # Existing projects remain inspectable, including source, versions, and preview.
    assert client.get("/api/website-projects").status_code == 200
    assert client.get(f"/api/website-projects/{project_id}").status_code == 200
    assert client.get(f"/api/website-projects/{project_id}/files/index.html").status_code == 200
    assert client.get(f"/api/website-projects/{project_id}/versions").status_code == 200
    assert client.get(f"/api/website-projects/{project_id}/preview/index.html").status_code == 200

    protected = [
        ("POST", "/api/website-projects", {"prompt": "body cannot grant access", "plan": "standard"}),
        ("POST", f"/api/website-projects/{project_id}/generate", {"prompt": "new design"}),
        ("POST", f"/api/website-projects/{project_id}/agent-edit", {"message": "change it"}),
        ("PATCH", f"/api/website-projects/{project_id}/files/index.html", {"content": "tampered"}),
        ("POST", f"/api/website-projects/{project_id}/build", {}),
        ("POST", f"/api/website-projects/{project_id}/deploy", {}),
        ("POST", f"/api/website-projects/{project_id}/rollback", {"version": version}),
        ("PATCH", f"/api/website-projects/{project_id}/versions/{version}/label", {"label": "not allowed"}),
        ("POST", f"/api/website-projects/{project_id}/versions/{version}/restore", None),
        *[
            ("POST", f"/api/website-projects/{project_id}/jobs/missing-job/{action}", None)
            for action in ("pause", "cancel", "resume", "retry")
        ],
    ]
    for method, path, body in protected:
        response = client.request(method, path, json=body)
        assert response.status_code == 403, f"{method} {path}: {response.status_code} {response.text}"

    assert client.get(f"/api/website-projects/{project_id}/files/index.html").json()["content"] == original
    assert client.get(f"/api/website-projects/{project_id}").json()["status"] == "Preview ready"


def test_website_creation_requires_active_or_trialing_entitled_plan(client, tmp_path):
    home = tmp_path / "users" / "local"
    set_plan(home, "local", "standard", status="past_due", duration_days=None)
    assert client.post("/api/website-projects", json={"prompt": "inactive"}).status_code == 403

    set_plan(home, "local", "standard", status="trialing", duration_days=None)
    created = client.post("/api/website-projects", json={"prompt": "trial"})
    assert created.status_code == 200


def test_metadata_writes_are_safe_when_background_transitions_overlap(tmp_path, monkeypatch):
    monkeypatch.setattr(website_projects, "get_ethos_home", lambda: tmp_path)
    project = website_projects._project_dir("c" * 16)
    project.mkdir(parents=True)
    errors = []

    def write(index):
        try:
            website_projects._write_meta(project, {"status": "Building", "index": index})
        except Exception as exc:  # pragma: no cover - assertion reports the concrete race
            errors.append(exc)

    threads = [threading.Thread(target=write, args=(index,)) for index in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert json.loads((project / "project.json").read_text(encoding="utf-8"))["status"] == "Building"


def test_path_traversal_and_sensitive_files_are_rejected(client):
    project = client.post("/api/website-projects", json={"prompt": "safe"}).json()
    assert client.get(f"/api/website-projects/{project['id']}/files/../project.json").status_code in {400, 404}
    assert client.patch(f"/api/website-projects/{project['id']}/files/.env", json={"content": "SECRET=x"}).status_code == 400


def test_symlinked_project_files_are_rejected(client, tmp_path):
    project = client.post("/api/website-projects", json={"prompt": "safe"}).json()
    root = website_projects._root() / project["id"] / "source"
    outside = tmp_path / "outside.txt"
    outside.write_text("not part of the site", encoding="utf-8")
    (root / "linked.txt").symlink_to(outside)
    with pytest.raises(RuntimeError, match="Symlinked website files"):
        website_projects._reject_source_symlinks(root)


def test_generated_files_accept_common_web_text_assets():
    files = website_projects._validate_generated_files([
        {"path": "index.html", "content": "<main />"},
        {"path": "src/App.vue", "content": "<template />"},
        {"path": "src/main.mjs", "content": "export {};"},
        {"path": "public/manifest.webmanifest", "content": "{}"},
        {"path": "public/robots.txt", "content": "User-agent: *"},
    ])
    assert set(files) == {"index.html", "src/App.vue", "src/main.mjs", "public/manifest.webmanifest", "public/robots.txt"}


def test_preview_verification_rejects_missing_local_asset(tmp_path):
    (tmp_path / "index.html").write_text('<link rel="stylesheet" href="missing.css"><h1>Ready</h1>', encoding="utf-8")
    with pytest.raises(RuntimeError, match="asset is missing"):
        website_projects._verify_preview_output(tmp_path)


def test_preview_verification_accepts_existing_local_assets(tmp_path):
    (tmp_path / "index.html").write_text('<link rel="stylesheet" href="style.css"><script src="app.js"></script>', encoding="utf-8")
    (tmp_path / "style.css").write_text("body { color: black; }", encoding="utf-8")
    (tmp_path / "app.js").write_text("console.log('ready')", encoding="utf-8")
    website_projects._verify_preview_output(tmp_path)


def test_project_manifest_describes_multifile_node_projects():
    manifest = website_projects._infer_project_manifest({
        "package.json": '{"scripts":{"build":"vite build"}}',
        "src/main.tsx": "export {};",
        "src/App.tsx": "export {};",
        "public/robots.txt": "User-agent: *",
    })
    assert manifest == {
        "project_type": "node",
        "entry_file": "src/App.tsx",
        "build_command": "npm run build",
        "output_directory": ".",
        "file_count": 4,
    }


def test_current_source_excludes_previous_dist_output(tmp_path):
    source = tmp_path / "source"
    (source / "dist").mkdir(parents=True)
    (source / "index.html").write_text("<main />", encoding="utf-8")
    (source / "dist" / "index.html").write_text("<old />", encoding="utf-8")
    assert website_projects._current_source(tmp_path) == {"index.html": "<main />"}


def test_rollback_switches_preview_to_requested_version(client):
    project = client.post("/api/website-projects", json={"prompt": "versioned site"}).json()
    project_id = project["id"]
    client.patch(f"/api/website-projects/{project_id}/files/index.html", json={"content": "<h1>version one</h1>"})
    first = client.post(f"/api/website-projects/{project_id}/build").json()
    first_version = first["active_version"]
    client.patch(f"/api/website-projects/{project_id}/files/index.html", json={"content": "<h1>version two</h1>"})
    second = client.post(f"/api/website-projects/{project_id}/build").json()
    assert second["active_version"] != first_version
    assert "version two" in client.get(f"/api/website-projects/{project_id}/preview/index.html").text

    rolled_back = client.post(f"/api/website-projects/{project_id}/rollback", json={"version": first_version})
    assert rolled_back.status_code == 200
    assert rolled_back.json()["active_version"] == first_version
    assert "version one" in client.get(f"/api/website-projects/{project_id}/preview/index.html").text


def test_version_details_diff_label_and_restore(client):
    project = client.post("/api/website-projects", json={"prompt": "version tools"}).json()
    project_id = project["id"]
    client.patch(f"/api/website-projects/{project_id}/files/index.html", json={"content": "<h1>one</h1>"})
    first = client.post(f"/api/website-projects/{project_id}/build", json={"version_label": "Initial"}).json()
    client.patch(f"/api/website-projects/{project_id}/files/index.html", json={"content": "<h1>two</h1>"})
    second = client.post(f"/api/website-projects/{project_id}/build", json={"version_label": "Updated"}).json()
    versions = client.get(f"/api/website-projects/{project_id}/versions").json()
    assert [item["label"] for item in versions["versions"][-2:]] == ["Initial", "Updated"]
    diff = client.get(f"/api/website-projects/{project_id}/versions/diff", params={"from_version": first["active_version"], "to_version": second["active_version"]}).json()
    assert "index.html" in diff["changed_files"]
    labeled = client.patch(f"/api/website-projects/{project_id}/versions/{first['active_version']}/label", json={"label": "Stable"})
    assert labeled.status_code == 200
    restored = client.post(f"/api/website-projects/{project_id}/versions/{first['active_version']}/restore")
    assert restored.status_code == 200
    assert "one" in client.get(f"/api/website-projects/{project_id}/files/index.html").json()["content"]


def test_version_snapshot_keeps_source_files_when_build_output_exists(tmp_path):
    source = tmp_path / "source"
    dist = source / "dist"
    source.mkdir()
    dist.mkdir()
    (source / "index.html").write_text("<script type=module src=\"/assets/app.js\"></script>", encoding="utf-8")
    (source / "src").mkdir()
    (source / "src" / "App.tsx").write_text("export default function App() {}", encoding="utf-8")
    (dist / "index.html").write_text("<h1>built</h1>", encoding="utf-8")
    (dist / "assets").mkdir()
    (dist / "assets" / "app.js").write_text("console.log('built')", encoding="utf-8")

    snapshot = tmp_path / "versions" / "v1"
    website_projects._copy_version_snapshot(source, dist, snapshot)

    assert (snapshot / "src" / "App.tsx").exists()
    assert (snapshot / "assets" / "app.js").exists()
    assert (snapshot / "index.html").read_text(encoding="utf-8") == "<h1>built</h1>"


def test_agent_generates_and_edits_project_files(client, monkeypatch):
    project = client.post("/api/website-projects", json={"prompt": "coffee shop"}).json()
    calls = []

    def fake_generate(prompt, existing):
        calls.append((prompt, existing))
        return {"name": "Coffee Atelier", "summary": "A warm coffee landing page", "files": {"index.html": "<main><h1>Coffee Atelier</h1></main>", "style.css": ":root{--accent:#b45309}"}}

    def fake_run_task(project_path, prompt, _ethos_generator, *, existing=None, cancel_event=None, on_event=None):
        source = website_projects._current_source(project_path) if existing is None else existing
        return "opencode", fake_generate(prompt, source)

    monkeypatch.setattr(website_projects, "run_task", fake_run_task)
    generated = client.post(f"/api/website-projects/{project['id']}/generate", json={"prompt": "create an editorial coffee site"})
    assert generated.status_code == 200
    assert generated.json()["name"] == "Coffee Atelier"
    edited = client.post(f"/api/website-projects/{project['id']}/agent-edit", json={"message": "make it more premium"})
    assert edited.status_code == 200
    assert len(calls) == 2
    assert "index.html" in calls[1][1]


def test_agent_generation_failure_preserves_existing_versions(client, monkeypatch):
    project = client.post("/api/website-projects", json={"prompt": "stable site"}).json()
    client.post(f"/api/website-projects/{project['id']}/build")
    monkeypatch.setattr(website_projects, "run_task", lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("Website generation failed")))
    response = client.post(f"/api/website-projects/{project['id']}/generate", json={"prompt": "break it"})
    assert response.status_code == 503
    state = client.get(f"/api/website-projects/{project['id']}").json()
    assert state["status"] == "Failed"
    assert state["versions"]
    assert "Website generation failed" in state["last_error"]


def test_publish_keeps_previous_state_when_provider_is_unconfigured(client):
    project = client.post("/api/website-projects", json={"prompt": "safe"}).json()
    client.post(f"/api/website-projects/{project['id']}/build")
    response = client.post(f"/api/website-projects/{project['id']}/deploy")
    assert response.status_code == 503
    state = client.get(f"/api/website-projects/{project['id']}").json()
    assert state["status"] == "Failed"
    assert state["published_url"] is None
    assert state["versions"]


def test_publish_success_returns_public_url_without_storing_token(client, monkeypatch):
    project = client.post("/api/website-projects", json={"prompt": "public site"}).json()
    client.post(f"/api/website-projects/{project['id']}/build")
    secret = "not-written-anywhere"

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps({"id": "dpl_test", "readyState": "READY", "url": "demo.example.test"}).encode()

    captured = []
    monkeypatch.setenv("STATIC_DEPLOYMENT_TOKEN", secret)
    monkeypatch.setattr(website_projects, "verify_published", lambda *_args, **_kwargs: {"status": "passed", "viewports": {}})
    monkeypatch.setattr(website_projects.urllib.request, "urlopen", lambda request, timeout: captured.append(request) or Response())
    response = client.post(f"/api/website-projects/{project['id']}/deploy")
    assert response.status_code == 200
    assert response.json()["published_url"] == "https://demo.example.test"
    assert secret not in json.dumps(response.json())
    assert secret not in (Path(website_projects._root()) / project["id"] / "project.json").read_text()
    assert captured and captured[0].headers.get("Authorization") == f"Bearer {secret}"


def test_publish_auth_failure_is_generic_and_preserves_versions(client, monkeypatch):
    project = client.post("/api/website-projects", json={"prompt": "protected site"}).json()
    client.post(f"/api/website-projects/{project['id']}/build")
    secret = "do-not-leak"
    monkeypatch.setenv("STATIC_DEPLOYMENT_TOKEN", secret)

    def unauthorized(_request, timeout):
        raise urllib.error.HTTPError("https://deployment.invalid", 401, "unauthorized", {}, None)

    monkeypatch.setattr(website_projects.urllib.request, "urlopen", unauthorized)
    response = client.post(f"/api/website-projects/{project['id']}/deploy")
    assert response.status_code == 503
    assert secret not in response.text
    state = client.get(f"/api/website-projects/{project['id']}").json()
    assert state["versions"]
    assert state["published_url"] is None


def test_interrupted_background_job_is_marked_retryable_after_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(website_projects, "get_ethos_home", lambda: tmp_path)
    project = tmp_path / "website-projects" / ("a" * 16)
    project.mkdir(parents=True)
    (project / "project.json").write_text(
        json.dumps({"status": "Generating", "job_id": "stale-job", "versions": []}),
        encoding="utf-8",
    )

    root = website_projects._root()
    recovered = json.loads((root / ("a" * 16) / "project.json").read_text(encoding="utf-8"))
    assert recovered["status"] == "Failed"
    assert recovered["job_id"] is None
    assert "retry" in recovered["last_error"].lower()


def test_interrupted_build_job_is_resumed_after_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(website_projects, "get_ethos_home", lambda: tmp_path)
    project_id = "b" * 16
    project = tmp_path / "website-projects" / project_id
    (project / "source").mkdir(parents=True)
    (project / "versions").mkdir()
    (project / "source" / "index.html").write_text("<h1>recovered</h1>", encoding="utf-8")
    (project / "project.json").write_text(json.dumps({
        "id": project_id, "owner_id": "local", "status": "Building", "job_id": "stale-build",
        "job_kind": "build", "job_instruction": "", "versions": [], "active_version": None,
    }), encoding="utf-8")

    website_projects._root()
    for _ in range(200):
        state = json.loads((project / "project.json").read_text(encoding="utf-8"))
        if state.get("status") != "Building":
            break
        time.sleep(0.01)
    state = json.loads((project / "project.json").read_text(encoding="utf-8"))
    assert state["status"] == "Preview ready"
    assert state["versions"]
    assert (project / "versions" / state["active_version"] / "index.html").exists()


def test_completed_background_build_clears_transient_job_id(client):
    project = client.post("/api/website-projects", json={"prompt": "background site"}).json()
    client.post(f"/api/website-projects/{project['id']}/build", json={"background": True})
    for _ in range(500):
        current = client.get(f"/api/website-projects/{project['id']}").json()
        if current["status"] != "Building":
            break
        time.sleep(0.01)
    assert current["status"] == "Preview ready"
    assert current["job_id"] is None
    assert current["job_status"] is None


def test_running_job_can_be_cancelled(client):
    project = client.post("/api/website-projects", json={"prompt": "cancel me"}).json()
    started = threading.Event()

    def callback(cancel_event):
        started.set()
        while not cancel_event.is_set():
            time.sleep(0.01)

    job = website_projects.website_job_queue.enqueue(project["id"], "local", "generate", callback)
    metadata_path = website_projects._root() / project["id"] / "project.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata.update(job_id=job.id, status="Generating")
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    assert started.wait(1)
    response = client.post(f"/api/website-projects/{project['id']}/jobs/{job.id}/cancel")
    assert response.status_code == 200
    assert response.json()["status"] == "Failed"
    assert response.json()["job_id"] is None


def test_job_events_are_persisted_and_exposed(client):
    project = client.post("/api/website-projects", json={"prompt": "events"}).json()
    job = website_projects.website_job_queue.enqueue(project["id"], "local", "build", lambda _event: None)
    website_projects.website_job_queue.wait(job, timeout=2)
    response = client.get(f"/api/website-projects/{project['id']}/jobs/{job.id}/events")
    assert response.status_code == 200
    event_types = [event["event_type"] for event in response.json()["events"]]
    assert event_types[0] == "queued"
    assert "started" in event_types
    assert "succeeded" in event_types


def test_interrupted_job_claim_is_atomic(tmp_path, monkeypatch):
    from ethos_cli import config

    monkeypatch.setattr(config, "get_ethos_home", lambda: tmp_path)
    released = threading.Event()
    started = threading.Event()

    def callback(cancel_event):
        started.set()
        while not released.is_set() and not cancel_event.is_set():
            time.sleep(0.01)

    job = website_projects.website_job_queue.enqueue("claim-project", "local", "build", callback)
    assert started.wait(1)
    assert website_projects.website_job_queue.claim_interrupted(job.id) is True
    assert website_projects.website_job_queue.claim_interrupted(job.id) is False
    released.set()
    website_projects.website_job_queue.cancel(job.id)


def test_verification_report_and_asset_are_read_from_latest_attempt(client):
    project = client.post("/api/website-projects", json={"prompt": "report"}).json()
    version = "1-test"
    root = website_projects._root() / project["id"]
    attempt = root / "versions" / version / "verification" / "attempt-1"
    attempt.mkdir(parents=True)
    (attempt / "desktop.png").write_bytes(b"png")
    (attempt / "report.json").write_text(json.dumps({"status": "passed", "viewports": {"desktop": {"status": "passed"}}}), encoding="utf-8")
    metadata_path = root / "project.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata.update(versions=[version], active_version=version)
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    assert client.get(f"/api/website-projects/{project['id']}/versions/{version}/verification/report").json()["status"] == "passed"
    asset = client.get(f"/api/website-projects/{project['id']}/versions/{version}/verification/desktop.png")
    assert asset.status_code == 200
    assert asset.content == b"png"


def test_verification_comparison_detects_performance_regression():
    base = {"status": "passed", "performance": {"ttfb_ms": 100, "total_asset_bytes": 1000}, "viewports": {}}
    current = {"status": "passed", "performance": {"ttfb_ms": 180, "total_asset_bytes": 1100}, "viewports": {}}
    comparison = website_projects._compare_verification_reports(base, current)
    assert comparison["status"] == "regressed"
    assert any("ttfb_ms" in issue for issue in comparison["issues"])


def test_project_summary_exposes_last_good_version_after_build(client):
    project = client.post("/api/website-projects", json={"prompt": "baseline"}).json()
    built = client.post(f"/api/website-projects/{project['id']}/build")
    assert built.status_code == 200
    assert built.json()["last_good_version"] == built.json()["active_version"]


def test_published_rollback_redeploys_requested_version(client, monkeypatch):
    project = client.post("/api/website-projects", json={"prompt": "rollback"}).json()
    root = website_projects._root() / project["id"]
    for version in ("v1", "v2"):
        snapshot = root / "versions" / version
        snapshot.mkdir(parents=True)
        (snapshot / "index.html").write_text(f"<html><body><h1>{version}</h1></body></html>", encoding="utf-8")
    metadata_path = root / "project.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata.update(versions=["v1", "v2"], active_version="v2", published_url="https://old.example.test")
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    deployed = {}

    class Provider:
        def deploy(self, _project, _project_id, version=None):
            deployed["version"] = version
            return website_projects.DeploymentResult("https://rolled.example.test", "dpl-rollback")

    monkeypatch.setattr(website_projects, "StaticDeploymentProvider", Provider)
    monkeypatch.setattr(website_projects, "verify_published", lambda *_args, **_kwargs: {"status": "passed", "viewports": {}})
    response = client.post(f"/api/website-projects/{project['id']}/rollback", json={"version": "v1"})
    assert response.status_code == 200
    assert deployed["version"] == "v1"
    assert response.json()["active_version"] == "v1"
    assert response.json()["published_url"] == "https://rolled.example.test"
