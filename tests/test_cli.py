# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from unittest import mock

from gtimelog2odoo.cli import _get_reviewers


def test_get_reviewers_combines_tempo_and_jira_data():
    tempo = mock.Mock()
    tempo.get_reviewers.return_value = [
        {"accountId": "a1", "self": "https://jira/user/a1"},
        {"accountId": "a2", "self": "https://jira/user/a2"},
    ]
    jira = mock.Mock()
    jira.get_display_name.side_effect = lambda url: {
        "https://jira/user/a1": "Alice",
        "https://jira/user/a2": "Bob",
    }[url]
    assert _get_reviewers(jira, tempo) == {
        "1": {"name": "Alice", "accountId": "a1"},
        "2": {"name": "Bob", "accountId": "a2"},
    }
