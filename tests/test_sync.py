# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import date, datetime
from types import SimpleNamespace
from unittest import mock

from gtimelog2odoo import sync
from gtimelog2odoo.gtimelog import Entries
from gtimelog2odoo.models import Worklog
from gtimelog2odoo.targets import Target

DAY = date(2024, 1, 2)


def log(issue="ABC-1", duration=3600, comment="work", _id=None):
    return Worklog(_id, issue, duration, DAY, comment)


class FakeTarget(Target):
    """A target holding worklogs in a list, accepting some issue prefixes."""

    def __init__(self, name="Fake", prefixes=None, existing=(), errors=None):
        self.name = name
        self.prefixes = prefixes
        self.existing = list(existing)
        self.errors = errors or {}
        self.created, self.deleted, self.repaired = [], [], []

    def accepts(self, worklog):
        return self.prefixes is None or worklog.issue.startswith(self.prefixes)

    def resolve(self, worklogs):
        bad = {x.issue for logs in self.errors.values() for x in logs}
        return [x for x in worklogs if x.issue not in bad], self.errors

    def fetch(self, date_window):
        self.fetched_window = date_window
        return self.existing

    def identity(self, worklog):
        return (worklog.issue, worklog.duration, worklog.comment)

    def create(self, worklog):
        self.created.append(worklog)

    def delete(self, worklog):
        self.deleted.append(worklog)

    def repair(self, worklog):
        if worklog.issue == "ABC-2":
            raise Exception(f"cannot repair {worklog.issue}")
        self.repaired.append(worklog.issue)


def fake_gtimelog(worklogs, attendances=(), errors=()):
    reader = mock.Mock()
    reader.get_entries.return_value = Entries(
        list(attendances), list(worklogs), list(errors)
    )
    return reader


class TestRoute:
    def test_first_accepting_target_wins_and_never_several(self):
        odoo = FakeTarget("Odoo", prefixes=("BS",))
        tempo = FakeTarget("Tempo")  # accepts everything
        routed, unrouted = sync.route([log("BS-1"), log("ABC-1")], [odoo, tempo])
        assert [x.issue for x in routed["Odoo"]] == ["BS-1"]
        assert [x.issue for x in routed["Tempo"]] == ["ABC-1"]
        assert unrouted == []

    def test_worklogs_nobody_accepts_are_unrouted(self):
        routed, unrouted = sync.route(
            [log("ABC-1")], [FakeTarget("Odoo", prefixes=("BS",))]
        )
        assert routed == {"Odoo": []}
        assert [x.issue for x in unrouted] == ["ABC-1"]


class TestBuildPlan:
    def test_nothing_to_do_when_both_sides_match(self, make_settings):
        target = FakeTarget(existing=[log(_id=10)])
        plan = sync.build_plan(make_settings(), [target], fake_gtimelog([log()]))
        assert plan.nothing_to_do
        assert plan.to_create == plan.to_delete == []

    def test_create_and_delete(self, make_settings):
        target = FakeTarget(existing=[log("ABC-1", _id=10), log("ABC-2", _id=11)])
        gt = fake_gtimelog([log("ABC-2"), log("ABC-3")])
        plan = sync.build_plan(make_settings(), [target], gt)
        assert [x.issue for x in plan.to_create] == ["ABC-3"]
        assert [x.issue for x in plan.to_delete] == ["ABC-1"]
        assert not plan.nothing_to_do

    def test_each_target_is_compared_with_its_own_worklogs_only(self, make_settings):
        odoo = FakeTarget("Odoo", prefixes=("BS",), existing=[log("BS-1", _id=1)])
        tempo = FakeTarget("Tempo", existing=[log("ABC-9", _id=2)])
        gt = fake_gtimelog([log("BS-1"), log("ABC-1")])
        plan = sync.build_plan(make_settings(), [odoo, tempo], gt)
        by_name = {tp.name: tp for tp in plan.targets}
        assert by_name["Odoo"].to_create == by_name["Odoo"].to_delete == []
        assert [x.issue for x in by_name["Tempo"].to_create] == ["ABC-1"]
        assert [x.issue for x in by_name["Tempo"].to_delete] == ["ABC-9"]

    def test_window_is_the_one_of_the_settings(self, make_settings):
        settings = make_settings()
        target = FakeTarget()
        gt = fake_gtimelog([])
        sync.build_plan(settings, [target], gt)
        assert target.fetched_window == settings.date_window
        gt.get_entries.assert_called_once_with(settings.date_window)

    def test_target_errors_prevent_nothing_to_do(self, make_settings):
        target = FakeTarget(errors={"Not Found": [log("NOPE-1")]})
        gt = fake_gtimelog([log("NOPE-1")])
        plan = sync.build_plan(make_settings(), [target], gt)
        assert plan.errors == {"Not Found": [log("NOPE-1")]}
        assert not plan.nothing_to_do

    def test_unrouted_worklogs_are_errors(self, make_settings):
        target = FakeTarget(prefixes=("BS",))
        gt = fake_gtimelog([log("ABC-1")])
        plan = sync.build_plan(make_settings(), [target], gt)
        assert plan.unrouted == [log("ABC-1")]
        assert "No target for this worklog" in plan.errors
        assert not plan.nothing_to_do

    def test_attendances_and_parse_errors_are_passed_through(self, make_settings):
        attendance = (datetime(2024, 1, 2, 9), None)
        plan = sync.build_plan(
            make_settings(),
            [FakeTarget()],
            fake_gtimelog([], [attendance], ["bad entry"]),
        )
        assert plan.attendances == [attendance]
        assert plan.parse_errors == ["bad entry"]
        assert plan.nothing_to_do  # malformed entries alone do not block


