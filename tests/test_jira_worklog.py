from datetime import date
from unittest import mock

import pytest

from gtimelog2odoo.wrappers.jira_client import JiraClient
from gtimelog2odoo.wrappers.multi_log import MultiLog


@pytest.fixture
def client():
    # bypass __init__, which logs in to Jira
    client = JiraClient.__new__(JiraClient)
    client.account_id = "acc"
    client.worklog_create_url = "https://tempo.example.com/worklogs"
    client.tempo_session = mock.Mock()
    return client


def worklog():
    return MultiLog(10, "ABC-1", 3600, date(2024, 1, 2), "work")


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
