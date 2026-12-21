# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

"""Where the gtimelog worklogs are pushed.

A target holds timesheet entries (Tempo today, Odoo timesheets later). Every
worklog goes to exactly one target: the first one accepting it.

`sync` only talks to this interface, so it knows nothing about Tempo or Jira.
"""


class Target:
    """What `sync` needs to compare gtimelog with a place holding worklogs."""

    name = ""

    def accepts(self, worklog):
        """Whether this target is the one the gtimelog worklog is meant for."""
        raise NotImplementedError

    def resolve(self, worklogs):
        """Make the worklogs usable by the target.

        Return the resolved ones and the others by failure reason.
        """
        return list(worklogs), {}

    def fetch(self, date_window):
        """Return the worklogs of the window already in the target, resolved."""
        raise NotImplementedError

    def identity(self, worklog):
        """What makes two worklogs the same entry in this target."""
        raise NotImplementedError

    def create(self, worklog):
        raise NotImplementedError

    def delete(self, worklog):
        raise NotImplementedError

    def repair(self, worklog):
        """Optional fix-up after a worklog was created or deleted, may raise."""


class TempoTarget(Target):
    """Tempo worklogs, whose issues are identified through Jira."""

    name = "Tempo"

    def __init__(self, jira, tempo):
        self.jira = jira
        self.tempo = tempo

    def accepts(self, worklog):
        return True

    def resolve(self, worklogs):
        return self.jira.populate_issue_field(worklogs)

    def fetch(self, date_window):
        worklogs, _errors = self.resolve(self.tempo.get_worklogs(date_window))
        return worklogs

    def identity(self, worklog):
        return (worklog.issue, worklog.duration, worklog.date, worklog.comment)

    def create(self, worklog):
        self.tempo.create_worklog(worklog)

    def delete(self, worklog):
        self.tempo.delete_worklog(worklog)

    def repair(self, worklog):
        self.jira.repair_estimate(worklog.issue)
