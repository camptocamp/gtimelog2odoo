# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import date, datetime
from types import SimpleNamespace
from unittest import mock

from gtimelog2odoo import sync
from gtimelog2odoo.gtimelog import Entries
from gtimelog2odoo.models import Worklog

DAY = date(2024, 1, 2)


def log(issue="ABC-1", duration=3600, comment="work", _id=None):
    return Worklog(_id, issue, duration, DAY, comment)


def fake_jira(errors=None):
    jira = mock.Mock()
    jira.populate_issue_field.side_effect = lambda logs: (logs, errors or {})
    return jira


def fake_gtimelog(worklogs, attendances=(), errors=()):
    reader = mock.Mock()
    reader.get_entries.return_value = Entries(
        list(attendances), list(worklogs), list(errors)
    )
    return reader


class TestBuildPlan:
    def test_nothing_to_do_when_both_sides_match(self, make_settings):
        tempo = mock.Mock()
        tempo.get_worklogs.return_value = [log(_id=10)]
        plan = sync.build_plan(
            make_settings(), fake_jira(), tempo, fake_gtimelog([log()])
        )
        assert plan.nothing_to_do
        assert plan.to_create == plan.to_delete == []

    def test_create_and_delete(self, make_settings):
        tempo = mock.Mock()
        tempo.get_worklogs.return_value = [log("ABC-1", _id=10), log("ABC-2", _id=11)]
        gt = fake_gtimelog([log("ABC-2"), log("ABC-3")])
        plan = sync.build_plan(make_settings(), fake_jira(), tempo, gt)
        assert [x.issue for x in plan.to_create] == ["ABC-3"]
        assert [x.issue for x in plan.to_delete] == ["ABC-1"]
        assert not plan.nothing_to_do
        assert plan.impacted_issues == {"ABC-1", "ABC-3"}

    def test_window_is_the_one_of_the_settings(self, make_settings):
        settings = make_settings()
        tempo = mock.Mock()
        tempo.get_worklogs.return_value = []
        gt = fake_gtimelog([])
        sync.build_plan(settings, fake_jira(), tempo, gt)
        tempo.get_worklogs.assert_called_once_with(settings.date_window)
        gt.get_entries.assert_called_once_with(settings.date_window)

    def test_jira_errors_prevent_nothing_to_do(self, make_settings):
        tempo = mock.Mock()
        tempo.get_worklogs.return_value = []
        plan = sync.build_plan(
            make_settings(),
            fake_jira({"Not Found": [log("NOPE-1")]}),
            tempo,
            fake_gtimelog([]),
        )
        assert plan.errors and not plan.nothing_to_do

    def test_attendances_and_parse_errors_are_passed_through(self, make_settings):
        tempo = mock.Mock()
        tempo.get_worklogs.return_value = []
        attendance = (datetime(2024, 1, 2, 9), None)
        plan = sync.build_plan(
            make_settings(),
            fake_jira(),
            tempo,
            fake_gtimelog([], [attendance], ["bad entry"]),
        )
        assert plan.attendances == [attendance]
        assert plan.parse_errors == ["bad entry"]
        assert plan.nothing_to_do  # malformed entries alone do not block


class TestApplyPlan:
    def plan(self):
        return sync.Plan(
            to_create=[log("ABC-1")],
            to_delete=[log("ABC-2", _id=11)],
            attendances=[(datetime(2024, 1, 2, 9), datetime(2024, 1, 2, 12))],
        )

    def test_worklogs_are_created_and_deleted(self, make_settings):
        jira, tempo = mock.Mock(), mock.Mock()
        plan = self.plan()
        result = sync.apply_plan(
            plan, make_settings(no_attendance=True), jira, tempo, odoo_factory=None
        )
        tempo.create_worklog.assert_called_once_with(plan.to_create[0])
        tempo.delete_worklog.assert_called_once_with(plan.to_delete[0])
        jira.repair_estimate.assert_not_called()
        assert result == sync.ApplyResult(worklogs_created=1, worklogs_deleted=1)

    def test_estimates_are_repaired_on_demand_and_errors_collected(self, make_settings):
        jira, tempo = mock.Mock(), mock.Mock()

        def repair(issue):
            if issue == "ABC-2":
                raise Exception(f"cannot repair {issue}")

        jira.repair_estimate.side_effect = repair
        result = sync.apply_plan(
            self.plan(),
            make_settings(no_attendance=True),
            jira,
            tempo,
            repair_estimate=True,
            odoo_factory=None,
        )
        assert {c.args[0] for c in jira.repair_estimate.call_args_list} == {
            "ABC-1",
            "ABC-2",
        }
        assert result.repair_errors == ["cannot repair ABC-2"]

    def test_attendances_are_replaced(self, make_settings):
        odoo = mock.Mock()
        odoo.drop_attendances.return_value = []
        odoo.create_attendance.return_value = True
        factory = mock.Mock(return_value=odoo)
        settings = make_settings()
        plan = self.plan()
        result = sync.apply_plan(
            plan, settings, mock.Mock(), mock.Mock(), odoo_factory=factory
        )
        factory.assert_called_once_with(settings)
        odoo.drop_attendances.assert_called_once_with(settings.date_window)
        odoo.create_attendance.assert_called_once_with(*plan.attendances[0])
        assert result.attendances_not_removed == []
        assert result.attendances_refused == []
        assert result.attendances_created == 1

    def test_attendance_problems_are_reported(self, make_settings):
        odoo = mock.Mock()
        odoo.drop_attendances.return_value = [4]
        odoo.create_attendance.return_value = False
        plan = self.plan()
        result = sync.apply_plan(
            plan,
            make_settings(),
            mock.Mock(),
            mock.Mock(),
            odoo_factory=lambda _settings: odoo,
        )
        assert result.attendances_not_removed == [4]
        assert result.attendances_refused == plan.attendances

    def test_odoo_is_not_contacted_without_attendances(self, make_settings):
        factory = mock.Mock()
        sync.apply_plan(
            self.plan(),
            make_settings(no_attendance=True),
            mock.Mock(),
            mock.Mock(),
            odoo_factory=factory,
        )
        factory.assert_not_called()


def test_get_reviewers_combines_tempo_and_jira_data():
    tempo = mock.Mock()
    tempo.get_reviewers.return_value = [
        {"accountId": "a1", "self": "https://jira/user/a1"},
        {"accountId": "a2", "self": "https://jira/user/a2"},
    ]
    jira = SimpleNamespace(
        get_display_name=lambda url: {
            "https://jira/user/a1": "Alice",
            "https://jira/user/a2": "Bob",
        }[url]
    )
    assert sync.get_reviewers(jira, tempo) == {
        "1": {"name": "Alice", "accountId": "a1"},
        "2": {"name": "Bob", "accountId": "a2"},
    }


class TestBuildSummary:
    def test_last_weeks_end_with_the_week_of_the_settings(self, make_settings):
        settings = make_settings()
        tempo = mock.Mock()
        tempo.get_worklogs.side_effect = lambda window: [log(duration=60)]
        tempo.get_timesheet_state.side_effect = ["APPROVED", "OPEN"]

        summaries = sync.build_summary(settings, tempo, weeks=2)

        assert [s.date_window.start for s in summaries] == [
            datetime(2023, 12, 25),
            datetime(2024, 1, 1),
        ]
        assert summaries[-1].date_window == settings.date_window
        assert [s.state for s in summaries] == ["APPROVED", "OPEN"]
        assert summaries[0].worklogs[0].duration == 60
        assert tempo.get_worklogs.call_count == 2
