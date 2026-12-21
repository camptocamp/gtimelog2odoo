# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from types import SimpleNamespace

import pytest


@pytest.fixture
def make_args():
    """Build an argparse-like namespace with the CLI defaults."""

    def _make(**kwargs):
        values = dict(week=1, year=2024, day=None, no_attendance=False)
        values.update(kwargs)
        return SimpleNamespace(**values)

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
