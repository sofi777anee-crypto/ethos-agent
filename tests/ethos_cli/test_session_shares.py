"""Session share settings: store, owner routes, and the anonymous public read."""

from __future__ import annotations

import json

import pytest
from starlette.testclient import TestClient

from ethos_cli import session_shares as store


@pytest.fixture
def home(tmp_path, monkeypatch):
    process_home = tmp_path / "process"
    process_home.mkdir()
    monkeypatch.setenv("ETHOS_HOME", str(process_home))
    return process_home


def _make_session(owner_home, session_id="20260101_000000_abc123", title="Trip plan"):
    from ethos_constants import reset_ethos_home_override, set_ethos_home_override
    from persistence.ethos_state import SessionDB

    owner_home.mkdir(parents=True, exist_ok=True)
    token = set_ethos_home_override(str(owner_home))
    try:
        db = SessionDB(db_path=owner_home / "state.db")
        try:
            db.create_session(session_id, source="web-bubbles")
            db.set_session_title(session_id, title)
            db.append_message(session_id, role="user", content="hello there")
            db.append_message(session_id, role="assistant", content="hi, how can I help")
            db.append_message(session_id, role="tool", content="internal tool output")
        finally:
            db.close()
    finally:
        reset_ethos_home_override(token)
    return session_id


def test_store_visibility_and_token_rotation(home):
    sid = "s1"
    rec = store.set_visibility(sid, "private", None, str(home))
    assert rec["visibility"] == "private" and "token" not in rec or not rec.get("token")

    pub = store.set_visibility(sid, "public", None, str(home))
    assert pub["visibility"] == "public" and pub["token"]
    # Staying public keeps the link.
    again = store.set_visibility(sid, "public", None, str(home))
    assert again["token"] == pub["token"]
    # Going private then public again mints a new link.
    store.set_visibility(sid, "private", None, str(home))
    third = store.set_visibility(sid, "public", None, str(home))
    assert third["token"] != pub["token"]


def test_find_public_by_token(home):
    store.set_visibility("s1", "public", None, str(home))
    token = store.get_share("s1")["token"]
    found = store.find_public_by_token(token)
    assert found and found["session_id"] == "s1"
    assert store.find_public_by_token("wrong") is None
    assert store.find_public_by_token("") is None
    store.set_visibility("s1", "private", None, str(home))
    assert store.find_public_by_token(token) is None


def test_collaborators_validated_and_deduped(home):
    store.add_collaborator("s1", "  Ann@Example.com ", None, str(home))
    rec = store.add_collaborator("s1", "ann@example.com", None, str(home))
    assert [c["email"] for c in rec["collaborators"]] == ["ann@example.com"]
    with pytest.raises(ValueError):
        store.add_collaborator("s1", "not-an-email", None, str(home))


def test_corrupt_store_is_treated_as_empty(home):
    (home / "session_shares.json").write_text("{not json", encoding="utf-8")
    assert store.get_share("s1") is None


def test_owner_routes(home):
    from ethos_cli import web_server

    sid = _make_session(home)
    client = TestClient(web_server.app, headers={"X-Ethos-Session-Token": web_server._SESSION_TOKEN})

    r = client.get(f"/api/sessions/{sid}/share")
    assert r.status_code == 200 and r.json()["visibility"] == "private"

    r = client.put(f"/api/sessions/{sid}/share", json={"visibility": "public"})
    assert r.status_code == 200
    body = r.json()
    assert body["visibility"] == "public" and body["token"] and body["path"] == f"/share/{body['token']}"

    r = client.post(f"/api/sessions/{sid}/share/collaborators", json={"email": "bad"})
    assert r.status_code == 400

    r = client.post(f"/api/sessions/{sid}/share/collaborators", json={"email": "ann@example.com"})
    assert r.status_code == 200
    assert [c["email"] for c in r.json()["collaborators"]] == ["ann@example.com"]

    r = client.get("/api/sessions/does-not-exist/share")
    assert r.status_code == 404

    r = client.put(f"/api/sessions/{sid}/share", json={"visibility": "secret"})
    assert r.status_code == 422


def test_public_read_uses_owner_home_and_filters_roles(home, tmp_path):
    from ethos_cli import web_server

    owner_home = home / "users" / "alice"
    sid = _make_session(owner_home)
    store.set_visibility(sid, "public", None, str(owner_home))
    token = store.get_share(sid)["token"]

    client = TestClient(web_server.app)  # no login: the token is the credential
    r = client.get(f"/api/public/shares/{token}")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["title"] == "Trip plan"
    assert [m["role"] for m in data["messages"]] == ["user", "assistant"]
    assert data["messages"][0]["content"] == "hello there"
    assert "internal tool output" not in json.dumps(data)

    assert client.get("/api/public/shares/nope").status_code == 404

    store.set_visibility(sid, "private", None, str(owner_home))
    assert client.get(f"/api/public/shares/{token}").status_code == 404


def test_public_read_does_not_leak_private_session_data(home):
    from ethos_cli import web_server

    owner_home = home / "users" / "alice"
    sid = _make_session(owner_home)
    store.set_visibility(sid, "public", None, str(owner_home))
    token = store.get_share(sid)["token"]
    # Pretend the record points at a home where the session does not exist.
    data = store._load()
    data[sid]["home"] = str(home / "users" / "nobody")
    store._save(data)

    client = TestClient(web_server.app)
    assert client.get(f"/api/public/shares/{token}").status_code == 404
