# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest import mock

import pytest
from freezegun import freeze_time

from gtimelog2odoo.gtimelog import GtimelogParser
from gtimelog2odoo.periods import DateWindow

WINDOW = DateWindow(datetime(2024, 1, 1), datetime(2024, 1, 7, 23, 59, 59))


def entry(start, minutes, text):
    """Build a gtimelog window entry: (start, stop, duration, tags, text)."""
    start = datetime(2024, 1, 2) + timedelta(hours=start[0], minutes=start[1])
    duration = timedelta(minutes=minutes)
    return (start, start + duration, duration, [], text)


@pytest.fixture
def parse(make_settings):
    def _parse(entries, **config):
        window = SimpleNamespace(all_entries=lambda: iter(entries))
        with (
            mock.patch("gtimelog2odoo.gtimelog.Settings"),
            mock.patch("gtimelog2odoo.gtimelog.TimeLog") as timelog,
        ):
            timelog.return_value.window_for.return_value = window
            parser = GtimelogParser(make_settings(**config))
            result = parser.get_entries(WINDOW)
        return parser, timelog, result

    return _parse


def test_window_is_requested_from_timelog(parse):
    _, timelog, _ = parse([])
    timelog.return_value.window_for.assert_called_once_with(WINDOW.start, WINDOW.stop)


def test_standard_entry(parse):
    _, _, (attendances, logs, _errors) = parse(
        [entry((9, 0), 90, "ABC-1: do things | a comment")]
    )
    assert len(logs) == 1
    log = logs[0]
    assert (log.issue, log.duration, log.date, log.comment) == (
        "ABC-1",
        5400,
        date(2024, 1, 2),
        "do things",
    )
    assert log.id is None
    assert attendances == [(datetime(2024, 1, 2, 9), datetime(2024, 1, 2, 10, 30))]


def test_description_may_contain_colons(parse):
    _, _, (_, logs, _errors) = parse([entry((9, 0), 10, "ABC-1: fix: the thing")])
    assert logs[0].comment == "fix: the thing"


@pytest.mark.parametrize(
    "text",
    [
        "no delimiter here",
        "ABC-1:",
        ": only description",
    ],
)
def test_malformed_entries_are_skipped_but_counted_as_attendance(parse, text):
    _, _, (attendances, logs, errors) = parse([entry((9, 0), 10, text)])
    assert logs == []
    assert len(attendances) == 1
    assert errors == [
        f"Entry must be in the format `task: description | comment`. Got {text}"
    ]


@pytest.mark.parametrize(
    "text",
    [
        "lunch **",
        "arrive",
        "arrived",
        "start",
        "  start  ",
    ],
)
def test_skipped_entries_have_no_log_and_no_attendance(parse, text):
    _, _, (attendances, logs, errors) = parse([entry((9, 0), 10, text)])
    assert logs == [] and attendances == [] and errors == []


def test_contiguous_entries_merge_into_one_attendance(parse):
    _, _, (attendances, logs, _errors) = parse(
        [
            entry((9, 0), 60, "ABC-1: one"),
            entry((10, 0), 60, "ABC-2: two"),
        ]
    )
    assert len(logs) == 2
    assert attendances == [(datetime(2024, 1, 2, 9), datetime(2024, 1, 2, 11))]


def test_gap_makes_separate_attendances(parse):
    _, _, (attendances, _, _errors) = parse(
        [
            entry((9, 0), 60, "ABC-1: one"),
            entry((11, 0), 60, "ABC-2: two"),
        ]
    )
    assert len(attendances) == 2


def test_skipped_entry_breaks_attendance_continuity(parse):
    _, _, (attendances, _, _errors) = parse(
        [
            entry((9, 0), 60, "ABC-1: one"),
            entry((10, 0), 60, "lunch **"),
            entry((11, 0), 60, "ABC-2: two"),
        ]
    )
    assert len(attendances) == 2


def test_alias_overrides_issue(parse):
    _, _, (_, logs, _errors) = parse(
        [entry((9, 0), 10, "my-alias: stuff")], aliases={"my-alias": "XYZ-9"}
    )
    assert logs[0].issue == "XYZ-9"


def test_categorized_format(parse):
    parser, _, (_, logs, _errors) = parse(
        [entry((9, 0), 10, "dev: ABC-1 do things | note")], line_format="categorized"
    )
    assert parser.delimiter == " "
    assert (logs[0].issue, logs[0].comment) == ("ABC-1", "do things")


def test_categorized_format_category_is_optional(parse):
    _, _, (_, logs, _errors) = parse(
        [entry((9, 0), 10, "ABC-1 do things")], line_format="categorized"
    )
    assert (logs[0].issue, logs[0].comment) == ("ABC-1", "do things")


def test_default_format_strings(parse):
    parser, _, _ = parse([])
    assert parser.delimiter == ":"
    assert parser.line_format_str.startswith("task:")


@freeze_time("2024-01-02 15:00")
def test_dangling_attendance_for_today(parse):
    _, _, (attendances, _, _errors) = parse([entry((9, 0), 60, "ABC-1: one")])
    assert attendances == [(datetime(2024, 1, 2, 9), None)]


@freeze_time("2024-01-05 15:00")
def test_no_dangling_attendance_for_past_days(parse):
    _, _, (attendances, _, _errors) = parse([entry((9, 0), 60, "ABC-1: one")])
    assert attendances[0][1] == datetime(2024, 1, 2, 10)


def test_categorized_format_error_message(parse):
    _, _, (_, logs, errors) = parse(
        [entry((9, 0), 10, "dev: nodescription")], line_format="categorized"
    )
    assert logs == []
    assert errors == [
        "Entry must be in the format `category: task description | comment`. "
        "Got dev: nodescription"
    ]
