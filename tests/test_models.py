# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import date

from gtimelog2odoo.models import Worklog


def make(**kw):
    values = dict(
        _id=None, issue="ABC-1", duration=3600, date=date(2024, 1, 1), comment="work"
    )
    values.update(kw)
    return Worklog(**values)


def test_id_is_cast_to_int():
    assert make(_id="12").id == 12


def test_missing_id_is_none():
    assert make(_id=None).id is None
    assert make(_id=0).id is None


def test_equality_ignores_id():
    assert make(_id=5) == make(_id=None)


def test_equality_checks_all_other_fields():
    base = make()
    assert base != make(issue="ABC-2")
    assert base != make(duration=60)
    assert base != make(date=date(2024, 1, 2))
    assert base != make(comment="other")


def test_in_operator_uses_equality():
    assert make(_id=3) in [make()]


def test_jira_ref_prefers_id_then_issue():
    assert make(_id=7).jira_ref == 7
    assert make(_id=None).jira_ref == "ABC-1"


def test_human_duration():
    h = Worklog._human_duration
    assert h(0) == "0h 00m"
    assert h(None) == "0h 00m"
    assert h(59) == "0h 00m"
    assert h(60) == "0h 01m"
    assert h(5400) == "1h 30m"
    assert h(36000) == "10h 00m"
    assert make(duration=5400).human_duration == "1h 30m"
