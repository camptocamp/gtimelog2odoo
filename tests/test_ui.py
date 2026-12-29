# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

import io
from datetime import date, datetime

import pytest
from rich.console import Console

from gtimelog2odoo import ui
from gtimelog2odoo.models import Worklog
from gtimelog2odoo.periods import DateWindow
from gtimelog2odoo.sync import ApplyResult, Plan, WeekSummary


@pytest.fixture
def out(monkeypatch):
    """Capture what `ui` writes to its console, as plain text."""
    buffer = io.StringIO()
    monkeypatch.setattr(
        ui, "console", Console(file=buffer, width=120, color_system=None)
    )
    return buffer


class TestReport:
    def _logs(self):
        d = date(2024, 1, 1)
        return [
            Worklog(None, "ABC-1", 3600, d, "first"),
            Worklog(None, "ABC-1", 1800, d, "second"),
            Worklog(None, "ABC-2", 600, d, "third"),
        ]

    def test_report_create_and_delete(self, out):
        logs = self._logs()
        ui.report(Plan(to_create=logs[:2], to_delete=logs[2:]), show_attendances=False)
        text = out.getvalue()
        assert "Create in Tempo (2)" in text and "Delete from Tempo (1)" in text
        assert "Mon 01 Jan" in text and "(1h 30m)" in text  # day total
        assert "ABC-1" in text and "1h 00m" in text and "first" in text
        assert "0h 10m" in text and "third" in text
        assert "2 to create · 1 to delete · 0 to check" in text
        assert "To check" not in text
        assert "Odoo attendances" not in text

    def test_report_to_check(self, out):
        logs = self._logs()
        ui.report(Plan(errors={"bad format": logs[:2]}), show_attendances=False)
        text = out.getvalue()
        assert "To check" in text and "bad format" in text
        # each entry tells which day it is about, to be easy to find back
        assert "2024-01-01  ABC-1  1h 00m : first" in text
        assert "2024-01-01  ABC-1  0h 30m : second" in text
        assert "0 to create · 0 to delete · 2 to check" in text

    def test_worklogs_are_sorted_by_day_then_issue_key(self, out):
        day1, day2 = date(2024, 1, 1), date(2024, 1, 2)
        logs = [
            Worklog(None, "BSDEV-42", 60, day2, "d2-42"),
            Worklog(None, "BSDEV-7", 60, day2, "d2-7"),
            Worklog(None, "ABC-100", 60, day2, "d2-abc"),
            Worklog(None, "BSDEV-42", 60, day1, "d1-42-first"),
            Worklog(None, "BSDEV-42", 60, day1, "d1-42-second"),
            Worklog(None, "BSDEV-7", 60, day1, "d1-7"),
        ]
        ui.report(Plan(to_create=logs), show_attendances=False)
        text = out.getvalue()
        order = [
            "d1-7",
            "d1-42-first",  # same day and issue: gtimelog order is kept
            "d1-42-second",
            "d2-abc",
            "d2-7",
            "d2-42",
        ]
        positions = [text.index(comment) for comment in order]
        assert positions == sorted(positions)

    def test_entries_to_check_are_sorted_too(self, out):
        errors = {
            "Not Found": [
                Worklog(None, "B-2", 60, date(2024, 1, 2), "later"),
                Worklog(None, "B-10", 60, date(2024, 1, 1), "tenth"),
                Worklog(None, "B-2", 60, date(2024, 1, 1), "second"),
            ]
        }
        ui.report(Plan(errors=errors), show_attendances=False)
        text = out.getvalue()
        assert text.index("second") < text.index("tenth") < text.index("later")

    def test_report_attendances(self, out):
        att = [
            (datetime(2024, 1, 1, 9), datetime(2024, 1, 1, 12)),
            (datetime(2024, 1, 1, 13), None),
        ]
        ui.report(Plan(attendances=att))
        text = out.getvalue()
        assert "Odoo attendances" in text
        assert "09:00" in text and "12:00" in text and "3h 00m" in text
        assert "13:00" in text and "still running" in text

    def test_attendances_can_be_hidden(self, out):
        att = [(datetime(2024, 1, 1, 9), None)]
        ui.report(Plan(attendances=att), show_attendances=False)
        assert "Odoo attendances" not in out.getvalue()

    def test_nothing_to_report(self, out):
        ui.report(Plan())
        assert out.getvalue() == ""

    def test_markup_in_entries_is_not_interpreted(self, out):
        log = Worklog(None, "ABC-1", 60, date(2024, 1, 1), "fix [bold]things[/bold]")
        ui.report(Plan(to_create=[log]), show_attendances=False)
        assert "fix [bold]things[/bold]" in out.getvalue()

    def test_report_parse_errors(self, out):
        ui.report(Plan(parse_errors=["bad entry"]), show_attendances=False)
        assert "! bad entry" in out.getvalue()

    def test_header(self, out):
        ui.header(DateWindow(datetime(2024, 1, 1), datetime(2024, 1, 7, 23, 59, 59)))
        assert "week 1 / 2024 · 01 Jan → 07 Jan" in out.getvalue()

    def test_report_result(self, out):
        result = ApplyResult(
            worklogs_created=3,
            worklogs_deleted=1,
            attendances_created=2,
            repair_errors=["cannot repair ABC-1"],
            attendances_not_removed=[3],
            attendances_refused=[(datetime(2024, 1, 1, 9), None)],
        )
        ui.report_result(result)
        text = out.getvalue()
        assert (
            "✔ 3 worklogs created   1 worklogs deleted   2 attendances pushed" in text
        )
        assert "! cannot repair ABC-1" in text
        assert "invoicing period probably closed" in text
        assert "Error updating attendance for 2024-01-01 09:00:00 to None" in text

    def test_report_result_with_nothing_done(self, out):
        ui.report_result(ApplyResult())
        assert out.getvalue() == ""


