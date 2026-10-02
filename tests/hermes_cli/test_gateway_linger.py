"""Tests for gateway linger auto-enable behavior on headless Linux installs."""

from types import SimpleNamespace

import hermes_cli.gateway as gateway
import pwd


class TestEnsureLingerEnabled:
    def test_linger_already_enabled_via_file(self, monkeypatch, capsys):
        monkeypatch.setattr(gateway, "is_linux", lambda: True)
        monkeypatch.setattr(gateway, "is_termux", lambda: False)
        monkeypatch.setattr("getpass.getuser", lambda: "testuser")
        monkeypatch.setattr(gateway, "Path", lambda _path: SimpleNamespace(exists=lambda: True))

        calls = []
        monkeypatch.setattr(gateway.subprocess, "run", lambda *args, **kwargs: calls.append((args, kwargs)))

        gateway._ensure_linger_enabled()

        out = capsys.readouterr().out
        assert "Systemd linger is enabled" in out
        assert calls == []


    def test_loginctl_success_enables_linger(self, monkeypatch, capsys):
        monkeypatch.setattr(gateway, "is_linux", lambda: True)
        monkeypatch.setattr(gateway, "is_termux", lambda: False)
        monkeypatch.setattr("getpass.getuser", lambda: "testuser")
        monkeypatch.setattr(gateway, "Path", lambda _path: SimpleNamespace(exists=lambda: False))
        monkeypatch.setattr(gateway, "get_systemd_linger_status", lambda: (False, ""))
        monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/loginctl")

        run_calls = []

        def fake_run(cmd, capture_output=False, text=False, check=False, **kwargs):
            run_calls.append((cmd, capture_output, text, check))
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        monkeypatch.setattr(gateway.subprocess, "run", fake_run)

        gateway._ensure_linger_enabled()

        out = capsys.readouterr().out
        assert "Enabling linger" in out
        assert "Linger enabled" in out
        assert run_calls == [(["loginctl", "enable-linger", "testuser"], True, True, False)]


    def test_loginctl_failure_shows_manual_guidance(self, monkeypatch, capsys):
        monkeypatch.setattr(gateway, "is_linux", lambda: True)
        monkeypatch.setattr(gateway, "is_termux", lambda: False)
        monkeypatch.setattr("getpass.getuser", lambda: "testuser")
        monkeypatch.setattr(gateway, "Path", lambda _path: SimpleNamespace(exists=lambda: False))
        monkeypatch.setattr(gateway, "get_systemd_linger_status", lambda: (False, ""))
        monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/loginctl")
        monkeypatch.setattr(
            gateway.subprocess,
            "run",
            lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout="", stderr="Permission denied"),
        )

        gateway._ensure_linger_enabled()

        out = capsys.readouterr().out
        assert "sudo loginctl enable-linger testuser" in out
        assert "Permission denied" in out


def test_systemd_install_calls_linger_helper(monkeypatch, tmp_path, capsys):
    unit_path = tmp_path / "systemd" / "user" / "hermes-gateway.service"

    monkeypatch.setattr(gateway, "get_systemd_unit_path", lambda system=False: unit_path)
    # Non-temp home so the temp-home write guard (which trips on the
    # hermetic test HERMES_HOME) stays out of the way.
    monkeypatch.setattr(
        gateway,
        "generate_systemd_unit",
        lambda system=False, run_as_user=None: (
            '[Service]\nEnvironment="HERMES_HOME=/home/alice/.hermes"\n'
        ),
    )

    calls = []

    def fake_run(cmd, check=False, **kwargs):
        calls.append((cmd, check))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    helper_calls = []
    monkeypatch.setattr(gateway.subprocess, "run", fake_run)
    monkeypatch.setattr(gateway, "_ensure_linger_enabled", lambda: helper_calls.append(True))

    gateway.systemd_install(force=False)

    out = capsys.readouterr().out
    assert unit_path.exists()
    assert [cmd for cmd, _ in calls] == [
        ["systemctl", "--user", "daemon-reload"],
        ["systemctl", "--user", "enable", gateway.get_service_name()],
    ]
    assert helper_calls == [True]
    assert "User service installed and enabled" in out


def test_linger_status_uses_effective_uid_when_user_env_is_stale(monkeypatch):
    monkeypatch.setattr(gateway, "is_linux", lambda: True)
    monkeypatch.setattr(gateway, "is_termux", lambda: False)
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/loginctl")
    monkeypatch.setattr(gateway.os, "getuid", lambda: 1000)
    monkeypatch.setattr(gateway.os, "getenv", lambda name: {"USER": "root", "LOGNAME": "root"}.get(name))
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: type("Pw", (), {"pw_name": "ubuntu"})())
    monkeypatch.setattr(pwd, "getpwnam", lambda name: type("Pw", (), {"pw_uid": 0})())

    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return SimpleNamespace(returncode=0, stdout="yes\n", stderr="")

    monkeypatch.setattr(gateway.subprocess, "run", fake_run)

    assert gateway.get_systemd_linger_status() == (True, "")
    assert calls == [["loginctl", "show-user", "ubuntu", "--property=Linger", "--value"]]


def test_linger_status_accepts_marker_when_logind_has_no_user_object(monkeypatch, tmp_path):
    monkeypatch.setattr(gateway, "is_linux", lambda: True)
    monkeypatch.setattr(gateway, "is_termux", lambda: False)
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/loginctl")
    monkeypatch.setattr(gateway.os, "getuid", lambda: 1000)
    monkeypatch.setattr(gateway.os, "getenv", lambda name: None)
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: type("Pw", (), {"pw_name": "ubuntu"})())
    monkeypatch.setattr(gateway, "Path", lambda value: tmp_path if value == "/var/lib/systemd/linger" else __import__("pathlib").Path(value))
    (tmp_path / "ubuntu").touch()
    monkeypatch.setattr(
        gateway.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout="", stderr="no user"),
    )

    assert gateway.get_systemd_linger_status() == (True, "")


def test_linger_status_falls_back_to_environment_without_getuid(monkeypatch):
    monkeypatch.setattr(gateway, "is_linux", lambda: True)
    monkeypatch.setattr(gateway, "is_termux", lambda: False)
    monkeypatch.setattr(gateway.os, "getuid", None)
    monkeypatch.setattr(
        gateway.os,
        "getenv",
        lambda name: {"USER": "operator", "LOGNAME": None}.get(name),
    )
    monkeypatch.setattr("shutil.which", lambda _name: "/usr/bin/loginctl")
    calls = []

    def fake_run(command, **_kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="yes\n", stderr="")

    monkeypatch.setattr(gateway.subprocess, "run", fake_run)

    assert gateway.get_systemd_linger_status() == (True, "")
    assert calls == [["loginctl", "show-user", "operator", "--property=Linger", "--value"]]
