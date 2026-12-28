# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

"""Everything the user sees or answers: the only module writing to the console."""

from itertools import groupby

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

from .models import Worklog

console = Console()


def info(message=""):
    console.print()
    console.print(Text(message))
    console.print()


def warn(message):
    console.print(Text.assemble(("! ", "yellow"), message))


def success(message):
    console.print(Text.assemble(("✔ ", "green"), message))


def ask_confirmation():
    console.print()
    return Confirm.ask("[bold]Apply these changes?[/]", default=False, console=console)


def ask_submit_timesheet():
    console.print()
    return Confirm.ask("[bold]Submit timesheet?[/]", default=True, console=console)


def select_reviewer(reviewers):
    console.print()
    console.print("[bold]Choose a reviewer:[/]")
    for index, rev_data in reviewers.items():
        console.print(Text.assemble((f"  [{index}] ", "cyan"), rev_data["name"]))
    choice = Prompt.ask("Your choice", choices=list(reviewers), console=console)
    return reviewers[choice]


def request_comment():
    console.print()
    return Prompt.ask(
        "Enter any comment needed for timesheet submission",
        default="",
        show_default=False,
        console=console,
    )


def header(date_window):
    year, week, _dow = date_window.start.isocalendar()
    console.rule(
        f"[bold]gtimelog2odoo[/] · week {week} / {year} · "
        f"{date_window.start:%d %b} → {date_window.stop:%d %b}",
        style="blue",
    )
    console.print()


def _sort_key(log):
    """Order worklogs by day, then by issue key (BSDEV-7 before BSDEV-42).

    The sort is stable: entries of the same day and issue keep the order of
    gtimelog, which is chronological.
    """
    project, _, number = str(log.issue).rpartition("-")
    return log.date, project, int(number) if number.isdigit() else 0, str(log.issue)


def _duration(seconds):
    return Worklog._human_duration(seconds)


def _worklog_table(title, logs, style):
    table = Table(
        title=title,
        title_style=f"bold {style}",
        title_justify="left",
        box=box.SIMPLE_HEAD,
        border_style=style,
        header_style="bold",
        expand=True,
    )
    table.add_column("Day", no_wrap=True)
    table.add_column("Issue", style="cyan", no_wrap=True)
    table.add_column("Time", justify="right", no_wrap=True)
    table.add_column("Comment", ratio=1)
    for day, day_logs in groupby(sorted(logs, key=_sort_key), key=lambda e: e.date):
        day_logs = list(day_logs)
        total = _duration(sum(log.duration for log in day_logs))
        for index, log in enumerate(day_logs):
            table.add_row(
                Text.assemble(f"{day:%a %d %b}  ", (f"({total})", "dim"))
                if index == 0
                else "",
                Text(str(log.issue)),
                log.human_duration,
                Text(log.comment or ""),
            )
        table.add_row()
    return table


def _attendance_table(attendances):
    table = Table(
        title="Odoo attendances",
        title_style="bold",
        title_justify="left",
        box=box.SIMPLE_HEAD,
        expand=True,
    )
    table.add_column("Day", no_wrap=True)
    table.add_column("Check in")
    table.add_column("Check out")
    table.add_column("Duration", justify="right")
    for day, items in groupby(attendances, key=lambda a: a[0].date()):
        for index, (check_in, check_out) in enumerate(items):
            table.add_row(
                f"{day:%a %d %b}" if index == 0 else "",
                f"{check_in:%H:%M}",
                f"{check_out:%H:%M}"
                if check_out
                else Text("still running", "italic dim"),
                _duration((check_out - check_in).total_seconds())
                if check_out
                else Text("…", "dim"),
            )
    return table


def _to_check_panel(errors):
    lines = []
    for reason, logs in errors.items():
        lines.append(Text(reason, "bold"))
        for log in sorted(logs, key=_sort_key):
            lines.append(
                Text.assemble(
                    "  ",
                    (f"{log.date}", "dim"),
                    "  ",
                    (str(log.issue), "yellow"),
                    f"  {log.human_duration} : {log.comment}",
                )
            )
    return Panel(
        Text("\n").join(lines),
        title="[bold yellow]⚠ To check[/]",
        title_align="left",
        border_style="yellow",
    )


def timesheet_state(week, state):
    console.print(
        Text.assemble(
            "Timesheet ", (f"week {week}", "cyan"), " is in state ", (state, "bold")
        )
    )


def report(plan, show_attendances=True):
    for error in plan.parse_errors:
        warn(error)

    if plan.to_create:
        console.print(
            _worklog_table(
                f"+ Create in Tempo ({len(plan.to_create)})", plan.to_create, "green"
            )
        )
    if plan.to_delete:
        console.print(
            _worklog_table(
                f"− Delete from Tempo ({len(plan.to_delete)})", plan.to_delete, "red"
            )
        )
    if plan.errors:
        console.print(_to_check_panel(plan.errors))
    if show_attendances and plan.attendances:
        console.print(_attendance_table(plan.attendances))

    if not plan.nothing_to_do:
        checks = sum(len(logs) for logs in plan.errors.values())
        console.print(
            Text.assemble(
                ("Summary: ", "bold"),
                (f"{len(plan.to_create)} to create", "green"),
                " · ",
                (f"{len(plan.to_delete)} to delete", "red"),
                " · ",
                (f"{checks} to check", "yellow"),
            )
        )


def report_tempo(logs, errors, date_window, state):
    """What Tempo holds for the week: its worklogs, their total and the state."""
    _year, week, _dow = date_window.start.isocalendar()
    if logs:
        console.print(_worklog_table(f"Found in Tempo ({len(logs)})", logs, "cyan"))
        total = _duration(sum(log.duration for log in logs))
        console.print(Text.assemble("Total ", (total, "bold")))
    else:
        console.print(Text("No worklogs in Tempo for this week."))
    if errors:
        console.print(_to_check_panel(errors))
    console.print()
    timesheet_state(week, state)


def report_summary(summaries):
    """One block per week: the time of each day, the total and the timesheet state."""
    for summary in summaries:
        window = summary.date_window
        year, week, _dow = window.start.isocalendar()
        console.print()
        console.rule(
            f"[bold]Week {week} / {year}[/] · "
            f"{window.start:%d %b} → {window.stop:%d %b}",
            style="blue",
        )
        logs = sorted(summary.worklogs, key=lambda log: log.date)
        # durations are right-aligned, so that 9h and 12h end in the same column
        for day, day_logs in groupby(logs, key=lambda log: log.date):
            day_total = sum(log.duration for log in day_logs)
            console.print(f"  {day:%a %d %b}  {_duration(day_total):>7}")
        total = _duration(sum(log.duration for log in logs))
        console.print(Text.assemble(f"  {'Total':<10}  ", (f"{total:>7}", "bold")))
        timesheet_state(week, summary.state)


def report_result(result):
    """Tell what was done when applying a plan, and what could not be."""
    parts = []
    if result.worklogs_created:
        parts.append(f"{result.worklogs_created} worklogs created")
    if result.worklogs_deleted:
        parts.append(f"{result.worklogs_deleted} worklogs deleted")
    if result.attendances_created:
        parts.append(f"{result.attendances_created} attendances pushed")
    if parts:
        console.print()
        success("   ".join(parts))

    for message in result.repair_errors:
        warn(message)
    if result.attendances_not_removed:
        warn(
            "Some Odoo attendances could not be updated, "
            "invoicing period probably closed !"
        )
    for check_in, check_out in result.attendances_refused:
        warn(f"Error updating attendance for {check_in} to {check_out}")