class TestApplyPlan:
    def plan(self, name="Fake"):
        return sync.Plan(
            targets=[
                sync.TargetPlan(
                    name, to_create=[log("ABC-1")], to_delete=[log("ABC-2", _id=11)]
                )
            ],
            attendances=[(datetime(2024, 1, 2, 9), datetime(2024, 1, 2, 12))],
        )

    def test_worklogs_are_created_and_deleted(self, make_settings):
        target = FakeTarget()
        plan = self.plan()
        result = sync.apply_plan(
            plan, make_settings(no_attendance=True), [target], odoo_factory=None
        )
        assert target.created == plan.to_create
        assert target.deleted == plan.to_delete
        assert target.repaired == []
        assert result == sync.ApplyResult(worklogs_created=1, worklogs_deleted=1)

    def test_each_target_gets_its_own_changes(self, make_settings):
        odoo, tempo = FakeTarget("Odoo"), FakeTarget("Tempo")
        plan = sync.Plan(
            targets=[
                sync.TargetPlan("Odoo", to_create=[log("BS-1")]),
                sync.TargetPlan("Tempo", to_create=[log("ABC-1")]),
            ]
        )
        sync.apply_plan(
            plan, make_settings(no_attendance=True), [odoo, tempo], odoo_factory=None
        )
        assert [x.issue for x in odoo.created] == ["BS-1"]
        assert [x.issue for x in tempo.created] == ["ABC-1"]

    def test_estimates_are_repaired_on_demand_and_errors_collected(self, make_settings):
        target = FakeTarget()
        result = sync.apply_plan(
            self.plan(),
            make_settings(no_attendance=True),
            [target],
            repair_estimate=True,
            odoo_factory=None,
        )
        assert target.repaired == ["ABC-1"]
        assert result.repair_errors == ["cannot repair ABC-2"]

    def test_attendances_are_replaced(self, make_settings):
        odoo = mock.Mock()
        odoo.drop_attendances.return_value = []
        odoo.create_attendance.return_value = True
        factory = mock.Mock(return_value=odoo)
        settings = make_settings()
        plan = self.plan()
        result = sync.apply_plan(plan, settings, [FakeTarget()], odoo_factory=factory)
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
            [FakeTarget()],
            odoo_factory=lambda _settings: odoo,
        )
        assert result.attendances_not_removed == [4]
        assert result.attendances_refused == plan.attendances

    def test_odoo_is_not_contacted_without_attendances(self, make_settings):
        factory = mock.Mock()
        sync.apply_plan(
            self.plan(),
            make_settings(no_attendance=True),
            [FakeTarget()],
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
