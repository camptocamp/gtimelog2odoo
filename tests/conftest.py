# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import datetime

import pytest

from gtimelog2odoo.periods import DateWindow
from gtimelog2odoo.settings import Settings


@pytest.fixture
def make_settings():
    """Build `Settings` with sensible test values."""

    def _make(**kwargs):
        values = dict(
            jira_url="https://jira.example.com/",
            tempo_url="https://api.tempo.io/4",
            jira_account_email="me@example.com",
            date_window=DateWindow(datetime(2024, 1, 1), datetime(2024, 1, 7, 23, 59)),
        )
        values.update(kwargs)
        return Settings(**values)

    return _make


@pytest.fixture
def config_file(tmp_path):
    """Write a gtimelogrc file and return its path."""

    def _write(body=None):
        if body is None:
            body = (
                "[gtimelog_exporter]\n"
                "jira_url = https://jira.example.com/\n"
                "tempo_url = https://api.tempo.io/4\n"
                "jira_account_email = me@example.com\n"
                "odoo_url = https://odoo.example.com/\n"
                "odoo_db = db\n"
                "odoo_user = me\n"
                "\n"
                "[gtimelog_exporter:aliases]\n"
                "My-Alias = ABC-42\n"
            )
        path = tmp_path / "gtimelogrc"
        path.write_text(body)
        return str(path)

    return _write
