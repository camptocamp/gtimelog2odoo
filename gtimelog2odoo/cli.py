# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

import argparse
from datetime import datetime
from getpass import getpass
from os import getenv

from . import ui
from .gtimelog import GtimelogParser
from .jira import JiraClient
from .odoo import OdooClient
from .periods import parse_week
from .settings import default_config_path, get_odoo_conf, parse_config
from .tempo import TempoClient


def _get_reviewers(jira, tempo):
    """Reviewers selectable by the user, keyed by their 1-based menu index."""
    return {
        str(index): {
            "name": jira.get_display_name(reviewer["self"]),
            "accountId": reviewer["accountId"],
        }
        for index, reviewer in enumerate(tempo.get_reviewers(), start=1)
    }


def main():  # noqa: C901  TODO: split into smaller functions
    # 1. Configure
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

    args = parser.parse_args()
    config = parse_config(args)

    no_attendance = args.no_attendance or config.get("no_attendance")
    do_submit = args.submit
    repair_estimate = args.repair_estimate

    if no_attendance:
        odoo_conf = {}
        ui.info("`--no-attendance` flag is ON -> Skipping Odoo attendances")
    else:
        odoo_conf = get_odoo_conf(config, args.no_interactive)

    jira_api_token = getenv("JIRA_API_TOKEN")
    tempo_api_token = getenv("TEMPO_API_TOKEN")

    if not jira_api_token:
        if args.no_interactive:
            raise Exception("Token missing in non-interactive, set with JIRA_API_TOKEN")
        jira_api_token = getpass("Jira API token: ")

    if not tempo_api_token:
        if args.no_interactive:
            raise Exception(
                "Token missing in non-interactive, set with TEMPO_API_TOKEN"
            )
        tempo_api_token = getpass("Tempo API token: ")

    config["jira_api_token"] = jira_api_token
    config["tempo_api_token"] = tempo_api_token

    not_before = datetime.strptime("2019-04-01", "%Y-%m-%d").date()
    if config["date_window"].start.date() < not_before:
        raise Exception(
            "This script is not intended to manage attendences prior to April 1st, 2019"
        )

    # 2. Collect worklogs (TEMPO API) and link to issues (JIRA API)
    jira = JiraClient(config)
    tempo = TempoClient(config, jira.account_id)
    jira_logs = tempo.get_worklogs(config["date_window"])
    jira_logs, jira_errors = jira.populate_issue_field(jira_logs)

    # 3. Collect GTimelog entries
    gt_parser = GtimelogParser(config)
    attendances, gt_logs, parse_errors = gt_parser.get_entries(config["date_window"])
    for error in parse_errors:
        ui.warn(error)
    gt_logs, gt_errors = jira.populate_issue_field(gt_logs)

    to_create = []
    to_delete = []

    for log in jira_logs:
        if log not in gt_logs:
            to_delete.append(log)

    for log in gt_logs:
        if log not in jira_logs:
            to_create.append(log)

    ui.report(
        to_create, to_delete, gt_errors, attendances if not no_attendance else None
    )

    nothing_to_do = not (gt_errors or to_delete or to_create)
    if nothing_to_do:
        ui.info("All done, nothing to do.")

    # 4. Create worklogs (TEMPO API) and repair (JIRA API) and create attendances (Odoo API)
    confirmed = not nothing_to_do and ui.ask_confirmation()

    if args.no_interactive or confirmed:
        for log in to_create:
            tempo.create_worklog(log)

        for log in to_delete:
            tempo.delete_worklog(log)

        if repair_estimate:
            # Get a unique list of all the issues impacted
            to_repair = set(
                [log.issue for log in to_create] + [log.issue for log in to_delete]
            )
            for i in to_repair:
                try:
                    jira.repair_estimate(i)
                except Exception as e:
                    ui.warn(str(e))

        if not no_attendance:
            odoo = OdooClient(odoo_conf)
            if odoo.drop_attendances(config["date_window"]):
                ui.warn(
                    "Some Odoo attendances could not be updated, "
                    "invoicing period probably closed !"
                )
            for check_in, check_out in attendances:
                if not odoo.create_attendance(check_in, check_out):
                    ui.warn(f"Error updating attendance for {check_in} to {check_out}")

    # 5. Submit Timesheet (TEMPO API)
    ts_state = tempo.get_timesheet_state(config["date_window"])
    submit = False
    if ts_state == "OPEN" and do_submit:
        submit = ui.ask_submit_timesheet()
    if submit:
        cfg_reviewer_key = "tempo_reviewer_id"
        select_reviewer = args.select_reviewer
        reviewer = config.get(cfg_reviewer_key)
        if not reviewer or select_reviewer:
            reviewers = _get_reviewers(jira, tempo)
            selected = ui.select_reviewer(reviewers)
            reviewer = selected.get("accountId")
            ui.info(
                "Please add following line to your gtimelogrc (in gtimelog_exporter "
                "section) to avoid having to select a reviewer the next time:\n\n"
                f"{cfg_reviewer_key} = {reviewer}"
            )
        comment = ui.request_comment()
        res = tempo.submit_timesheet(config["date_window"], reviewer, comment=comment)
        if res:
            ui.info("Your Timesheet was submitted successfully")


if __name__ == "__main__":
    main()
