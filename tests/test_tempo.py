# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import date, datetime
from unittest import mock

import pytest
import requests

from gtimelog2odoo.models import Worklog
from gtimelog2odoo.periods import DateWindow
from gtimelog2odoo.tempo import TempoClient


@pytest.fixture
def client():
    # bypass __init__, which logs in to Jira
    client = TempoClient.__new__(TempoClient)
    client.account_id = "acc"
    client.worklogs_url = "https://tempo.example.com/worklogs"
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


def test_get_worklogs_keeps_the_tempo_worklog_id(client):
    client.tempo_session.get.return_value = mock.Mock(
        status_code=200,
        json=lambda: {
            "results": [
                {
                    "tempoWorklogId": 777,
                    "issue": {"id": 10},
                    "timeSpentSeconds": 3600,
                    "startDate": "2024-01-02",
                    "description": "work",
                }
            ]
        },
    )
    window = DateWindow(datetime(2024, 1, 1), datetime(2024, 1, 7, 23, 59))
    (log,) = client.get_worklogs(window)
    assert (log.id, log.tempo_id) == (10, 777)


def test_delete_worklog_uses_the_tempo_worklog_id(client):
    client.tempo_session.delete.return_value = mock.Mock()
    worklog = Worklog(10, "ABC-1", 3600, date(2024, 1, 2), "work", tempo_id=777)
    client.delete_worklog(worklog)
    client.tempo_session.delete.assert_called_once_with(
        "https://tempo.example.com/worklogs/777"
    )


def test_delete_worklog_raises_when_tempo_refuses(client):
    client.tempo_session.delete.return_value = mock.Mock(
        raise_for_status=mock.Mock(side_effect=requests.HTTPError("403 Forbidden"))
    )
    worklog = Worklog(10, "ABC-1", 3600, date(2024, 1, 2), "work", tempo_id=777)
    with pytest.raises(requests.HTTPError, match="403"):
        client.delete_worklog(worklog)
