# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

"""The use cases: compare gtimelog with the targets, apply the difference, submit.

Nothing here prints or prompts: everything is returned to the caller.
"""

from dataclasses import dataclass, field

from .odoo import OdooClient


@dataclass
class TargetPlan:
    """What has to be done in one target to make it match gtimelog."""

    name: str
    to_create: list = field(default_factory=list)
    to_delete: list = field(default_factory=list)
    # worklogs the target could not use (unknown issue...), by reason
    errors: dict = field(default_factory=dict)


@dataclass
class Plan:
    """What has to be done to make every target match gtimelog."""

    targets: list = field(default_factory=list)
    # worklogs no target accepts
    unrouted: list = field(default_factory=list)
    # gtimelog entries that could not be parsed (messages)
    parse_errors: list = field(default_factory=list)
    attendances: list = field(default_factory=list)

    @property
    def errors(self):
        """Everything to check, by reason."""
        errors = {}
        for target_plan in self.targets:
            for reason, logs in target_plan.errors.items():
                errors.setdefault(reason, []).extend(logs)
        if self.unrouted:
            errors["No target for this worklog"] = list(self.unrouted)
        return errors

    @property
    def to_create(self):
        return [log for tp in self.targets for log in tp.to_create]

    @property
    def to_delete(self):
        return [log for tp in self.targets for log in tp.to_delete]

    @property
    def nothing_to_do(self):
        return not (self.errors or self.to_delete or self.to_create)


@dataclass
class ApplyResult:
    worklogs_created: int = 0
    worklogs_deleted: int = 0
    attendances_created: int = 0
    repair_errors: list = field(default_factory=list)
    attendances_not_removed: list = field(default_factory=list)
    attendances_refused: list = field(default_factory=list)


def route(worklogs, targets):
    """Give each worklog to the first target accepting it, never to several."""
    routed = {target.name: [] for target in targets}
    unrouted = []
    for worklog in worklogs:
        for target in targets:
            if target.accepts(worklog):
                routed[target.name].append(worklog)
                break
        else:
            unrouted.append(worklog)
    return routed, unrouted


def diff_target(target, worklogs, date_window):
    """Compare the worklogs meant for a target with the ones it holds."""
    wanted, errors = target.resolve(worklogs)
    existing = target.fetch(date_window)

    wanted_ids = {target.identity(log) for log in wanted}
    existing_ids = {target.identity(log) for log in existing}
    return TargetPlan(
        name=target.name,
        to_create=[log for log in wanted if target.identity(log) not in existing_ids],
        to_delete=[log for log in existing if target.identity(log) not in wanted_ids],
        errors=dict(errors),
    )


def build_plan(settings, targets, gtimelog):
    """Compare the gtimelog entries of the date window with every target."""
    window = settings.date_window
    entries = gtimelog.get_entries(window)
    routed, unrouted = route(entries.worklogs, targets)

    return Plan(
        targets=[diff_target(t, routed[t.name], window) for t in targets],
        unrouted=unrouted,
        parse_errors=entries.errors,
        attendances=entries.attendances,
    )


def apply_plan(
    plan,
    settings,
    targets,
    *,
    repair_estimate=False,
    odoo_factory=OdooClient,
):
    """Push the plan to the targets (and attendances to Odoo unless disabled)."""
    result = ApplyResult()
    targets = {target.name: target for target in targets}

    for target_plan in plan.targets:
        target = targets[target_plan.name]
        for log in target_plan.to_create:
            target.create(log)
            result.worklogs_created += 1
        for log in target_plan.to_delete:
            target.delete(log)
            result.worklogs_deleted += 1

        if repair_estimate:
            seen = set()
            for log in target_plan.to_create + target_plan.to_delete:
                if log.issue in seen:
                    continue
                seen.add(log.issue)
                try:
                    target.repair(log)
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


def get_reviewers(jira, tempo):
    """Reviewers selectable by the user, keyed by their 1-based menu index."""
    return {
        str(index): {
            "name": jira.get_display_name(reviewer["self"]),
            "accountId": reviewer["accountId"],
        }
        for index, reviewer in enumerate(tempo.get_reviewers(), start=1)
    }
