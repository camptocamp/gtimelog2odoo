# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

"""The use cases: compare gtimelog with Tempo, apply the difference, submit.

Nothing here prints or prompts: everything is returned to the caller.
"""

from dataclasses import dataclass, field
from datetime import timedelta

from .odoo import OdooClient
from .periods import DateWindow


@dataclass
class Plan:
    """What has to be done to make Tempo match gtimelog."""

    to_create: list = field(default_factory=list)
    to_delete: list = field(default_factory=list)
    # worklogs whose issue could not be resolved in Jira, by reason
    errors: dict = field(default_factory=dict)
    # gtimelog entries that could not be parsed (messages)
    parse_errors: list = field(default_factory=list)
    attendances: list = field(default_factory=list)

    @property
    def nothing_to_do(self):
        return not (self.errors or self.to_delete or self.to_create)

    @property
    def impacted_issues(self):
        return {log.issue for log in self.to_create + self.to_delete}


@dataclass
class ApplyResult:
    worklogs_created: int = 0
    worklogs_deleted: int = 0
    attendances_created: int = 0
    repair_errors: list = field(default_factory=list)
    attendances_not_removed: list = field(default_factory=list)
    attendances_refused: list = field(default_factory=list)


def build_plan(settings, jira, tempo, gtimelog):
    """Compare the Tempo worklogs with the gtimelog entries of the date window."""
    window = settings.date_window
    tempo_logs, _errors = jira.populate_issue_field(tempo.get_worklogs(window))

    entries = gtimelog.get_entries(window)
    gtimelog_logs, errors = jira.populate_issue_field(entries.worklogs)

    return Plan(
        to_create=[log for log in gtimelog_logs if log not in tempo_logs],
        to_delete=[log for log in tempo_logs if log not in gtimelog_logs],
        errors=errors,
        parse_errors=entries.errors,
        attendances=entries.attendances,
    )


def apply_plan(
    plan, settings, jira, tempo, *, repair_estimate=False, odoo_factory=OdooClient
):
    """Push the plan to Tempo (and Odoo unless attendances are disabled)."""
    result = ApplyResult()

    for log in plan.to_create:
        tempo.create_worklog(log)
        result.worklogs_created += 1

    for log in plan.to_delete:
        tempo.delete_worklog(log)
        result.worklogs_deleted += 1

    if repair_estimate:
        for issue in plan.impacted_issues:
            try:
                jira.repair_estimate(issue)
            except Exception as err:
                result.repair_errors.append(str(err))

    if not settings.no_attendance:
        odoo = odoo_factory(settings)
        result.attendances_not_removed = odoo.drop_attendances(settings.date_window)
        for check_in, check_out in plan.attendances:
            if odoo.create_attendance(check_in, check_out):
                result.attendances_created += 1
            else:
                result.attendances_refused.append((check_in, check_out))

    return result


@dataclass
class WeekSummary:
    date_window: DateWindow
    worklogs: list
    state: str


def build_summary(settings, tempo, weeks=4):
    """Tempo worklogs and timesheet state of the last `weeks` weeks, oldest first.

    The last week is the one of the settings.
    """
    last = settings.date_window
    summaries = []
    for ago in reversed(range(weeks)):
        window = DateWindow(
            last.start - timedelta(weeks=ago), last.stop - timedelta(weeks=ago)
        )
        summaries.append(
            WeekSummary(
                window,
                tempo.get_worklogs(window),
                tempo.get_timesheet_state(window),
            )
        )
    return summaries


def get_reviewers(jira, tempo):
    """Reviewers selectable by the user, keyed by their 1-based menu index."""
    return {
        str(index): {
            "name": jira.get_display_name(reviewer["self"]),
            "accountId": reviewer["accountId"],
        }
        for index, reviewer in enumerate(tempo.get_reviewers(), start=1)
    }
