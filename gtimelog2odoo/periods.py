# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from collections import namedtuple
from datetime import datetime, timedelta

DateWindow = namedtuple("DateWindow", "start stop")


def _parse_week(dtime):
    year, week, dow = dtime.isocalendar()
    return week, year


def parse_week(args=None):
    """Parse week number and return week and year.

    Use weeknumber as ISO-8601 week if positive.
    If negative, get relative week from current one.
    """
    if not args:
        week, year = _parse_week(datetime.now())
    elif args.week < 0:
        in_past = datetime.now() + timedelta(weeks=args.week)
        week, year = _parse_week(in_past)
    else:
        week, year = args.week, args.year
    return week, year


def date_range_for_week(weeknumber, yearnumber):
    weekstart = datetime.fromisocalendar(yearnumber, weeknumber, 1)
    weekstop = weekstart + timedelta(days=6, hours=23, minutes=59, seconds=59)
    return weekstart, weekstop
