import asyncio

import httpx

from hermes_cli.web_routers import git as git_routes


def test_github_connection_is_scoped_to_current_hermes_home(tmp_path, monkeypatch):
    first_home = tmp_path / "user-one"
    second_home = tmp_path / "user-two"

    monkeypatch.setattr(git_routes, "get_hermes_home", lambda: first_home)
    git_routes._write_private_json(git_routes._github_storage_path("connection"), {
        "access_token": "private-test-token",
        "login": "first-user",
        "connection_id": "first-connection",
    })
    assert git_routes._github_connection()["login"] == "first-user"

    monkeypatch.setattr(git_routes, "get_hermes_home", lambda: second_home)
    assert git_routes._github_connection() is None


def test_expired_github_token_is_refreshed_and_rotated(tmp_path, monkeypatch):
    home = tmp_path / "user-one"
    monkeypatch.setattr(git_routes, "get_hermes_home", lambda: home)
    monkeypatch.setenv("GITHUB_OAUTH_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("GITHUB_OAUTH_CLIENT_SECRET", "test-client-secret")
    git_routes._write_private_json(git_routes._github_storage_path("connection"), {
        "access_token": "expired-access-token",
        "access_token_expires_at": 0,
        "refresh_token": "old-refresh-token",
        "login": "test-user",
        "connection_id": "test-connection",
    })
    calls = []

    class FakeAsyncClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, *, json, headers):
            calls.append((url, json, headers))
            return httpx.Response(200, json={
                "access_token": "fresh-access-token",
                "expires_in": 28800,
                "refresh_token": "rotated-refresh-token",
                "refresh_token_expires_in": 15897600,
            }, request=httpx.Request("POST", url))

    monkeypatch.setattr(git_routes.httpx, "AsyncClient", lambda **kwargs: FakeAsyncClient())
    refreshed = asyncio.run(git_routes._github_connection_with_fresh_token())

    assert refreshed["access_token"] == "fresh-access-token"
    assert refreshed["refresh_token"] == "rotated-refresh-token"
    assert refreshed["access_token_expires_at"] > 0
    assert refreshed["refresh_token_expires_at"] > refreshed["access_token_expires_at"]
    assert calls[0][1]["grant_type"] == "refresh_token"
    assert calls[0][1]["refresh_token"] == "old-refresh-token"
    assert git_routes._github_connection()["refresh_token"] == "rotated-refresh-token"


def test_expired_github_token_without_refresh_token_requires_reauthorization(tmp_path, monkeypatch):
    monkeypatch.setattr(git_routes, "get_hermes_home", lambda: tmp_path / "user-one")
    git_routes._write_private_json(git_routes._github_storage_path("connection"), {
        "access_token": "expired-access-token",
        "access_token_expires_at": 0,
        "login": "test-user",
    })

    try:
        asyncio.run(git_routes._github_connection_with_fresh_token())
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 401
        assert "reconnect your GitHub account" in str(exc.detail)
    else:
        raise AssertionError("expired token without refresh token should require reauthorization")


def test_global_gh_token_does_not_make_a_dashboard_account_connected(tmp_path, monkeypatch):
    monkeypatch.setattr(git_routes, "get_hermes_home", lambda: tmp_path / "isolated-user")
    monkeypatch.setenv("GH_TOKEN", "shared-host-token-must-not-be-used")
    monkeypatch.delenv("GITHUB_OAUTH_CLIENT_ID", raising=False)
    monkeypatch.delenv("GITHUB_OAUTH_CLIENT_SECRET", raising=False)

    status = asyncio.run(git_routes.github_connection_status_route())

    assert status == {
        "configured": False,
        "connected": False,
        "login": "",
        "connection_id": "",
    }


def test_github_oauth_return_path_rejects_external_redirects():
    assert git_routes._safe_return_path("https://attacker.example/") == "/"
    assert git_routes._safe_return_path("//attacker.example/") == "/"
    assert git_routes._safe_return_path("/chat?session=abc") == "/chat?session=abc"
