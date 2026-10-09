"""Git dashboard routes — the remote half of the desktop coding rail + review pane.

The desktop runs these as Electron-local git; over a remote gateway that's the wrong
filesystem, so they are mirrored here with the same auth gate + path hardening as
/api/fs. Logic lives in ``hermes_cli.web_git``; these are thin executor-offloaded
wrappers (git/gh can block).
"""

import asyncio
import hmac
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from hermes_cli import web_git as _web_git
from hermes_cli.config import get_hermes_home
from hermes_cli.dashboard_auth.prefix import prefix_from_request, resolve_public_url
from hermes_cli.web_deps import late
from hermes_cli.web_server_files import _fs_path
from hermes_cli.web_models import (
    GitBranchSwitchBody,
    GitCommitBody,
    GitFileBody,
    GitPathBody,
    GitPrListBody,
    GitWorktreeAddBody,
    GitWorktreeRemoveBody,
)

router = APIRouter()

# Late-bound so a test's monkeypatch on the owning module wins at call time.


async def _git_op(fn, *args):
    """Run a (blocking) git op off the event loop; map a failed mutation to 400."""
    loop = asyncio.get_running_loop()
    try:
        return await loop.run_in_executor(None, fn, *args)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc) or "git operation failed")


def _git_path(path: str) -> str:
    return str(_fs_path(path))


@router.get("/api/git/status")
async def git_status_route(path: str):
    return await _git_op(_web_git.repo_status, _git_path(path))


_GITHUB_STATE_TTL_S = 600
_GITHUB_CALLBACK_PATH = "/api/git/github/oauth/callback"
_GITHUB_REFRESH_LOCK = asyncio.Lock()


def _github_oauth_credentials() -> tuple[str, str]:
    return (
        os.environ.get("GITHUB_OAUTH_CLIENT_ID", "").strip(),
        os.environ.get("GITHUB_OAUTH_CLIENT_SECRET", "").strip(),
    )


def _github_storage_path(kind: str) -> Path:
    """Per-Hermes-user private storage; authenticated middleware scopes this home per user."""
    folder = get_hermes_home() / "integrations" / "github"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        folder.chmod(0o700)
    except OSError:
        pass
    return folder / f"{kind}.json"


def _write_private_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".github-", suffix=".tmp", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
        path.chmod(0o600)
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass


def _read_private_json(path: Path) -> Optional[dict]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _github_connection() -> Optional[dict]:
    record = _read_private_json(_github_storage_path("connection"))
    if not record or not isinstance(record.get("access_token"), str) or not record["access_token"].strip():
        return None
    return record


def _token_expiry(payload: dict, field: str, *, now: Optional[float] = None) -> Optional[float]:
    value = payload.get(field)
    if isinstance(value, bool) or value is None:
        return None
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    if seconds < 0:
        return None
    return (time.time() if now is None else now) + seconds


async def _github_connection_with_fresh_token() -> Optional[dict]:
    """Refresh expiring GitHub OAuth credentials and persist the rotated token pair."""
    connection = _github_connection()
    if not connection:
        return None
    try:
        expires_at = float(connection.get("access_token_expires_at"))
    except (TypeError, ValueError):
        return connection  # Non-expiring OAuth token.
    if expires_at > time.time() + 60:
        return connection

    async with _GITHUB_REFRESH_LOCK:
        # Another request may have refreshed this user's token while we waited.
        connection = _github_connection()
        if not connection:
            return None
        try:
            expires_at = float(connection.get("access_token_expires_at"))
        except (TypeError, ValueError):
            return connection
        if expires_at > time.time() + 60:
            return connection

        client_id, client_secret = _github_oauth_credentials()
        refresh_token = connection.get("refresh_token")
        if not client_id or not client_secret or not isinstance(refresh_token, str) or not refresh_token:
            raise HTTPException(status_code=401, detail="GitHub authorization expired; reconnect your GitHub account")
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.post(
                    "https://github.com/login/oauth/access_token",
                    json={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "grant_type": "refresh_token",
                        "refresh_token": refresh_token,
                    },
                    headers={"Accept": "application/json"},
                )
                response.raise_for_status()
                token_data = response.json()
            access_token = token_data.get("access_token") if isinstance(token_data, dict) else None
            if not isinstance(access_token, str) or not access_token:
                raise ValueError("GitHub did not return a refreshed access token")
            now = time.time()
            connection["access_token"] = access_token
            connection["access_token_expires_at"] = _token_expiry(token_data, "expires_in", now=now)
            rotated_refresh_token = token_data.get("refresh_token")
            if isinstance(rotated_refresh_token, str) and rotated_refresh_token:
                connection["refresh_token"] = rotated_refresh_token
            refresh_expires_at = _token_expiry(token_data, "refresh_token_expires_in", now=now)
            if refresh_expires_at is not None:
                connection["refresh_token_expires_at"] = refresh_expires_at
            _write_private_json(_github_storage_path("connection"), connection)
            return connection
        except (httpx.HTTPError, ValueError):
            raise HTTPException(status_code=401, detail="GitHub authorization expired; reconnect your GitHub account") from None


