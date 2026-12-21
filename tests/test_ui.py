# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import date, datetime

import pytest

from gtimelog2odoo import ui
from gtimelog2odoo.models import Worklog
from gtimelog2odoo.sync import ApplyResult, Plan


class TestReport:
    def _logs(self):
        d = date(2024, 1, 1)
        return [
            Worklog(None, "ABC-1", 3600, d, "first"),
            Worklog(None, "ABC-1", 1800, d, "second"),
            Worklog(None, "ABC-2", 600, d, "third"),
        ]

    def test_report_create_and_delete(self, capsys):
        logs = self._logs()
        ui.report(Plan(to_create=logs[:2], to_delete=logs[2:]), show_attendances=False)
        out = capsys.readouterr().out
        assert "Create" in out and "Delete" in out
        assert "ABC-1" in out and "1h 00m : first" in out
        assert "0h 10m : third" in out
        assert "TO CHECK" not in out
        assert "Odoo Attendances" not in out

    def test_report_to_check(self, capsys):
        logs = self._logs()
        ui.report(Plan(errors={"bad format": logs[:2]}), show_attendances=False)
        out = capsys.readouterr().out
        assert "Not matching - TO CHECK" in out
        assert "bad format" in out
        # each entry tells which day it is about, to be easy to find back
        assert "2024-01-01 ABC-1 1h 00m : first" in out
        assert "2024-01-01 ABC-1 0h 30m : second" in out

    def test_report_attendances(self, capsys):
        att = [
            (datetime(2024, 1, 1, 9), datetime(2024, 1, 1, 12)),
            (datetime(2024, 1, 1, 13), None),
        ]
        ui.report(Plan(attendances=att))
        out = capsys.readouterr().out
        assert "Odoo Attendances" in out
        assert "09:00:00 → 12:00:00" in out
        assert "13:00:00 → None" in out

    def test_report_parse_errors(self, capsys):
        ui.report(Plan(parse_errors=["bad entry"]), show_attendances=False)
        assert "bad entry" in capsys.readouterr().out

    def test_report_result(self, capsys):
        result = ApplyResult(
            repair_errors=["cannot repair ABC-1"],
            attendances_not_removed=[3],
            attendances_refused=[(datetime(2024, 1, 1, 9), None)],
        )
        ui.report_result(result)
        out = capsys.readouterr().out
        assert "cannot repair ABC-1" in out
        assert "invoicing period probably closed" in out
        assert "Error updating attendance for 2024-01-01 09:00:00 to None" in out


class TestPrompts:
    @pytest.mark.parametrize(
        "answer, expected",
        [
            ("y", True),
            ("YES", True),
            ("sure", True),
            ("n", False),
            ("", False),
            ("whatever", False),
        ],
    )
    def test_ask_confirmation(self, monkeypatch, answer, expected):
        monkeypatch.setattr("builtins.input", lambda *_: answer)
        assert ui.ask_confirmation() is expected

    @pytest.mark.parametrize(
        "answer, expected",
        [
            ("", True),
            ("y", True),
            ("n", False),
            ("no", False),
        ],
    )
    def test_ask_submit_timesheet(self, monkeypatch, answer, expected):
        monkeypatch.setattr("builtins.input", lambda *_: answer)
        assert ui.ask_submit_timesheet() is expected

    def test_select_reviewer_retries_until_valid(self, monkeypatch):
        reviewers = {"1": {"name": "A"}, "2": {"name": "B"}}
        answers = iter(["9", "x", "2"])
        monkeypatch.setattr("builtins.input", lambda *_: next(answers))
        assert ui.select_reviewer(reviewers) == {"name": "B"}

    def test_request_comment(self, monkeypatch):
        monkeypatch.setattr("builtins.input", lambda *_: "hello")
        assert ui.request_comment() == "hello"


class TestMessages:
    def test_info_is_surrounded_by_blank_lines(self, capsys):
        ui.info("hello")
        assert capsys.readouterr().out == "\nhello\n\n"

    def test_warn(self, capsys):
        ui.warn("careful")
        assert capsys.readouterr().out == "careful\n"
