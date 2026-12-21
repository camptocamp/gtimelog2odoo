# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import datetime
from pathlib import Path

import pytest

from gtimelog2odoo.periods import DateWindow
from gtimelog2odoo.settings import ConfigError, default_config_path, parse_config

MINIMAL = "[gtimelog_exporter]\njira_url = x\ntempo_url = y\njira_account_email = z\n"
ODOO = "odoo_url = a\nodoo_db = b\nodoo_user = c\n"


class TestParseConfig:
    def test_missing_file(self, tmp_path):
        with pytest.raises(ConfigError, match="does not exist"):
            parse_config(tmp_path / "nope", week=1, year=2024)

    def test_missing_section(self, config_file):
        with pytest.raises(ConfigError, match=r"\[gtimelog_exporter\]"):
            parse_config(config_file("[other]\na = 1\n"), week=1, year=2024)

    def test_missing_mandatory_fields(self, config_file):
        body = "[gtimelog_exporter]\njira_url = x\n"
        with pytest.raises(ConfigError, match="mandatory"):
            parse_config(config_file(body), week=1, year=2024)

    def test_odoo_fields_required_by_default(self, config_file):
        with pytest.raises(ConfigError, match="mandatory"):
            parse_config(config_file(MINIMAL), week=1, year=2024)

    def test_no_attendance_flag_drops_odoo_requirement(self, config_file):
        settings = parse_config(
            config_file(MINIMAL), week=1, year=2024, no_attendance=True
        )
        assert settings.jira_url == "x"
        assert settings.no_attendance is True

    def test_no_attendance_config_option_drops_odoo_requirement(self, config_file):
        settings = parse_config(
            config_file(MINIMAL + "no_attendance = 1\n"), week=1, year=2024
        )
        assert settings.no_attendance is True

    def test_full_config(self, config_file):
        settings = parse_config(config_file(), week=1, year=2024)
        assert settings.jira_url == "https://jira.example.com/"
        assert settings.odoo_db == "db"
        assert settings.no_attendance is False
        assert settings.date_window == DateWindow(
            datetime(2024, 1, 1), datetime(2024, 1, 7, 23, 59, 59)
        )

    def test_optional_values(self, config_file):
        body = (
            MINIMAL
            + ODOO
            + "odoo_port = 443\nodoo_protocol = jsonrpc+ssl\n"
            + "line_format = categorized\ntempo_reviewer_id = abc\n"
        )
        settings = parse_config(config_file(body), week=1, year=2024)
        assert settings.odoo_port == "443"
        assert settings.odoo_protocol == "jsonrpc+ssl"
        assert settings.line_format == "categorized"
        assert settings.tempo_reviewer_id == "abc"

    def test_secrets_are_not_read_from_the_file(self, config_file):
        body = MINIMAL + ODOO + "jira_api_token = leaked\nodoo_password = leaked\n"
        settings = parse_config(config_file(body), week=1, year=2024)
        assert settings.jira_api_token == settings.odoo_password == ""

    def test_aliases_keep_their_case(self, config_file):
        settings = parse_config(config_file(), week=1, year=2024)
        assert settings.aliases == {"My-Alias": "ABC-42"}

    def test_no_aliases_section(self, config_file):
        settings = parse_config(config_file(MINIMAL + ODOO), week=1, year=2024)
        assert settings.aliases == {}

    def test_week_defaults_to_the_current_one(self, config_file):
        settings = parse_config(config_file())
        assert settings.date_window.start.weekday() == 0

    def test_too_old_window(self, config_file):
        with pytest.raises(ConfigError, match="April 1st, 2019"):
            parse_config(config_file(), week=1, year=2018)


def test_local_gtimelogrc_wins(tmp_path, monkeypatch):
    (tmp_path / "gtimelogrc").write_text("")
    monkeypatch.chdir(tmp_path)
    assert default_config_path() == tmp_path / "gtimelogrc"


def test_falls_back_to_gtimelog_config_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert default_config_path() == Path.home() / ".config/gtimelog/gtimelogrc"
