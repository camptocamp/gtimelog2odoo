# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

import argparse
from getpass import getpass
from os import getenv

from . import sync, ui
from .gtimelog import GtimelogParser
from .jira import JiraClient
from .periods import parse_week
from .settings import ConfigError, default_config_path, parse_config
from .tempo import TempoClient


def _parse_args():
    current_week, current_year = parse_week()
    parser = argparse.ArgumentParser(description="gtimelog_exporter options")

    parser.add_argument("-c", "--config", default=default_config_path(), type=str)
    parser.add_argument("-w", "--week", default=current_week, type=int)
    parser.add_argument("-y", "--year", default=current_year, type=int)
    parser.add_argument("--no-interactive", action="store_true")
    parser.add_argument("--no-attendance", action="store_true")
    parser.add_argument("--submit", action="store_true")
    parser.add_argument("--select-reviewer", default=False, action="store_true")
    parser.add_argument(
        "-r",
        "--repair-estimate",
        default=False,
        action="store_true",
        help='The script will attempt to update the "Remaining Estimate", default is False',
    )
    return parser.parse_args()


def _get_secret(env_name, label, no_interactive):
    """Read a secret from the environment, or ask for it unless non-interactive."""
    value = getenv(env_name)
    if value:
        return value
    if no_interactive:
        raise ConfigError(f"{label} missing in non-interactive, set with {env_name}")
    return getpass(f"{label}: ")


def _load_settings(args):
    settings = parse_config(
        args.config,
        week=args.week,
        year=args.year,
        no_attendance=args.no_attendance,
    )
    if settings.no_attendance:
        ui.info("`--no-attendance` flag is ON -> Skipping Odoo attendances")
    else:
        settings.odoo_password = _get_secret(
            "ODOO_PASSWORD", "Odoo password", args.no_interactive
        )
    settings.jira_api_token = _get_secret(
        "JIRA_API_TOKEN", "Jira API token", args.no_interactive
    )
    settings.tempo_api_token = _get_secret(
        "TEMPO_API_TOKEN", "Tempo API token", args.no_interactive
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


def main():
    args = _parse_args()
    settings = _load_settings(args)

    jira = JiraClient(settings)
    tempo = TempoClient(settings, jira.account_id)

    plan = sync.build_plan(settings, jira, tempo, GtimelogParser(settings))
    ui.report(plan, show_attendances=not settings.no_attendance)

    if plan.nothing_to_do:
        ui.info("All done, nothing to do.")

    if args.no_interactive or (not plan.nothing_to_do and ui.ask_confirmation()):
        result = sync.apply_plan(
            plan, settings, jira, tempo, repair_estimate=args.repair_estimate
        )
        ui.report_result(result)

    if (
        args.submit
        and tempo.get_timesheet_state(settings.date_window) == "OPEN"
        and ui.ask_submit_timesheet()
    ):
        _submit_timesheet(settings, jira, tempo, args.select_reviewer)


if __name__ == "__main__":
    main()
