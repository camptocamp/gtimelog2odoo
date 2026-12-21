# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from itertools import groupby

from .models import Worklog


def info(message=""):
    print()
    print(message)
    print()


def warn(message):
    print(message)


def ask_confirmation():
    print()
    confirm = input("Confirm? (y/N) ")
    return confirm.lower() in ("y", "yes", "sure")


def ask_submit_timesheet():
    print()
    confirm = input("Submit timesheet? (Y/n)")
    return confirm.lower() in ("y", "yes", "sure", "")


def select_reviewer(reviewers):
    print()
    input_message = "Choose a reviewer:\n"
    user_input = "0"
    for index, rev_data in reviewers.items():
        input_message += f"[{index}] {rev_data['name']}\n"
    input_message += "Your choice: "
    while user_input not in reviewers:
        user_input = input(input_message)
    return reviewers[user_input]


def request_comment():
    print()
    return input("Enter any comment needed for timesheet submission:")


def _report_log(logs):
    for day, day_logs in groupby(logs, key=lambda e: e.date):
        day_logs = tuple(day_logs)  # we have to iterate twice
        day_duration = sum(d.duration for d in day_logs)
        print("  ", day, "-", Worklog._human_duration(day_duration))
        for issue, issue_logs in groupby(day_logs, key=lambda e: e.issue):
            print("    ", issue)
            for log in issue_logs:
                print("      ", log.human_duration, ":", log.comment)


def report(plan, show_attendances=True):
    for error in plan.parse_errors:
        warn(error)

    print("Jira Worklogs")
    print("=============")
    if plan.to_create:
        print("Create")
        _report_log(plan.to_create)

    if plan.to_delete:
        print()
        print("Delete")
        _report_log(plan.to_delete)

    if plan.errors:
        print()
        print("Not matching - TO CHECK")
        print("")
        for reason, logs in plan.errors.items():
            print("  ", reason)
            for log in logs:
                print(
                    "     ",
                    log.date,
                    log.issue,
                    log.human_duration,
                    ":",
                    log.comment,
                )

    if show_attendances:
        attendances = plan.attendances
        print()
        print("Odoo Attendances")
        print("================")
        for day, day_attendances in groupby(attendances, key=lambda e: e[0].date()):
            print(f"{day}")
            for attendance in day_attendances:
                print(
                    f"  {attendance[0].time()} → {attendance[1] and attendance[1].time()}"
                )


def report_result(result):
    """Tell about what could not be done when applying a plan."""
    for message in result.repair_errors:
        warn(message)
    if result.attendances_not_removed:
        warn(
            "Some Odoo attendances could not be updated, "
            "invoicing period probably closed !"
        )
    for check_in, check_out in result.attendances_refused:
        warn(f"Error updating attendance for {check_in} to {check_out}")
