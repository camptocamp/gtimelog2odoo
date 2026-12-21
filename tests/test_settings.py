# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import datetime
from pathlib import Path

import pytest

from gtimelog2odoo.periods import DateWindow
from gtimelog2odoo.settings import default_config_path, get_odoo_conf, parse_config


class TestParseConfig:
    def test_missing_file(self, make_args, tmp_path):
        args = make_args(config=str(tmp_path / "nope"))
        with pytest.raises(Exception, match="does not exist"):
            parse_config(args)

    def test_missing_section(self, make_args, config_file):
        args = make_args(config=config_file("[other]\na = 1\n"))
        with pytest.raises(Exception, match=r"\[gtimelog_exporter\]"):
            parse_config(args)

    def test_missing_mandatory_fields(self, make_args, config_file):
        body = "[gtimelog_exporter]\njira_url = x\n"
        args = make_args(config=config_file(body))
        with pytest.raises(Exception, match="mandatory"):
            parse_config(args)

    def test_odoo_fields_required_by_default(self, make_args, config_file):
        body = (
            "[gtimelog_exporter]\njira_url = x\ntempo_url = y\njira_account_email = z\n"
        )
        args = make_args(config=config_file(body))
        with pytest.raises(Exception, match="mandatory"):
            parse_config(args)

    def test_no_attendance_flag_drops_odoo_requirement(self, make_args, config_file):
        body = (
            "[gtimelog_exporter]\njira_url = x\ntempo_url = y\njira_account_email = z\n"
        )
        args = make_args(config=config_file(body), no_attendance=True)
        assert parse_config(args)["jira_url"] == "x"

    def test_no_attendance_config_option_drops_odoo_requirement(
        self, make_args, config_file
    ):
        body = (
            "[gtimelog_exporter]\njira_url = x\ntempo_url = y\n"
            "jira_account_email = z\nno_attendance = 1\n"
        )
        args = make_args(config=config_file(body))
        assert parse_config(args)["no_attendance"] == "1"

    def test_full_config(self, make_args, config_file):
        args = make_args(config=config_file(), week=1, year=2024)
        result = parse_config(args)
        assert result["jira_url"] == "https://jira.example.com/"
        assert result["odoo_db"] == "db"
        assert result["date_window"] == DateWindow(
            datetime(2024, 1, 1), datetime(2024, 1, 7, 23, 59, 59)
        )
        assert "tz_offset" not in result  # computed by OdooClient now

    def test_aliases_keep_their_case(self, make_args, config_file):
        result = parse_config(make_args(config=config_file()))
        assert result["aliases"] == {"My-Alias": "ABC-42"}

    def test_no_aliases_section(self, make_args, config_file):
        body = (
            "[gtimelog_exporter]\njira_url = x\ntempo_url = y\n"
            "jira_account_email = z\nodoo_url = a\nodoo_db = b\n"
            "odoo_user = c\n"
        )
        result = parse_config(make_args(config=config_file(body)))
        assert result["aliases"] == {}


def test_local_gtimelogrc_wins(tmp_path, monkeypatch):
    (tmp_path / "gtimelogrc").write_text("")
    monkeypatch.chdir(tmp_path)
    assert default_config_path() == tmp_path / "gtimelogrc"


def test_falls_back_to_gtimelog_config_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert default_config_path() == Path.home() / ".config/gtimelog/gtimelogrc"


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
    monkeypatch.setattr("gtimelog2odoo.settings.getpass", lambda *_: "typed")
    assert get_odoo_conf({}, no_interactive=False)["odoo_password"] == "typed"
