from pathlib import Path

import pytest

from plugins.dashboard_auth.basic import BasicAuthProvider, hash_password
from hermes_cli.dashboard_auth import InvalidCredentialsError


def make_provider(tmp_path: Path) -> BasicAuthProvider:
    return BasicAuthProvider(
        username="admin",
        password_hash=hash_password("admin-password"),
        secret=b"local-auth-test-secret-1234",
        database_path=str(tmp_path / "users.db"),
    )


def test_register_and_login_local_user(tmp_path):
    provider = make_provider(tmp_path)
    provider.register_user(username="alice", email="alice@example.com", password="password-123")
    session = provider.complete_password_login(username="alice", password="password-123")
    assert session.user_id == "alice"
    assert session.email == "alice@example.com"


def test_duplicate_username_or_email_is_rejected(tmp_path):
    provider = make_provider(tmp_path)
    provider.register_user(username="alice", email="alice@example.com", password="password-123")
    with pytest.raises(InvalidCredentialsError):
        provider.register_user(username="alice", email="other@example.com", password="password-123")
    with pytest.raises(InvalidCredentialsError):
        provider.register_user(username="bob", email="alice@example.com", password="password-123")


def test_admin_config_account_is_seeded(tmp_path):
    provider = make_provider(tmp_path)
    session = provider.complete_password_login(username="admin", password="admin-password")
    assert session.user_id == "admin"
    assert session.display_name == "admin"
