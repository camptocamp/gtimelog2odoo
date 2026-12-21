# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import date, datetime

from freezegun import freeze_time

from gtimelog2odoo.periods import date_range_for_week, parse_week


class TestParseWeek:
    def test_positive_week_is_used_as_is(self, make_args):
        assert parse_week(make_args(week=12, year=2023)) == (12, 2023)

    @freeze_time("2024-03-20")  # Wednesday, ISO week 12
    def test_negative_week_is_relative_to_now(self, make_args):
        assert parse_week(make_args(week=-1, year=1999)) == (11, 2024)

    @freeze_time("2024-01-10")  # ISO week 02
    def test_negative_week_crossing_year_boundary(self, make_args):
        assert parse_week(make_args(week=-3, year=1999)) == (51, 2023)


class TestCurrentWeek:
    @freeze_time("2024-03-20")
    def test_parse_week_without_args_is_current_iso_week(self):
        assert parse_week() == (12, 2024)

    @freeze_time("2021-01-01")  # Friday, belongs to ISO week 53 of 2020
    def test_iso_year_differs_from_calendar_year(self):
        assert parse_week() == (53, 2020)


class TestDateRangeForWeek:
    def test_starts_on_monday_ends_on_sunday(self):
        start, stop = date_range_for_week(1, 2024)
        assert start == datetime(2024, 1, 1, 0, 0, 0)
        assert start.weekday() == 0
        assert stop == datetime(2024, 1, 7, 23, 59, 59)

    def test_week_number_is_iso8601(self):
        start, _ = date_range_for_week(12, 2024)
        assert start.date() == date(2024, 3, 18)

    def test_iso_week_one_can_start_in_previous_year(self):
        start, _ = date_range_for_week(1, 2025)
        assert start.date() == date(2024, 12, 30)

    def test_iso_week_one_can_start_after_january_first(self):
        start, _ = date_range_for_week(1, 2021)
        assert start.date() == date(2021, 1, 4)