def _github_redirect_uri(request: Request) -> str:
    base = resolve_public_url().rstrip("/")
    if not base:
        scheme = (request.headers.get("x-forwarded-proto") or request.url.scheme).split(",", 1)[0].strip()
        host = request.headers.get("host") or request.url.netloc
        base = f"{scheme}://{host}".rstrip("/")
    prefix = prefix_from_request(request)
    configured_path = urlsplit(base).path.rstrip("/")
    append_prefix = "" if prefix and configured_path.endswith(prefix) else prefix
    return f"{base}{append_prefix}{_GITHUB_CALLBACK_PATH}"


def _safe_return_path(value: object) -> str:
    if not isinstance(value, str) or not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/"
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc or any(ord(char) < 32 for char in value):
        return "/"
    return value[:2048]


def _append_query(path: str, key: str, value: str) -> str:
    parsed = urlsplit(path)
    query = parse_qsl(parsed.query, keep_blank_values=True)
    query.append((key, value))
    return urlunsplit(("", "", parsed.path or "/", urlencode(query), parsed.fragment))


@router.get("/api/git/github/status")
async def github_connection_status_route():
    client_id, client_secret = _github_oauth_credentials()
    connection = _github_connection()
    return {
        "configured": bool(client_id and client_secret),
        "connected": connection is not None,
        "login": str(connection.get("login") or "") if connection else "",
        "connection_id": str(connection.get("connection_id") or "") if connection else "",
    }


@router.post("/api/git/github/oauth/start")
async def github_oauth_start_route(request: Request):
    client_id, client_secret = _github_oauth_credentials()
    if not client_id or not client_secret:
        raise HTTPException(status_code=503, detail="GitHub OAuth is not configured on this Hermes server")
    try:
        body = await request.json()
    except Exception:
        body = {}
    return_to = _safe_return_path(body.get("return_to") if isinstance(body, dict) else None)
    redirect_uri = _github_redirect_uri(request)
    state = secrets.token_urlsafe(32)
    _write_private_json(_github_storage_path("oauth-state"), {
        "state": state,
        "return_to": return_to,
        "redirect_uri": redirect_uri,
        "created_at": time.time(),
    })
    auth_url = "https://github.com/login/oauth/authorize?" + urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": "repo",
        "state": state,
    })
    return {"authorization_url": auth_url}


