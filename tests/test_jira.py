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


def test_repair_estimate_never_sets_a_negative_remaining(jira):
    jira.jira_url = "https://jira.example.com/"
    jira.get_issue = mock.Mock(
        return_value=response(
            fields={
                "timetracking": {
                    "originalEstimate": "1h",
                    "originalEstimateSeconds": 3600,
                    "timeSpentSeconds": 7200,
                }
            }
        )
    )
    jira.jira_session = mock.Mock()
    jira.repair_estimate("ABC-1")
    payload = jira.jira_session.put.call_args.kwargs["json"]["fields"]["timetracking"]
    assert payload["remainingEstimateSeconds"] == 0
    assert payload["remainingEstimate"] == "0s"


def test_repair_estimate_raises_when_the_issue_cannot_be_fetched(jira):
    jira.get_issue = mock.Mock(return_value=mock.Mock(ok=False))
    jira.jira_session = mock.Mock()
    with pytest.raises(Exception, match="Cannot fetch information for issue: ABC-1"):
        jira.repair_estimate("ABC-1")
    jira.jira_session.put.assert_not_called()


def test_repair_estimate_explains_a_missing_estimate_field(jira):
    jira.get_issue = mock.Mock(return_value=response(fields={"timetracking": {}}))
    jira.jira_session = mock.Mock()
    with pytest.raises(Exception, match="impossible to edit remaining estimate"):
        jira.repair_estimate("ABC-1")
    jira.jira_session.put.assert_not_called()


def test_get_issue_asks_for_the_given_fields():
    client = JiraClient.__new__(JiraClient)
    client.jira_url = "https://jira.example.com/"
    client.jira_session = mock.Mock()
    client.get_issue("ABC-1", "summary")
    client.jira_session.get.assert_called_once_with(
        "https://jira.example.com/rest/api/latest/issue/ABC-1",
        params={"fields": "summary"},
    )


def test_get_display_name_reads_the_user_resource():
    client = JiraClient.__new__(JiraClient)
    client.jira_session = mock.Mock()
    client.jira_session.get.return_value = mock.Mock(
        json=lambda: {"displayName": "Jane Doe"}
    )
    url = "https://jira.example.com/rest/api/3/user?accountId=acc-1"
    assert client.get_display_name(url) == "Jane Doe"
    client.jira_session.get.assert_called_once_with(url)


def test_init_logs_in_and_keeps_the_account_id(make_settings):
    settings = make_settings(jira_url="https://jira.example.com", jira_api_token="tok")
    with mock.patch("gtimelog2odoo.jira.requests.Session") as session_cls:
        session = session_cls.return_value
        session.get.return_value = response(accountId="acc-1")
        client = JiraClient(settings)
    # the trailing slash is added, so the relative API paths are kept
    assert client.jira_url == "https://jira.example.com/"
    assert client.account_id == "acc-1"
    assert client.jira_session is session
    session.get.assert_called_once_with("https://jira.example.com/rest/api/3/myself")


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (401, "authentication failed"),
        (403, "does not have permission"),
        (500, "Jira gave 500 status code"),
    ],
)
def test_init_reports_why_the_login_failed(make_settings, status, message):
    settings = make_settings(jira_api_token="tok")
    with mock.patch("gtimelog2odoo.jira.requests.Session") as session_cls:
        session_cls.return_value.get.return_value = response(status)
        with pytest.raises(Exception, match=message):
            JiraClient(settings)
