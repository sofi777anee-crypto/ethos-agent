from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hermes_cli.web_routers import website_projects


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(website_projects, "get_hermes_home", lambda: tmp_path)
    app = FastAPI()
    app.include_router(website_projects.router)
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
    assert client.get(f"/api/website-projects/{second['id']}/files/index.html").status_code == 200


def test_path_traversal_and_sensitive_files_are_rejected(client):
    project = client.post("/api/website-projects", json={"prompt": "safe"}).json()
    assert client.get(f"/api/website-projects/{project['id']}/files/../project.json").status_code in {400, 404}
    assert client.patch(f"/api/website-projects/{project['id']}/files/.env", json={"content": "SECRET=x"}).status_code == 400


def test_publish_keeps_previous_state_when_provider_is_unconfigured(client):
    project = client.post("/api/website-projects", json={"prompt": "safe"}).json()
    client.post(f"/api/website-projects/{project['id']}/build")
    response = client.post(f"/api/website-projects/{project['id']}/deploy")
    assert response.status_code == 503
    state = client.get(f"/api/website-projects/{project['id']}").json()
    assert state["status"] == "Failed"
    assert state["published_url"] is None
    assert state["versions"]
