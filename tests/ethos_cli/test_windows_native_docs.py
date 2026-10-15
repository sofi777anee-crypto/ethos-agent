from pathlib import Path


def test_windows_native_install_path_docs_match_installer() -> None:
    doc = Path("website/docs/user-guide/windows-native.md").read_text()
    install = Path("scripts/install.ps1").read_text()

    # The launchers live in the managed binary dir OUTSIDE the git checkout
    # (ETHOS_HOME\bin, next to the managed uv) — NOT the whole venv\Scripts
    # (which would shadow the user's python, #83797) and NOT a dir inside
    # the checkout (which `ethos update`'s autostash swept off disk).
    assert "%LOCALAPPDATA%\\ethos\\bin" in doc
    assert (
        "Get-Command ethos        # should print "
        "C:\\Users\\<you>\\AppData\\Local\\ethos\\bin\\ethos.exe"
    ) in doc
    # Installer exposes $EthosHome\bin, and must copy the launchers into it.
    assert '$ethosBin = "$EthosHome\\bin"' in install
    assert "ethos.exe" in install and "ethos-acp.exe" in install
    # Guard against regressions to either legacy layout.
    assert '$ethosBin = "$InstallDir\\venv\\Scripts"' not in install
    assert '$ethosBin = "$InstallDir\\bin"' not in install
