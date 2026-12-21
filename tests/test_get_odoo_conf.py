import pytest

from gtimelog2odoo.exporter import get_odoo_conf


def test_password_from_environment(monkeypatch):
    monkeypatch.setenv("ODOO_PASSWORD", "secret")
    conf = get_odoo_conf({"odoo_user": "me"}, no_interactive=True)
    assert conf == {"odoo_user": "me", "odoo_password": "secret"}


def test_missing_password_in_non_interactive_mode(monkeypatch):
    monkeypatch.delenv("ODOO_PASSWORD", raising=False)
    with pytest.raises(Exception, match="ODOO_PASSWORD"):
        get_odoo_conf({}, no_interactive=True)


def test_missing_password_is_prompted_in_interactive_mode(monkeypatch):
    monkeypatch.delenv("ODOO_PASSWORD", raising=False)
    monkeypatch.setattr("gtimelog2odoo.exporter.getpass", lambda *_: "typed")
    assert get_odoo_conf({}, no_interactive=False)["odoo_password"] == "typed"
