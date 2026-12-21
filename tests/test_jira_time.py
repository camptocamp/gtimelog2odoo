# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

import pytest

from gtimelog2odoo.jira import JiraClient

convert = JiraClient.convert_seconds_to_jira_time


@pytest.mark.parametrize(
    "seconds, expected",
    [
        (0, "0s"),
        (30, "0s"),
        (60, "1m"),
        (3600, "1h"),
        (5400, "1h 30m"),
        (7 * 3600 + 59 * 60, "7h 59m"),
        (8 * 3600, "1d"),
        (16 * 3600, "2d"),
    ],
)
def test_convert_seconds_to_jira_time(seconds, expected):
    assert convert(seconds) == expected


@pytest.mark.xfail(
    strict=True,
    reason="known bug: days are computed from the total, not the remainder "
    "after weeks, so 1 week gives '1w 5d'",
)
def test_convert_one_week():
    assert convert(5 * 8 * 3600) == "1w"
