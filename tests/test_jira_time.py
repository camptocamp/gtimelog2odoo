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
        (5 * 8 * 3600, "1w"),
        (9 * 8 * 3600 + 300, "1w 4d 5m"),
    ],
)
def test_convert_seconds_to_jira_time(seconds, expected):
    assert convert(seconds) == expected
