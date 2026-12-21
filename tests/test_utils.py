from datetime import date, datetime

import pytest
from freezegun import freeze_time

from gtimelog2odoo.exporter import DateWindow, Utils


class TestParseWeek:
    def test_positive_week_is_used_as_is(self, make_args):
        assert Utils.parse_week(make_args(week=12, year=2023)) == (12, 2023)

    @freeze_time("2024-03-20")  # Wednesday, ISO week 12
    def test_negative_week_is_relative_to_now(self, make_args):
        assert Utils.parse_week(make_args(week=-1, year=1999)) == (11, 2024)

    @freeze_time("2024-01-10")  # ISO week 02
    def test_negative_week_crossing_year_boundary(self, make_args):
        assert Utils.parse_week(make_args(week=-3, year=1999)) == (51, 2023)


class TestCurrentWeek:
    @freeze_time("2024-03-20")
    def test_parse_week_without_args_is_current_iso_week(self):
        assert Utils.parse_week() == (12, 2024)

    @freeze_time("2021-01-01")  # Friday, belongs to ISO week 53 of 2020
    def test_iso_year_differs_from_calendar_year(self):
        assert Utils.parse_week() == (53, 2020)


class TestDateRangeForWeek:
    def test_starts_on_monday_ends_on_sunday(self):
        start, stop = Utils.date_range_for_week(1, 2024)
        assert start == datetime(2024, 1, 1, 0, 0, 0)
        assert start.weekday() == 0
        assert stop == datetime(2024, 1, 7, 23, 59, 59)

    def test_week_number_is_iso8601(self):
        start, _ = Utils.date_range_for_week(12, 2024)
        assert start.date() == date(2024, 3, 18)

    def test_iso_week_one_can_start_in_previous_year(self):
        start, _ = Utils.date_range_for_week(1, 2025)
        assert start.date() == date(2024, 12, 30)

    def test_iso_week_one_can_start_after_january_first(self):
        start, _ = Utils.date_range_for_week(1, 2021)
        assert start.date() == date(2021, 1, 4)


class TestParseConfig:
    def test_missing_file(self, make_args, tmp_path):
        args = make_args(config=str(tmp_path / "nope"))
        with pytest.raises(Exception, match="does not exist"):
            Utils.parse_config(args)

    def test_missing_section(self, make_args, config_file):
        args = make_args(config=config_file("[other]\na = 1\n"))
        with pytest.raises(Exception, match=r"\[gtimelog_exporter\]"):
            Utils.parse_config(args)

    def test_missing_mandatory_fields(self, make_args, config_file):
        body = "[gtimelog_exporter]\njira_url = x\n"
        args = make_args(config=config_file(body))
        with pytest.raises(Exception, match="mandatory"):
            Utils.parse_config(args)

    def test_odoo_fields_required_by_default(self, make_args, config_file):
        body = (
            "[gtimelog_exporter]\njira_url = x\ntempo_url = y\njira_account_email = z\n"
        )
        args = make_args(config=config_file(body))
        with pytest.raises(Exception, match="mandatory"):
            Utils.parse_config(args)

    def test_no_attendance_flag_drops_odoo_requirement(self, make_args, config_file):
        body = (
            "[gtimelog_exporter]\njira_url = x\ntempo_url = y\njira_account_email = z\n"
        )
        args = make_args(config=config_file(body), no_attendance=True)
        assert Utils.parse_config(args)["jira_url"] == "x"

    def test_no_attendance_config_option_drops_odoo_requirement(
        self, make_args, config_file
    ):
        body = (
            "[gtimelog_exporter]\njira_url = x\ntempo_url = y\n"
            "jira_account_email = z\nno_attendance = 1\n"
        )
        args = make_args(config=config_file(body))
        assert Utils.parse_config(args)["no_attendance"] == "1"

    def test_full_config(self, make_args, config_file):
        args = make_args(config=config_file(), week=1, year=2024)
        result = Utils.parse_config(args)
        assert result["jira_url"] == "https://jira.example.com/"
        assert result["odoo_db"] == "db"
        assert result["date_window"] == DateWindow(
            datetime(2024, 1, 1), datetime(2024, 1, 7, 23, 59, 59)
        )
        assert "tz_offset" not in result  # computed by OdooClient now

    def test_aliases_keep_their_case(self, make_args, config_file):
        result = Utils.parse_config(make_args(config=config_file()))
        assert result["aliases"] == {"My-Alias": "ABC-42"}

    def test_no_aliases_section(self, make_args, config_file):
        body = (
            "[gtimelog_exporter]\njira_url = x\ntempo_url = y\n"
            "jira_account_email = z\nodoo_url = a\nodoo_db = b\n"
            "odoo_user = c\n"
        )
        result = Utils.parse_config(make_args(config=config_file(body)))
        assert result["aliases"] == {}


class TestReport:
    def _logs(self):
        from gtimelog2odoo.wrappers.multi_log import MultiLog

        d = date(2024, 1, 1)
        return [
            MultiLog(None, "ABC-1", 3600, d, "first"),
            MultiLog(None, "ABC-1", 1800, d, "second"),
            MultiLog(None, "ABC-2", 600, d, "third"),
        ]

    def test_report_create_and_delete(self, capsys):
        logs = self._logs()
        Utils.report(logs[:2], logs[2:], {})
        out = capsys.readouterr().out
        assert "Create" in out and "Delete" in out
        assert "ABC-1" in out and "1h 00m : first" in out
        assert "0h 10m : third" in out
        assert "TO CHECK" not in out
        assert "Odoo Attendances" not in out

    def test_report_to_check(self, capsys):
        logs = self._logs()
        Utils.report([], [], {"bad format": logs[:2]})
        out = capsys.readouterr().out
        assert "Not matching - TO CHECK" in out
        assert "bad format : ABC-1, ABC-1" in out

    def test_report_attendances(self, capsys):
        att = [
            (datetime(2024, 1, 1, 9), datetime(2024, 1, 1, 12)),
            (datetime(2024, 1, 1, 13), None),
        ]
        Utils.report([], [], {}, att)
        out = capsys.readouterr().out
        assert "Odoo Attendances" in out
        assert "09:00:00 → 12:00:00" in out
        assert "13:00:00 → None" in out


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
        assert Utils.ask_confirmation() is expected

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
        assert Utils.ask_submit_timesheet() is expected

    def test_select_reviewer_retries_until_valid(self, monkeypatch):
        reviewers = {"1": {"name": "A"}, "2": {"name": "B"}}
        answers = iter(["9", "x", "2"])
        monkeypatch.setattr("builtins.input", lambda *_: next(answers))
        assert Utils.select_reviewer(reviewers) == {"name": "B"}

    def test_request_comment(self, monkeypatch):
        monkeypatch.setattr("builtins.input", lambda *_: "hello")
        assert Utils.request_comment() == "hello"
