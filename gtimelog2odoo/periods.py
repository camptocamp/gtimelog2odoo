# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from collections import namedtuple
from datetime import datetime, timedelta

DateWindow = namedtuple("DateWindow", "start stop")


def _parse_week(dtime):
    year, week, dow = dtime.isocalendar()
    return week, year


def parse_week(week=None, year=None):
    """Return the (week, year) to work on.

    Without `week`, this is the current ISO-8601 week.
    A positive `week` is used as it is, with `year`.
    A negative `week` is relative to the current one (`year` is ignored).
    """
    if week is None:
        return _parse_week(datetime.now())
    if week < 0:
        return _parse_week(datetime.now() + timedelta(weeks=week))
    return week, year


def date_range_for_week(weeknumber, yearnumber):
    weekstart = datetime.fromisocalendar(yearnumber, weeknumber, 1)
    weekstop = weekstart + timedelta(days=6, hours=23, minutes=59, seconds=59)
    return weekstart, weekstop
