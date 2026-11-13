"""Tests for the dashboard-managed file browser API."""

import asyncio
import io
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.datastructures import UploadFile
from starlette.testclient import TestClient

from ethos_cli import web_server
import ethos_cli.web_routers.files as _rt_files


def _client_with_app_state():
    prev_auth_required = getattr(web_server.app.state, "auth_required", None)
    prev_bound_host = getattr(web_server.app.state, "bound_host", None)
    web_server.app.state.auth_required = False
    web_server.app.state.bound_host = None

    client = TestClient(web_server.app)
    client.headers[web_server._SESSION_HEADER_NAME] = web_server._SESSION_TOKEN
    return client, prev_auth_required, prev_bound_host


def _restore_app_state(prev_auth_required, prev_bound_host):
    if prev_auth_required is None:
        delattr(web_server.app.state, "auth_required")
    else:
        web_server.app.state.auth_required = prev_auth_required
    if prev_bound_host is None:
        if hasattr(web_server.app.state, "bound_host"):
            delattr(web_server.app.state, "bound_host")
    else:
        web_server.app.state.bound_host = prev_bound_host


def _close_client(client):
    close = getattr(client, "close", None)
    if close is not None:
        close()


@pytest.fixture
def forced_files_client(monkeypatch, tmp_path):
    root = tmp_path / "data"
    monkeypatch.setenv("ETHOS_DASHBOARD_FILES_ROOT", str(root))

    client, prev_auth_required, prev_bound_host = _client_with_app_state()
    try:
        yield client, root
    finally:
        _close_client(client)
        _restore_app_state(prev_auth_required, prev_bound_host)


