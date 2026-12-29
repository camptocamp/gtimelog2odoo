# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import datetime, timedelta, timezone
from unittest import mock

import odoorpc
import pytest

from gtimelog2odoo.odoo import OdooClient
from gtimelog2odoo.periods import DateWindow

WINDOW = DateWindow(datetime(2024, 1, 1), datetime(2024, 1, 7, 23, 59, 59))


@pytest.fixture
def odoo():
    # bypass __init__, which logs in to Odoo
    client = OdooClient.__new__(OdooClient)
    client._attendance_default = {"employee_id": 7}
    client.client = mock.MagicMock()
    client.attendance = client.client.env["hr.attendance"]
    return client


def test_drop_attendances_searches_the_window_for_the_employee(odoo):
    odoo.attendance.search.return_value = []
    assert odoo.drop_attendances(WINDOW) == []
    domain = odoo.attendance.search.call_args[0][0]
    assert ("employee_id", "=", 7) in domain
    assert ("check_in", ">=", WINDOW.start.isoformat()) in domain
    odoo.attendance.unlink.assert_not_called()


def test_drop_attendances_removes_all_at_once(odoo):
    odoo.attendance.search.return_value = [1, 2]
    assert odoo.drop_attendances(WINDOW) == []
    odoo.attendance.unlink.assert_called_once_with([1, 2])


def test_drop_attendances_falls_back_to_one_by_one(odoo):
    odoo.attendance.search.return_value = [1, 2, 3]

    def unlink(ids):
        if ids == 2 or isinstance(ids, list):
            raise odoorpc.error.RPCError("period closed")

    odoo.attendance.unlink.side_effect = unlink
    assert odoo.drop_attendances(WINDOW) == [2]


def test_init_logs_in_and_reads_the_uid(make_settings):
    settings = make_settings(
        odoo_url="https://odoo.example.com/",
        odoo_protocol="jsonrpc+ssl",
        odoo_port="443",
        odoo_db="db",
        odoo_user="me",
        odoo_password="pw",
    )
    with mock.patch("gtimelog2odoo.odoo.odoorpc") as odoorpc_module:
        client = OdooClient(settings)
    odoorpc_module.ODOO.assert_called_once_with(
        host="odoo.example.com", protocol="jsonrpc+ssl", port="443"
    )
    odoo_connection = odoorpc_module.ODOO.return_value
    odoo_connection.login.assert_called_once_with(db="db", login="me", password="pw")
    assert client._uid is odoo_connection.env.uid


def test_tz_offset_is_the_local_utc_offset():
    local_tz = timezone(timedelta(hours=2))
    with mock.patch("gtimelog2odoo.odoo.get_localzone", return_value=local_tz):
        assert OdooClient._get_tz_offset() == 7200


def test_attendance_defaults_are_read_once(odoo):
    odoo._attendance_default = None
    odoo.client.env["hr.attendance"].default_get.return_value = {"employee_id": 7}
    assert odoo._attendance_defaults() == {"employee_id": 7}
    assert odoo._attendance_defaults() == {"employee_id": 7}
    odoo.client.env["hr.attendance"].default_get.assert_called_once_with(
        ["employee_id"]
    )


@mock.patch.object(OdooClient, "_get_tz_offset", return_value=3600)
def test_create_attendance_converts_to_utc(_tz, odoo):
    ok = odoo.create_attendance(datetime(2024, 1, 2, 9), datetime(2024, 1, 2, 12))
    assert ok is True
    odoo.attendance.create.assert_called_once_with(
        {
            "employee_id": 7,
            "check_in": "2024-01-02 08:00:00",
            "check_out": "2024-01-02 11:00:00",
        }
    )


@mock.patch.object(OdooClient, "_get_tz_offset", return_value=0)
def test_create_attendance_without_check_out(_tz, odoo):
    assert odoo.create_attendance(datetime(2024, 1, 2, 9), None)
    assert odoo.attendance.create.call_args[0][0]["check_out"] is None


@mock.patch.object(OdooClient, "_get_tz_offset", return_value=0)
def test_create_attendance_reports_refusal(_tz, odoo):
    odoo.attendance.create.side_effect = odoorpc.error.RPCError("no")
    assert odoo.create_attendance(datetime(2024, 1, 2, 9), None) is False