@router.get("/api/git/github/oauth/callback")
async def github_oauth_callback_route(request: Request, code: str = "", state: str = "", error: str = ""):
    client_id, client_secret = _github_oauth_credentials()
    state_path = _github_storage_path("oauth-state")
    pending = _read_private_json(state_path)
    try:
        state_path.unlink(missing_ok=True)
    except OSError:
        pass
    return_to = _safe_return_path((pending or {}).get("return_to"))
    expected_state = str((pending or {}).get("state") or "")
    if not expected_state or not state or not hmac.compare_digest(expected_state, state):
        raise HTTPException(status_code=400, detail="Invalid or expired GitHub OAuth state")
    if time.time() - float((pending or {}).get("created_at") or 0) > _GITHUB_STATE_TTL_S:
        return RedirectResponse(_append_query(return_to, "github_connection", "expired"), status_code=303)
    if error or not code:
        return RedirectResponse(_append_query(return_to, "github_connection", "cancelled"), status_code=303)
    if not client_id or not client_secret:
        raise HTTPException(status_code=503, detail="GitHub OAuth is not configured on this Hermes server")
    redirect_uri = str((pending or {}).get("redirect_uri") or _github_redirect_uri(request))
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            token_response = await client.post(
                "https://github.com/login/oauth/access_token",
                json={"client_id": client_id, "client_secret": client_secret, "code": code, "redirect_uri": redirect_uri},
                headers={"Accept": "application/json"},
            )
            token_response.raise_for_status()
            token_data = token_response.json()
            access_token = token_data.get("access_token") if isinstance(token_data, dict) else None
            if not isinstance(access_token, str) or not access_token:
                raise ValueError("GitHub did not return an access token")
            user_response = await client.get(
                "https://api.github.com/user",
                headers={"Authorization": f"Bearer {access_token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
            )
            user_response.raise_for_status()
            user_data = user_response.json()
        if not isinstance(user_data, dict) or not user_data.get("id") or not user_data.get("login"):
            raise ValueError("GitHub returned incomplete account details")
        now = time.time()
        connection_record = {
            "access_token": access_token,
            "access_token_expires_at": _token_expiry(token_data, "expires_in", now=now),
            "refresh_token": token_data.get("refresh_token") if isinstance(token_data.get("refresh_token"), str) else "",
            "refresh_token_expires_at": _token_expiry(token_data, "refresh_token_expires_in", now=now),
            "github_user_id": str(user_data["id"]),
            "login": str(user_data["login"]),
            "connection_id": secrets.token_urlsafe(18),
            "connected_at": now,
        }
        _write_private_json(_github_storage_path("connection"), connection_record)
    except (httpx.HTTPError, ValueError):
        return RedirectResponse(_append_query(return_to, "github_connection", "failed"), status_code=303)
    return RedirectResponse(_append_query(return_to, "github_connection", "connected"), status_code=303)


@router.get("/api/git/github/repositories")
async def github_repositories_route():
    connection = await _github_connection_with_fresh_token()
    if not connection:
        raise HTTPException(status_code=401, detail="Connect a GitHub account first")
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                "https://api.github.com/user/repos",
                params={"affiliation": "owner,collaborator,organization_member", "sort": "updated", "per_page": 100},
                headers={"Authorization": f"Bearer {connection['access_token']}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
            )
            response.raise_for_status()
            repositories = response.json()
    except httpx.HTTPStatusError as exc:
        status = 401 if exc.response.status_code == 401 else 502
        raise HTTPException(status_code=status, detail="Could not load repositories for this GitHub account") from None
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=502, detail="Could not load repositories for this GitHub account") from None
    if not isinstance(repositories, list):
        raise HTTPException(status_code=502, detail="GitHub returned an invalid repository list")
    return {"repositories": [
        {
            "name": str(repo.get("full_name") or ""),
            "url": str(repo.get("html_url") or ""),
            "description": repo.get("description"),
            "is_private": bool(repo.get("private")),
        }
        for repo in repositories
        if isinstance(repo, dict) and repo.get("full_name") and str(repo.get("html_url") or "").startswith("https://github.com/")
    ]}


@router.delete("/api/git/github/connection")
async def github_disconnect_route():
    client_id, client_secret = _github_oauth_credentials()
    connection = _github_connection()
    path = _github_storage_path("connection")
    if connection and client_id and client_secret:
        try:
            async with httpx.AsyncClient(timeout=10, auth=(client_id, client_secret)) as client:
                await client.delete(
                    f"https://api.github.com/applications/{client_id}/grant",
                    json={"access_token": connection["access_token"]},
                    headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
                )
        except httpx.HTTPError:
            pass
    try:
        path.unlink(missing_ok=True)
    except OSError:
        raise HTTPException(status_code=500, detail="Could not remove the GitHub connection") from None
    return {"connected": False}