class TestPrompts:
    @pytest.mark.parametrize(
        "answer, expected",
        [("y", True), ("Y", True), ("n", False), ("", False)],
    )
    def test_ask_confirmation(self, monkeypatch, out, answer, expected):
        monkeypatch.setattr("builtins.input", lambda *_: answer)
        assert ui.ask_confirmation() is expected
        assert "Apply these changes?" in out.getvalue()

    @pytest.mark.parametrize(
        "answer, expected",
        [("", True), ("y", True), ("n", False)],
    )
    def test_ask_submit_timesheet(self, monkeypatch, out, answer, expected):
        monkeypatch.setattr("builtins.input", lambda *_: answer)
        assert ui.ask_submit_timesheet() is expected

    def test_invalid_answers_are_asked_again(self, monkeypatch, out):
        answers = iter(["maybe", "y"])
        monkeypatch.setattr("builtins.input", lambda *_: next(answers))
        assert ui.ask_confirmation() is True

    def test_select_reviewer_retries_until_valid(self, monkeypatch, out):
        reviewers = {"1": {"name": "Alice"}, "2": {"name": "Bob"}}
        answers = iter(["9", "x", "2"])
        monkeypatch.setattr("builtins.input", lambda *_: next(answers))
        assert ui.select_reviewer(reviewers) == {"name": "Bob"}
        assert "[1] Alice" in out.getvalue() and "[2] Bob" in out.getvalue()

    def test_request_comment(self, monkeypatch, out):
        monkeypatch.setattr("builtins.input", lambda *_: "hello")
        assert ui.request_comment() == "hello"

    def test_request_comment_can_be_empty(self, monkeypatch, out):
        monkeypatch.setattr("builtins.input", lambda *_: "")
        assert ui.request_comment() == ""


class TestMessages:
    def test_info_is_surrounded_by_blank_lines(self, out):
        ui.info("hello")
        assert out.getvalue() == "\nhello\n\n"

    def test_info_does_not_interpret_markup(self, out):
        ui.info("tempo_reviewer_id = [abc]")
        assert "tempo_reviewer_id = [abc]" in out.getvalue()

    def test_warn(self, out):
        ui.warn("careful")
        assert out.getvalue() == "! careful\n"

    def test_success(self, out):
        ui.success("done")
        assert out.getvalue() == "✔ done\n"


class TestSummary:
    WINDOW = DateWindow(datetime(2024, 1, 1), datetime(2024, 1, 7, 23, 59, 59))

    def test_one_block_per_week(self, out):
        logs = [
            Worklog(None, "ABC-1", 3600, date(2024, 1, 1), "a"),
            Worklog(None, "ABC-2", 1800, date(2024, 1, 1), "b"),
            Worklog(None, "ABC-1", 600, date(2024, 1, 3), "c"),
        ]
        ui.report_summary(
            [
                WeekSummary(self.WINDOW, logs, "APPROVED"),
                WeekSummary(self.WINDOW, [], "OPEN"),
            ]
        )
        text = out.getvalue()
        assert "Week 1 / 2024" in text and "01 Jan → 07 Jan" in text
        assert "Mon 01 Jan   1h 30m" in text
        assert "Wed 03 Jan   0h 10m" in text
        assert "Total        1h 40m" in text
        assert "Timesheet week 1 is in state APPROVED" in text
        assert "Timesheet week 1 is in state OPEN" in text

    def test_durations_end_in_the_same_column(self, out):
        logs = [
            Worklog(None, "ABC-1", 3 * 3600 + 300, date(2024, 1, 1), "a"),
            Worklog(None, "ABC-1", 12 * 3600, date(2024, 1, 2), "b"),
        ]
        ui.report_summary([WeekSummary(self.WINDOW, logs, "OPEN")])
        lines = out.getvalue().splitlines()
        day1 = next(line for line in lines if "Mon 01 Jan" in line)
        day2 = next(line for line in lines if "Tue 02 Jan" in line)
        total = next(line for line in lines if "Total" in line)
        assert day2.endswith("12h 00m") and day1.endswith(" 3h 05m")
        assert len(day1) == len(day2) == len(total)


class TestTempo:
    WINDOW = DateWindow(datetime(2024, 1, 1), datetime(2024, 1, 7, 23, 59, 59))

    def test_worklogs_with_total_and_timesheet_state(self, out):
        logs = [
            Worklog(None, "ABC-1", 3600, date(2024, 1, 2), "first"),
            Worklog(None, "ABC-2", 1800, date(2024, 1, 2), "second"),
        ]
        ui.report_tempo(logs, {}, self.WINDOW, "OPEN")
        text = out.getvalue()
        assert "Found in Tempo (2)" in text
        assert "ABC-1" in text and "first" in text and "second" in text
        assert "Total 1h 30m" in text
        assert "Timesheet week 1 is in state OPEN" in text

    def test_no_worklogs(self, out):
        ui.report_tempo([], {}, self.WINDOW, "APPROVED")
        text = out.getvalue()
        assert "No worklogs in Tempo for this week." in text
        assert "Total" not in text
        assert "Timesheet week 1 is in state APPROVED" in text

    def test_unresolved_worklogs_are_listed(self, out):
        logs = [Worklog(None, "bad", 3600, date(2024, 1, 2), "lost")]
        ui.report_tempo([], {"unknown issue": logs}, self.WINDOW, "OPEN")
        text = out.getvalue()
        assert "To check" in text and "unknown issue" in text
