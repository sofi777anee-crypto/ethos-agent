from pathlib import Path

from ethos_cli.dashboard_auth.user_home import user_home_scope
from ethos_constants import get_ethos_home


def test_user_home_scope_does_not_nest_an_already_scoped_process_home(tmp_path, monkeypatch):
    user_home = tmp_path / ".ethos" / "users" / "local"
    user_home.mkdir(parents=True)
    (user_home / "config.yaml").write_text("model: test\n", encoding="utf-8")
    monkeypatch.setenv("ETHOS_HOME", str(user_home))

    with user_home_scope("local"):
        assert get_ethos_home() == user_home
        assert (get_ethos_home() / "config.yaml").read_text(encoding="utf-8") == "model: test\n"

    assert not (user_home / "users" / "local").exists()


def test_user_home_scope_still_scopes_from_process_home(tmp_path, monkeypatch):
    process_home = tmp_path / ".ethos"
    process_home.mkdir()
    (process_home / "config.yaml").write_text("model: test\n", encoding="utf-8")
    monkeypatch.setenv("ETHOS_HOME", str(process_home))

    with user_home_scope("local"):
        assert get_ethos_home() == process_home / "users" / "local"
        assert (get_ethos_home() / "config.yaml").read_text(encoding="utf-8") == "model: test\n"
