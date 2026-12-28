# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from os import getenv
from pathlib import Path

import click

from . import sync, ui
from .gtimelog import GtimelogParser
from .jira import JiraClient
from .periods import parse_week
from .settings import ConfigError, default_config_path, parse_config
from .tempo import TempoClient


def _get_secret(env_name, label, no_interactive):
    """Read a secret from the environment, or ask for it unless non-interactive."""
    value = getenv(env_name)
    if value:
        return value
    if no_interactive:
        raise click.ClickException(
            f"{label} missing in non-interactive, set with {env_name}"
        )
    return click.prompt(label, hide_input=True)


def _load_settings(
    config_file, week, year, no_attendance, no_interactive, read_only=False
):
    """Read the settings and the secrets. A read-only command does not need Odoo."""
    try:
        settings = parse_config(
            config_file,
            week=week,
            year=year,
            no_attendance=no_attendance or read_only,
        )
    except ConfigError as err:
        raise click.ClickException(str(err)) from err
    if not settings.no_attendance:
        settings.odoo_password = _get_secret(
            "ODOO_PASSWORD", "Odoo password", no_interactive
        )
    elif not read_only:
        ui.info("`--no-attendance` flag is ON -> Skipping Odoo attendances")
    settings.jira_api_token = _get_secret(
        "JIRA_API_TOKEN", "Jira API token", no_interactive
    )
    settings.tempo_api_token = _get_secret(
        "TEMPO_API_TOKEN", "Tempo API token", no_interactive
    )
    return settings


def _submit_timesheet(settings, jira, tempo, select_reviewer):
    reviewer = settings.tempo_reviewer_id
    if not reviewer or select_reviewer:
        selected = ui.select_reviewer(sync.get_reviewers(jira, tempo))
        reviewer = selected.get("accountId")
        ui.info(
            "Please add following line to your gtimelogrc (in gtimelog_exporter "
            "section) to avoid having to select a reviewer the next time:\n\n"
            f"tempo_reviewer_id = {reviewer}"
        )
    comment = ui.request_comment()
    if tempo.submit_timesheet(settings.date_window, reviewer, comment=comment):
        ui.info("Your Timesheet was submitted successfully")


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option(
    "-c",
    "--config",
    "config_file",
    type=click.Path(path_type=Path, dir_okay=False),
    default=default_config_path,
    show_default="./gtimelogrc, else ~/.config/gtimelog/gtimelogrc",
    help="Configuration file.",
)
@click.option(
    "-w",
    "--week",
    type=int,
    default=lambda: parse_week()[0],
    show_default="current week",
    help="ISO week number to synchronize. A negative number is relative to the "
    "current week (-1: last week), the year is then ignored.",
)
@click.option(
    "-y",
    "--year",
    type=int,
    default=lambda: parse_week()[1],
    show_default="current year",
    help="Year of the week to synchronize.",
)
@click.option(
    "--no-interactive",
    is_flag=True,
    help="Do not ask for passwords or confirmations: credentials must be in the "
    "environment (JIRA_API_TOKEN, TEMPO_API_TOKEN, ODOO_PASSWORD).",
)
@click.option("--no-attendance", is_flag=True, help="Do not push Odoo attendances.")
@click.option("--submit", is_flag=True, help="Offer to submit the Tempo timesheet.")
@click.option(
    "--select-reviewer",
    is_flag=True,
    help="Choose the reviewer of the timesheet, even if one is configured.",
)
@click.option(
    "-r",
    "--repair-estimate",
    is_flag=True,
    help='Try to update the "Remaining Estimate" of the impacted issues.',
)
@click.option(
    "--print-tempo",
    is_flag=True,
    help="Print the Tempo worklogs of the week and the timesheet state.",
)
@click.option(
    "--summary",
    is_flag=True,
    help="Print the Tempo daily work and timesheet state of the last 4 weeks.",
)
def main(
    config_file,
    week,
    year,
    no_interactive,
    no_attendance,
    submit,
    select_reviewer,
    repair_estimate,
    print_tempo,
    summary,
):
    """Push the GTimeLog entries to Jira (Tempo) and, optionally, Odoo."""
    settings = _load_settings(
        config_file,
        week,
        year,
        no_attendance,
        no_interactive,
        read_only=summary or print_tempo,
    )

    jira = JiraClient(settings)
    tempo = TempoClient(settings, jira.account_id)

    if summary:
        ui.report_summary(sync.build_summary(settings, tempo))
        return

    ui.header(settings.date_window)

    if print_tempo:
        logs, errors = jira.populate_issue_field(
            tempo.get_worklogs(settings.date_window)
        )
        state = tempo.get_timesheet_state(settings.date_window)
        ui.report_tempo(logs, errors, settings.date_window, state)
        return

    plan = sync.build_plan(settings, jira, tempo, GtimelogParser(settings))
    ui.report(plan, show_attendances=not settings.no_attendance)

    if plan.nothing_to_do:
        ui.info("All done, nothing to do.")

    if no_interactive or (not plan.nothing_to_do and ui.ask_confirmation()):
        result = sync.apply_plan(
            plan, settings, jira, tempo, repair_estimate=repair_estimate
        )
        ui.report_result(result)

    state = tempo.get_timesheet_state(settings.date_window)
    ui.timesheet_state(settings.date_window.start.isocalendar().week, state)

    if submit and state == "OPEN" and ui.ask_submit_timesheet():
        _submit_timesheet(settings, jira, tempo, select_reviewer)


if __name__ == "__main__":
    main()
