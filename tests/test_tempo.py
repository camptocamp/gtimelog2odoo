# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import date, datetime
from unittest import mock

import pytest
import requests

from gtimelog2odoo.models import Worklog
from gtimelog2odoo.periods import DateWindow
from gtimelog2odoo.tempo import TempoClient

WEEK = DateWindow(datetime(2024, 1, 1), datetime(2024, 1, 7, 23, 59))


@pytest.fixture
def client():
    # bypass __init__, which logs in to Jira
    client = TempoClient.__new__(TempoClient)
    client.account_id = "acc"
    client.worklog_url = "https://tempo.example.com/worklogs/user/acc"
    client.worklog_create_url = "https://tempo.example.com/worklogs"
    client.tempo_session = mock.Mock()
    return client


def worklog():
    return Worklog(10, "ABC-1", 3600, date(2024, 1, 2), "work")


def test_create_worklog_returns_response_on_success(client):
    client.tempo_session.post.return_value = mock.Mock(ok=True)
    assert client.create_worklog(worklog()) is client.tempo_session.post.return_value


def test_create_worklog_raises_with_server_message_on_failure(client):
    client.tempo_session.post.return_value = mock.Mock(
        ok=False,
        status_code=403,
        text='{"errors":[{"message":"The timesheet status must be open"}]}',
    )
    with pytest.raises(Exception, match="403.*must be open"):
        client.create_worklog(worklog())


def test_submit_without_comment_sends_no_comment(client):
    client.timesheet_submit_url = "https://tempo.example.com/submit"
    client.tempo_session.post.return_value = mock.Mock()
    window = DateWindow(datetime(2024, 1, 1), datetime(2024, 1, 7, 23, 59))
    client.submit_timesheet(window, "a1", comment=None)
    assert "comment" not in client.tempo_session.post.call_args.kwargs["json"]


def test_init_builds_the_urls_and_the_auth_header(make_settings):
    settings = make_settings(tempo_url="https://api.tempo.io/4", tempo_api_token="tok")
    client = TempoClient(settings, "acc")
    assert client.worklog_create_url == "https://api.tempo.io/4/worklogs"
    assert client.timesheet_state_url == (
        "https://api.tempo.io/4/timesheet-approvals/user/acc"
    )
    assert client.timesheet_submit_url == (
        "https://api.tempo.io/4/timesheet-approvals/user/acc/submit"
    )
    assert client.tempo_session.headers["Authorization"] == "Bearer tok"


def test_get_worklogs_requests_the_window_with_paging(client):
    client.tempo_session.get.return_value = mock.Mock(
        status_code=200, json=lambda: {"results": []}
    )
    assert client.get_worklogs(WEEK) == []
    client.tempo_session.get.assert_called_once_with(
        "https://tempo.example.com/worklogs/user/acc",
        params={"from": "2024-01-01", "to": "2024-01-07", "offset": 0, "limit": 9999},
    )


def test_get_worklogs_raises_with_server_message_on_failure(client):
    client.tempo_session.get.return_value = mock.Mock(
        status_code=401, text="unauthorized"
    )
    with pytest.raises(Exception, match="401 unauthorized"):
        client.get_worklogs(WEEK)


def test_create_worklog_sends_the_worklog(client):
    client.tempo_session.post.return_value = mock.Mock(ok=True)
    client.create_worklog(worklog())
    client.tempo_session.post.assert_called_once_with(
        "https://tempo.example.com/worklogs",
        json={
            "issueId": 10,
            "authorAccountId": "acc",
            "description": "work",
            "startDate": "2024-01-02",
            "startTime": "02:00:00",
            "timeSpentSeconds": 3600,
        },
    )


def test_get_reviewers_returns_the_raw_results(client):
    client.timesheet_get_reviewers_url = "https://tempo.example.com/reviewers"
    client.tempo_session.get.return_value = mock.Mock(
        json=lambda: {"results": [{"accountId": "rev"}]}
    )
    assert client.get_reviewers() == [{"accountId": "rev"}]
    client.tempo_session.get.assert_called_once_with(
        "https://tempo.example.com/reviewers"
    )


def test_get_timesheet_state_returns_the_status_key(client):
    client.timesheet_state_url = "https://tempo.example.com/state"
    client.tempo_session.get.return_value = mock.Mock(
        json=lambda: {"status": {"key": "OPEN"}}
    )
    assert client.get_timesheet_state(WEEK) == "OPEN"
    client.tempo_session.get.assert_called_once_with(
        "https://tempo.example.com/state",
        params={"from": "2024-01-01", "to": "2024-01-07"},
    )


def test_get_timesheet_state_raises_when_tempo_refuses(client):
    client.timesheet_state_url = "https://tempo.example.com/state"
    client.tempo_session.get.return_value = mock.Mock(
        raise_for_status=mock.Mock(side_effect=requests.HTTPError("401 Unauthorized"))
    )
    with pytest.raises(requests.HTTPError, match="401"):
        client.get_timesheet_state(WEEK)


def test_submit_timesheet_sends_the_reviewer_and_comment(client):
    client.timesheet_submit_url = "https://tempo.example.com/submit"
    client.tempo_session.post.return_value = mock.Mock()
    assert client.submit_timesheet(WEEK, "rev", comment="see you monday") is True
    client.tempo_session.post.assert_called_once_with(
        "https://tempo.example.com/submit",
        params={"from": "2024-01-01", "to": "2024-01-07"},
        json={"reviewerAccountId": "rev", "comment": "see you monday"},
    )


def test_submit_timesheet_raises_when_tempo_refuses(client):
    client.timesheet_submit_url = "https://tempo.example.com/submit"
    client.tempo_session.post.return_value = mock.Mock(
        raise_for_status=mock.Mock(side_effect=requests.HTTPError("403 Forbidden"))
    )
    with pytest.raises(requests.HTTPError, match="403"):
        client.submit_timesheet(WEEK, "rev")
