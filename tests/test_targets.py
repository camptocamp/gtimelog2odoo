# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import date
from unittest import mock

from gtimelog2odoo.models import Worklog
from gtimelog2odoo.targets import Target, TempoTarget

DAY = date(2024, 1, 2)


def log(issue="ABC-1", duration=3600, comment="work"):
    return Worklog(None, issue, duration, DAY, comment)


def test_base_target_resolves_nothing_by_default():
    logs = [log()]
    assert Target().resolve(logs) == (logs, {})


class TestTempoTarget:
    def make(self):
        jira, tempo = mock.Mock(), mock.Mock()
        jira.populate_issue_field.side_effect = lambda logs: (logs, {})
        return TempoTarget(jira, tempo), jira, tempo

    def test_accepts_everything(self):
        target, _, _ = self.make()
        assert target.accepts(log("ANY-1"))

    def test_resolve_goes_through_jira(self):
        target, jira, _ = self.make()
        jira.populate_issue_field.side_effect = None
        jira.populate_issue_field.return_value = ([], {"Not Found": [log()]})
        assert target.resolve([log()]) == ([], {"Not Found": [log()]})

    def test_fetch_returns_resolved_tempo_worklogs(self):
        target, jira, tempo = self.make()
        window = mock.Mock()
        tempo.get_worklogs.return_value = [log()]
        assert target.fetch(window) == [log()]
        tempo.get_worklogs.assert_called_once_with(window)

    def test_identity_ignores_the_tempo_id(self):
        target, _, _ = self.make()
        a = Worklog(10, "ABC-1", 3600, DAY, "work")
        assert target.identity(a) == target.identity(log())
        assert target.identity(a) != target.identity(log(duration=60))

    def test_create_delete_and_repair_are_delegated(self):
        target, jira, tempo = self.make()
        worklog = log()
        target.create(worklog)
        target.delete(worklog)
        target.repair(worklog)
        tempo.create_worklog.assert_called_once_with(worklog)
        tempo.delete_worklog.assert_called_once_with(worklog)
        jira.repair_estimate.assert_called_once_with("ABC-1")