@pytest.fixture
def local_files_client(monkeypatch, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.delenv("ETHOS_DASHBOARD_FILES_ROOT", raising=False)
    monkeypatch.delenv("ETHOS_HOME", raising=False)
    monkeypatch.setenv("HOME", str(home))

    client, prev_auth_required, prev_bound_host = _client_with_app_state()
    try:
        yield client, home
    finally:
        _close_client(client)
        _restore_app_state(prev_auth_required, prev_bound_host)














def _seed_file(client, root, name="out/hello.txt"):
    file_path = root / name
    created = client.post(
        "/api/files/upload",
        json={"path": str(file_path), "data_url": "data:text/plain;base64,aGVsbG8="},
    )
    assert created.status_code == 200
    return file_path




def test_download_authenticates_via_query_token(forced_files_client):
    client, root = forced_files_client
    file_path = _seed_file(client, root, name="out/demo.mp4")
    active_content = _seed_file(client, root, name="out/page.html")

    # Drop the session header so only the ?token= query param authenticates —
    # mirrors a browser/shell-opened download that can't set the session header.
    del client.headers[web_server._SESSION_HEADER_NAME]

    ok = client.get(
        "/api/files/download",
        params={"path": str(file_path), "token": web_server._SESSION_TOKEN},
    )
    assert ok.status_code == 200
    assert ok.content == b"hello"
    assert ok.headers["content-disposition"].startswith("attachment;")

    playback = client.get(
        "/api/files/download",
        params={"path": str(file_path), "token": web_server._SESSION_TOKEN},
        headers={"Sec-Fetch-Dest": "video", "Range": "bytes=1-3"},
    )
    assert playback.status_code == 206
    assert playback.content == b"ell"
    assert playback.headers["content-disposition"].startswith("inline;")
    assert playback.headers["x-content-type-options"] == "nosniff"

    rejected = client.get(
        "/api/files/download",
        params={"path": str(active_content), "token": web_server._SESSION_TOKEN},
        headers={"Sec-Fetch-Dest": "video"},
    )
    assert rejected.status_code == 415

    assert client.get(
        "/api/files/download", params={"path": str(file_path), "token": "nope"}
    ).status_code == 401
    assert client.get(
        "/api/files/download", params={"path": str(file_path)}
    ).status_code == 401


def test_preview_is_inline_and_download_remains_attachment(forced_files_client):
    client, root = forced_files_client
    file_path = _seed_file(client, root, name="out/report.pdf")

    preview = client.get("/api/files/preview", params={"path": str(file_path)})
    assert preview.status_code == 200
    assert preview.content == b"hello"
    assert preview.headers["content-type"] == "application/pdf"
    assert preview.headers["content-disposition"].startswith("inline;")

    download = client.get("/api/files/download", params={"path": str(file_path)})
    assert download.status_code == 200
    assert download.headers["content-disposition"].startswith("attachment;")


def test_file_metadata_returns_safe_display_fields_and_rejects_sensitive_paths(forced_files_client):
    client, root = forced_files_client
    file_path = root / "out" / "random.txt"
    file_path.parent.mkdir(parents=True)
    file_path.write_bytes(b"hello file")

    response = client.get("/api/files/metadata", params={"path": str(file_path)})
    assert response.status_code == 200
    assert response.json()["name"] == "random.txt"
    assert response.json()["path"] == str(file_path)
    assert response.json()["size"] == len(b"hello file")
    assert response.json()["mime_type"] == "text/plain"

    secret = root / "out" / ".env"
    secret.write_text("API_KEY=secret", encoding="utf-8")
    assert client.get("/api/files/metadata", params={"path": str(secret)}).status_code == 403

    del client.headers[web_server._SESSION_HEADER_NAME]
    assert client.get("/api/files/metadata", params={"path": str(file_path)}).status_code == 401


def test_text_preview_is_bounded_and_rejects_binary_files(forced_files_client):
    client, root = forced_files_client
    text_file = root / "out" / "random.txt"
    text_file.parent.mkdir(parents=True)
    text_file.write_text("سطر أول\nسطر ثانٍ", encoding="utf-8")
    response = client.get("/api/files/text-preview", params={"path": str(text_file)})
    assert response.status_code == 200
    assert response.json()["text"] == "سطر أول\nسطر ثانٍ"
    assert response.json()["truncated"] is False

    large_text = root / "out" / "large.txt"
    large_text.write_bytes(b"a" * (512 * 1024 + 10))
    bounded = client.get("/api/files/text-preview", params={"path": str(large_text)})
    assert bounded.status_code == 200
    assert len(bounded.json()["text"]) == 512 * 1024
    assert bounded.json()["size"] == 512 * 1024 + 10
    assert bounded.json()["truncated"] is True

    binary_file = root / "out" / "document.pdf"
    binary_file.write_bytes(b"%PDF-1.7\x00binary")
    assert client.get(
        "/api/files/text-preview", params={"path": str(binary_file)}
    ).status_code == 415


def test_preview_resolves_agent_visible_image_cache_alias(local_files_client):
    client, home = local_files_client
    image_path = home / ".ethos" / "cache" / "images" / "sunset.png"
    image_path.parent.mkdir(parents=True)
    image_path.write_bytes(b"png")

    response = client.get(
        "/api/files/preview",
        params={"path": "/home/remote/.ethos/cache/images/sunset.png"},
    )
    assert response.status_code == 200
    assert response.content == b"png"
    assert response.headers["content-type"] == "image/png"
    assert response.headers["content-disposition"].startswith("inline;")


def test_preview_resolves_workspace_relative_artifact(local_files_client, monkeypatch, tmp_path):
    client, _home = local_files_client
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    image_path = workspace / "sunset.png"
    image_path.write_bytes(b"workspace-png")
    monkeypatch.chdir(tmp_path)

    response = client.get("/api/files/preview", params={"path": "workspace/sunset.png"})
    assert response.status_code == 200
    assert response.content == b"workspace-png"
    assert response.headers["content-type"] == "image/png"


@pytest.mark.parametrize(
    ("relative_path", "content", "mime"),
    [
        ("outputs/report.pdf", b"pdf", "application/pdf"),
        ("artifacts/data.csv", b"a,b\n1,2\n", "text/csv"),
        ("downloads/archive.zip", b"PK\x03\x04", "application/zip"),
    ],
)
def test_preview_resolves_non_image_artifact_types(local_files_client, monkeypatch, tmp_path, relative_path, content, mime):
    client, _home = local_files_client
    target = tmp_path / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    monkeypatch.chdir(tmp_path)

    response = client.get("/api/files/preview", params={"path": "/remote/container/" + relative_path})
    assert response.status_code == 200
    assert response.content == content
    assert response.headers["content-type"].split(";")[0] == mime


def test_preview_rejects_ambiguous_bare_artifact_name(local_files_client, monkeypatch, tmp_path):
    client, _home = local_files_client
    for root in ("outputs", "artifacts"):
        target = tmp_path / root / "same.pdf"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(root.encode())
    monkeypatch.chdir(tmp_path)

    assert client.get("/api/files/preview", params={"path": "same.pdf"}).status_code == 400
    assert client.get("/api/files/preview", params={"path": "../same.pdf"}).status_code == 400


def test_stream_requires_header_auth_and_supports_ranges(forced_files_client):
    client, root = forced_files_client
    file_path = _seed_file(client, root, name="out/demo.mp4")

    # Electron's main-process proxy supplies the connection credential as a
    # header. Unlike browser-visible download links, the stream endpoint must
    # not accept credentials in its URL.
    params = {"path": str(file_path)}

    full = client.get("/api/files/stream", params=params)
    assert full.status_code == 200
    assert full.content == b"hello"
    assert full.headers["content-type"] == "video/mp4"
    assert full.headers["content-disposition"].startswith("inline;")
    assert full.headers["accept-ranges"] == "bytes"
    assert full.headers["x-content-type-options"] == "nosniff"

    partial = client.get(
        "/api/files/stream",
        params=params,
        headers={"Range": "bytes=1-3"},
    )
    assert partial.status_code == 206
    assert partial.content == b"ell"
    assert partial.headers["content-range"] == "bytes 1-3/5"
    assert partial.headers["content-disposition"].startswith("inline;")
    assert partial.headers["x-content-type-options"] == "nosniff"

    head = client.head("/api/files/stream", params=params)
    assert head.status_code == 200
    assert head.content == b""
    assert head.headers["content-length"] == "5"
    assert head.headers["x-content-type-options"] == "nosniff"

    del client.headers[web_server._SESSION_HEADER_NAME]
    assert client.get(
        "/api/files/stream",
        params={"path": str(file_path), "token": web_server._SESSION_TOKEN},
    ).status_code == 401
    assert client.get("/api/files/stream", params=params).status_code == 401


def test_stream_rejects_non_media_active_content(forced_files_client):
    client, root = forced_files_client

    for name in ("out/page.html", "out/image.svg"):
        file_path = _seed_file(client, root, name=name)
        response = client.get("/api/files/stream", params={"path": str(file_path)})
        assert response.status_code == 415
        assert response.json()["detail"] == "Unsupported media type"


def test_query_token_does_not_authenticate_other_endpoints(forced_files_client):
    client, root = forced_files_client
    file_path = _seed_file(client, root)

    del client.headers[web_server._SESSION_HEADER_NAME]

    # The query-token escape hatch is scoped to downloads only; it must not
    # unlock the rest of the API surface.
    leaked = client.get(
        "/api/files/read",
        params={"path": str(file_path), "token": web_server._SESSION_TOKEN},
    )
    assert leaked.status_code == 401




# ---------------------------------------------------------------------------
# Streaming multipart upload (/api/files/upload-stream) — NS-501
# ---------------------------------------------------------------------------








def test_stream_upload_cleans_temp_on_cancellation(forced_files_client):
    """A client disconnect mid-stream (asyncio.CancelledError) must not leak a temp file.

    CancelledError is a BaseException, not an Exception, so it bypasses the
    endpoint's ``except`` clauses entirely. The cleanup therefore lives in a
    ``finally`` keyed on a success flag — without it, every aborted large
    upload (the exact NS-501 scenario) would orphan a partial ``.upload`` temp
    file in the target directory. We invoke the endpoint coroutine directly so
    the BaseException propagates instead of being swallowed by the test client.
    """
    import asyncio

    _client, root = forced_files_client
    target = root / "out" / "aborted.bin"
    target.parent.mkdir(parents=True, exist_ok=True)

    class _AbortingUpload:
        """UploadFile stand-in that yields one chunk then aborts like a dropped client."""

        filename = "aborted.bin"

        def __init__(self):
            self._calls = 0

        async def read(self, _size):
            self._calls += 1
            if self._calls == 1:
                return b"partial chunk before the client vanished"
            raise asyncio.CancelledError()

        async def close(self):
            return None

    request = SimpleNamespace()

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(
            _rt_files.upload_managed_file_stream(
                request=request,
                file=_AbortingUpload(),
                path=str(target),
                overwrite=True,
            )
        )

    # No partial data was promoted into place ...
    assert not target.exists()
    # ... and no .upload temp file was left behind.
    leftovers = [p.name for p in target.parent.iterdir() if ".upload" in p.name]
    assert leftovers == [], f"temp upload files leaked on cancellation: {leftovers}"


def test_sensitive_env_files_hidden_from_listing(forced_files_client):
    """Regression test for #57505: .env files must not appear in directory listings."""
    client, root = forced_files_client

    # Create a regular file and .env variants including shorthand suffixes.
    root.mkdir(parents=True, exist_ok=True)
    regular = root / "config.txt"
    regular.write_text("safe content")
    env_file = root / ".env"
    env_file.write_text("SECRET_KEY=abc123")
    env_local = root / ".env.local"
    env_local.write_text("LOCAL_SECRET=def456")
    env_prod = root / ".env.prod"
    env_prod.write_text("PROD_SECRET=ghi789")

    listing = client.get("/api/files", params={"path": str(root)})
    assert listing.status_code == 200
    names = [e["name"] for e in listing.json()["entries"]]
    assert "config.txt" in names
    assert ".env" not in names
    assert ".env.local" not in names
    assert ".env.prod" not in names












def test_other_credential_store_basenames_blocked(forced_files_client):
    """Regression: the managed-files guard must cover the same credential
    basenames as gateway.platforms.base._ROOT_CREDENTIAL_FILES and
    agent.file_safety.get_read_block_error, not just .env — an operator can
    point the managed root at ETHOS_HOME itself (#57505), which contains
    all of these live secret stores."""
    client, root = forced_files_client
    root.mkdir(parents=True, exist_ok=True)

    for name in (
        "auth.json",
        "auth.lock",
        "credentials",
        "config.yaml",
        ".anthropic_oauth.json",
        "google_token.json",
        "google_oauth_pending.json",
        "google_oauth.json",
        "webhook_subscriptions.json",
        "bws_cache.json",
        "bws_cache.enc.json",
    ):
        p = root / name
        p.write_text("SECRET=abc123")
        assert client.get("/api/files/read", params={"path": str(p)}).status_code == 403, name
        assert client.get("/api/files/download", params={"path": str(p)}).status_code == 403, name
        assert client.get("/api/files/stream", params={"path": str(p)}).status_code == 403, name

    listing = client.get("/api/files", params={"path": str(root)})
    names = [e["name"] for e in listing.json()["entries"]]
    assert names == []




def test_credential_dir_trees_blocked_on_subdir_descent(forced_files_client):
    """Regression: mcp-tokens/ (live MCP OAuth tokens) and pairing/ are denied
    as whole directory trees by both canonical guards
    (gateway.platforms.base._ROOT_CREDENTIAL_DIRS and
    agent.file_safety). A basename-only check would still expose their
    per-server files (e.g. ``mcp-tokens/github.json``) once the browser
    descends into the subdir. The managed-files guard must block any path with
    a credential-directory component, not just leaf basenames."""
    client, root = forced_files_client
    root.mkdir(parents=True, exist_ok=True)

    # A per-server MCP token file with a NON-canonical basename that the
    # basename denylist alone would not catch.
    mcp_dir = root / "mcp-tokens"
    mcp_dir.mkdir(parents=True, exist_ok=True)
    mcp_file = mcp_dir / "github.json"
    mcp_file.write_text('{"access_token": "SECRET"}\n')

    pairing_dir = root / "pairing"
    pairing_dir.mkdir(parents=True, exist_ok=True)
    pairing_file = pairing_dir / "device-abc"
    pairing_file.write_text("PAIRING-SECRET\n")

    # The token dirs themselves must not appear in the root listing.
    root_names = [e["name"] for e in client.get(
        "/api/files", params={"path": str(root)}).json()["entries"]]
    assert "mcp-tokens" not in root_names
    assert "pairing" not in root_names

    # Read/download of the per-server files must be denied even though their
    # basenames aren't in _SENSITIVE_MANAGED_FILE_BASENAMES.
    for p in (mcp_file, pairing_file):
        assert client.get("/api/files/read", params={"path": str(p)}).status_code == 403, str(p)
        assert client.get("/api/files/download", params={"path": str(p)}).status_code == 403, str(p)
        assert client.get("/api/files/stream", params={"path": str(p)}).status_code == 403, str(p)

    # Listing the credential dir itself yields nothing exploitable: every child
    # is filtered because the parent component is a credential dir.
    mcp_listing = client.get("/api/files", params={"path": str(mcp_dir)})
    assert [e["name"] for e in mcp_listing.json()["entries"]] == []


def test_mobile_attachment_rejects_loopback_dashboard_token(forced_files_client):
    client, _root = forced_files_client
    response = client.post(
        "/api/chat/attachments",
        files={"file": ("note.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Authenticated dashboard session required"


def test_mobile_attachment_uses_private_home_and_generated_path(monkeypatch, tmp_path):
    home = tmp_path / "users" / "alice"
    home.mkdir(parents=True)
    monkeypatch.setattr(_rt_files, "get_ethos_home", lambda: home)
    request = SimpleNamespace(state=SimpleNamespace(session=SimpleNamespace(user_id="alice")))
    upload = UploadFile(filename="../../Quarterly report.txt", file=io.BytesIO(b"hello"))

    result = asyncio.run(_rt_files.upload_mobile_chat_attachment(request, upload))

    directory = home / ".ethos-uploads"
    saved = directory / result["path"].rsplit("/", 1)[-1]
    assert result["ok"] is True
    assert result["name"] == "Quarterly report.txt"
    assert saved.parent == directory
    assert saved.read_bytes() == b"hello"
    assert saved.stat().st_mode & 0o777 == 0o600
    assert directory.stat().st_mode & 0o777 == 0o700


def test_mobile_attachment_preserves_unicode_display_name(monkeypatch, tmp_path):
    home = tmp_path / "user"
    home.mkdir()
    monkeypatch.setattr(_rt_files, "get_ethos_home", lambda: home)
    request = SimpleNamespace(state=SimpleNamespace(session=SimpleNamespace(user_id="unicode-user")))
    upload = UploadFile(filename="document.csv", file=io.BytesIO(b"a,b\n1,2"))

    result = asyncio.run(
        _rt_files.upload_mobile_chat_attachment(request, upload, display_name="ملاحظاتي.csv")
    )

    assert result["name"] == "ملاحظاتي.csv"
    stored_name = result["path"].rsplit("/", 1)[-1]
    assert stored_name.startswith("mobile-")
    assert "ملاحظاتي" not in stored_name


@pytest.mark.parametrize(
    ("filename", "contents"),
    [
        ("payload.html", b"<script>alert(1)</script>"),
        ("fake.pdf", b"not a PDF"),
        ("fake.png", b"not a PNG"),
    ],
)
def test_mobile_attachment_rejects_active_or_mismatched_content(
    monkeypatch, tmp_path, filename, contents
):
    home = tmp_path / "user"
    home.mkdir()
    monkeypatch.setattr(_rt_files, "get_ethos_home", lambda: home)
    request = SimpleNamespace(state=SimpleNamespace(session=SimpleNamespace(user_id="alice")))
    upload = UploadFile(filename=filename, file=io.BytesIO(contents))

    with pytest.raises(HTTPException) as error:
        asyncio.run(_rt_files.upload_mobile_chat_attachment(request, upload))

    assert error.value.status_code == 415
    assert not (home / ".ethos-uploads").exists()


def test_mobile_attachment_enforces_limit_and_cleans_temporary_file(monkeypatch, tmp_path):
    home = tmp_path / "user"
    home.mkdir()
    monkeypatch.setattr(_rt_files, "get_ethos_home", lambda: home)
    monkeypatch.setattr(_rt_files, "_MOBILE_ATTACHMENT_MAX_BYTES", 4)
    request = SimpleNamespace(state=SimpleNamespace(session=SimpleNamespace(user_id="alice")))
    upload = UploadFile(filename="note.txt", file=io.BytesIO(b"12345"))

    with pytest.raises(HTTPException) as error:
        asyncio.run(_rt_files.upload_mobile_chat_attachment(request, upload))

    assert error.value.status_code == 413
    directory = home / ".ethos-uploads"
    assert list(directory.iterdir()) == []


def test_mobile_attachment_enforces_per_user_storage_quota(monkeypatch, tmp_path):
    home = tmp_path / "user"
    directory = home / ".ethos-uploads"
    directory.mkdir(parents=True)
    (directory / "mobile-existing.txt").write_bytes(b"1234")
    monkeypatch.setattr(_rt_files, "get_ethos_home", lambda: home)
    monkeypatch.setattr(_rt_files, "_MOBILE_ATTACHMENT_STORAGE_MAX_BYTES", 4)
    request = SimpleNamespace(state=SimpleNamespace(session=SimpleNamespace(user_id="quota-user")))
    upload = UploadFile(filename="note.txt", file=io.BytesIO(b"5"))

    with pytest.raises(HTTPException) as error:
        asyncio.run(_rt_files.upload_mobile_chat_attachment(request, upload))

    assert error.value.status_code == 413
    assert sorted(path.name for path in directory.iterdir()) == ["mobile-existing.txt"]