@router.get("/api/git/worktrees")
async def git_worktrees_route(path: str):
    return {"worktrees": await _git_op(_web_git.worktree_list, _git_path(path))}


@router.get("/api/git/branches")
async def git_branches_route(path: str):
    return {"branches": await _git_op(_web_git.branch_list, _git_path(path))}


@router.get("/api/git/base-branches")
async def git_base_branches_route(path: str):
    return {"branches": await _git_op(_web_git.base_branch_list, _git_path(path))}


@router.get("/api/git/review/list")
async def git_review_list_route(path: str, scope: str = "uncommitted", base: Optional[str] = None):
    return await _git_op(_web_git.review_list, _git_path(path), scope, base)


@router.get("/api/git/review/diff")
async def git_review_diff_route(
    path: str, file: str, scope: str = "uncommitted", base: Optional[str] = None, staged: bool = False
):
    return {"diff": await _git_op(_web_git.review_diff, _git_path(path), file, scope, base, staged)}


@router.get("/api/git/file-diff")
async def git_file_diff_route(path: str, file: str):
    return {"diff": await _git_op(_web_git.file_diff_vs_head, _git_path(path), file)}


@router.get("/api/git/review/commit-context")
async def git_commit_context_route(path: str):
    return await _git_op(_web_git.review_commit_context, _git_path(path))


@router.get("/api/git/review/rev-parse")
async def git_rev_parse_route(path: str, ref: Optional[str] = None):
    return {"sha": await _git_op(_web_git.review_rev_parse, _git_path(path), ref)}


@router.get("/api/git/review/ship-info")
async def git_ship_info_route(path: str):
    return await _git_op(_web_git.review_ship_info, _git_path(path))


@router.post("/api/git/review/pr-list")
async def git_pr_list_route(body: GitPrListBody):
    return await _git_op(_web_git.review_pr_list, _git_path(body.path), body.branches, body.numbers)


@router.post("/api/git/review/stage")
async def git_stage_route(body: GitFileBody):
    return await _git_op(_web_git.review_stage, _git_path(body.path), body.file)


@router.post("/api/git/review/unstage")
async def git_unstage_route(body: GitFileBody):
    return await _git_op(_web_git.review_unstage, _git_path(body.path), body.file)


@router.post("/api/git/review/revert")
async def git_revert_route(body: GitFileBody):
    return await _git_op(_web_git.review_revert, _git_path(body.path), body.file)


@router.post("/api/git/review/commit")
async def git_commit_route(body: GitCommitBody):
    return await _git_op(_web_git.review_commit, _git_path(body.path), body.message, body.push)


@router.post("/api/git/review/push")
async def git_push_route(body: GitPathBody):
    return await _git_op(_web_git.review_push, _git_path(body.path))


@router.post("/api/git/review/create-pr")
async def git_create_pr_route(body: GitPathBody):
    return await _git_op(_web_git.review_create_pr, _git_path(body.path))


@router.post("/api/git/worktree/add")
async def git_worktree_add_route(body: GitWorktreeAddBody):
    options = {
        key: value
        for key, value in body.model_dump(include={"name", "branch", "base", "existingBranch"}).items()
        if value
    }
    return await _git_op(_web_git.worktree_add, _git_path(body.path), options)


@router.post("/api/git/worktree/remove")
async def git_worktree_remove_route(body: GitWorktreeRemoveBody):
    return await _git_op(
        _web_git.worktree_remove, _git_path(body.path), _git_path(body.worktreePath), body.force
    )


@router.post("/api/git/branch/switch")
async def git_branch_switch_route(body: GitBranchSwitchBody):
    return await _git_op(_web_git.branch_switch, _git_path(body.path), body.branch)
