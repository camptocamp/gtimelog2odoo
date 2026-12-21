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


def report(to_create, to_delete, to_check, attendances=None):
    print("Jira Worklogs")
    print("=============")
    if to_create:
        print("Create")
        _report_log(to_create)

    if to_delete:
        print()
        print("Delete")
        _report_log(to_delete)

    if to_check:
        print()
        print("Not matching - TO CHECK")
        print("")
        for reason, logs in to_check.items():
            print("  ", reason, ":", ", ".join(log.issue for log in logs))

    if attendances is not None:
        print()
        print("Odoo Attendances")
        print("================")
        for day, day_attendances in groupby(attendances, key=lambda e: e[0].date()):
            print(f"{day}")
            for attendance in day_attendances:
                print(
                    f"  {attendance[0].time()} → {attendance[1] and attendance[1].time()}"
                )
