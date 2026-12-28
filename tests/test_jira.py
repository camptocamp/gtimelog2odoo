# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import date
from unittest import mock

import pytest

from gtimelog2odoo.jira import JiraClient
from gtimelog2odoo.models import Worklog

DAY = date(2024, 1, 2)
ISSUES = {"ABC-1": "10001", "ABC-2": "10002"}


def response(status=200, **data):
    return mock.Mock(status_code=status, reason="Not Found", json=lambda: data)


@pytest.fixture
def jira():
    # bypass __init__, which logs in to Jira
    client = JiraClient.__new__(JiraClient)
    client._issue_cache = {}
    by_id = {v: k for k, v in ISSUES.items()}

    def get_issue(ref, fields="*all"):
        ref = str(ref)
        key = ref if ref in ISSUES else by_id.get(ref)
        if key:
            return response(id=ISSUES[key], key=key)
        return response(404)

    client.get_issue = mock.Mock(side_effect=get_issue)
    return client


def test_resolve_by_key_and_by_id(jira):
    assert jira.resolve_issue("ABC-1") == (("10001", "ABC-1"), None)
    assert jira.resolve_issue(10002) == (("10002", "ABC-2"), None)


def test_each_issue_is_requested_once(jira):
    for ref in ("ABC-1", "ABC-1", 10001, "10001", "ABC-1"):
        jira.resolve_issue(ref)
    # the key resolves the id too: a single request for the 5 lookups
    assert jira.get_issue.call_count == 1


def test_failures_are_kept_too(jira):
    assert jira.resolve_issue("NOPE-1") == (None, "Not Found")
    assert jira.resolve_issue("NOPE-1") == (None, "Not Found")
    assert jira.get_issue.call_count == 1


def test_populate_sets_both_id_and_key(jira):
    from_gtimelog = Worklog(None, "ABC-1", 60, DAY, "a")
    from_tempo = Worklog(10002, None, 60, DAY, "b")
    resolved, errors = jira.populate_issue_field([from_gtimelog, from_tempo])
    assert resolved == [from_gtimelog, from_tempo]
    assert (from_gtimelog.id, from_gtimelog.issue) == ("10001", "ABC-1")
    assert (from_tempo.id, from_tempo.issue) == ("10002", "ABC-2")
    assert not errors


def test_populate_sums_up_requests_per_distinct_issue(jira):
    logs = [Worklog(None, "ABC-1", 60, DAY, str(n)) for n in range(20)]
    logs += [Worklog(None, "ABC-2", 60, DAY, str(n)) for n in range(20)]
    jira.populate_issue_field(logs)
    assert jira.get_issue.call_count == 2


def test_populate_reports_unknown_issues_by_reason(jira):
    good = Worklog(None, "ABC-1", 60, DAY, "a")
    bad = Worklog(None, "NOPE-1", 60, DAY, "b")
    resolved, errors = jira.populate_issue_field([good, bad])
    assert resolved == [good]
    assert dict(errors) == {"Not Found": [bad]}
    assert bad.id is None


def test_repair_estimate_keeps_the_jira_path(jira):
    # a Jira installed under a path: the URL must not be relative to the root
    jira.jira_url = "https://jira.example.com/jira/"
    jira.get_issue = mock.Mock(
        return_value=response(
            fields={
                "timetracking": {
                    "originalEstimate": "2h",
                    "originalEstimateSeconds": 7200,
                    "timeSpentSeconds": 3600,
                }
            }
        )
    )
    jira.jira_session = mock.Mock()
    jira.repair_estimate("ABC-1")
    (url,), _kwargs = jira.jira_session.put.call_args
    assert url == "https://jira.example.com/jira/rest/api/latest/issue/ABC-1"
