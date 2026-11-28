from pathlib import Path

import pytest

from tui_gateway import methods_config_set as mcs
from tui_gateway import transport as transport_mod


class _Transport:
    def __init__(self, user_id):
        self.auth_identity = {"user_id": user_id, "provider": "basic"}


@pytest.fixture
def ethos_home(tmp_path, monkeypatch):
    monkeypatch.setattr("ethos_constants.get_process_ethos_home", lambda: tmp_path)
    return tmp_path


def _bind(monkeypatch, transport):
    monkeypatch.setattr(transport_mod, "current_transport", lambda: transport)
    from tui_gateway.transport import current_transport
    assert current_transport() is transport


def test_free_account_has_beta_features(ethos_home, monkeypatch):
    from ethos_cli.subscription_store import PLANS
    assert "beta_features" in PLANS["free"]["features"]
    assert "beta_features" in PLANS["pro"]["features"]
    _bind(monkeypatch, _Transport("alice"))
    assert mcs._current_transport_has_subscription_feature("beta_features") is True


def test_missing_feature_is_denied(ethos_home, monkeypatch):
    _bind(monkeypatch, _Transport("alice"))
    assert mcs._current_transport_has_subscription_feature("no_such_feature") is False
