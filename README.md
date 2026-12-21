# GTimeLog Exporter

This helper is designed to push the attendances and worklogs from GTimeLog
respectively to Odoo and Jira.

## Installation

The project is a Python package managed with [uv](https://docs.astral.sh/uv/).

GTimeLog depends on PyGObject, which needs a few system packages to build.
On Ubuntu 26.04:

```
sudo apt install cmake systemd-dev pkgconf libcairo2-dev \
    gir1.2-girepository-2.0 libgirepository-2.0-dev
```

Then install the tool:

```
uv tool install git+https://github.com/camptocamp/gtimelog2odoo
# with Odoo attendances support (deprecated)
uv tool install "gtimelog2odoo[attendance] @ git+https://github.com/camptocamp/gtimelog2odoo"
```

Or, from a checkout, to develop:

```
uv sync
uv run gtimelog2odoo -h
uv run pytest
```

## Usage

The command is available as `gtimelog2odoo` and as the shorter `g2o`.

> usage: gtimelog2odoo [-h] [-c CONFIG] [-w WEEK] [-y YEAR] [--no-interactive]

* -c : Configuration file location (default: `./gtimelogrc` if it exists, otherwise `~/.config/gtimelog/gtimelogrc`)
* -w : ISO 8601 week number to synchronize (default: current week)
* -y : Year of the week to synchronize (default: current year)
* --no-interactive : Do not prompt for passwords or confirmations (credentials must be in the environment, see below)
* --no-attendance : Do not push attendances in Odoo
* --submit : Offer to submit the Tempo timesheet
* --select-reviewer : Choose the timesheet reviewer, even if one is configured
* -r, --repair-estimate : Update the "Remaining Estimate" of the impacted issues

Run `gtimelog2odoo --help` for the full list.

TIP: Week number can be a negative number like -1 to use previous week.
The year will be computed automatically based on current year.
-y parameter will be ignored.

For instance: if current week is the 1st of 2020 and you push -w 2
it will push week 51 of 2019.

If you want to skip attendances you can use `--no-attendance` or set `no_attendance = 1` in `gtimelogrc`.

## Submit

To submit TS to JIRA, use `--submit` option.

## Configuration file

By default, the tool uses a `gtimelogrc` file in the current directory if there is one,
otherwise GTimeLog's own configuration file (`~/.config/gtimelog/gtimelogrc`).
You can change the location with the parameter described above.

Copy the content of `gtimelogrc.example` into your configuration file and add your changes.

### Aliases

You can add as many aliases as you want in the corresponding configuration file section.
Each alias is a key/value combination:
> daily_alias = BSDEV-42

### Passwords

Upon script execution, you will be prompted for your Odoo password and Jira/Tempo tokens.

You can also use `ODOO_PASSWORD`, `JIRA_API_TOKEN` and `TEMPO_API_TOKEN` environment variables to pass to the script.
In case the flag non-interactive is set, it is mandatory to use environment variables.

TIP: copy `set_passwords.example` to `set_passwords` and modify it according to your LP passwords.
Then source it to set all credentials on the fly with:

```
. ./set_passwords
```

## GTimeLog Entry Format

The script will parse GTimeLog entries with the following format:

> [TASK|alias for a task]: description | comment

or if you want to keep the category for your own usage:

> category: [TASK|alias for a task] description | comment

Where

* "TASK" is the card ID on JIRA, eg: "BSMNT-1"
* "alias for a task" is an alias matching your alias configuration, eg: "mgmt" => BS-445
* "description" is what you have done
* (opt) "comment" will be stripped and won't be pushed to Tempo

if `line_format` is `categorized`
* (opt) "category" for instance a project name it won't be pushed

configuration option:


### Examples

* Log work to task BSMP-42 with description "Investigate Issue"
  > BSMP-42: Investigate issue
* Log work to task aliased by `daily` with description "Daily Meeting"
  > daily: Daily Meeting

## License

MIT, see [LICENSE](LICENSE).

## Roadmap

* Check if conflicting worklogs could be updated instead of deleting and recreating them
* Optimize logs aggregation
* Better error management
* Add a `--detail` option to show the detailed summary of each card (every entry with its day and comment); by default group the worklogs by issue, e.g. a single `BSDEV-42` line with the sum of the time
* Push some worklogs to Odoo timesheets (`account.analytic.line`) instead of Tempo. The sync already works with *targets* (see `targets.py`), so this means adding an `OdooTimesheetTarget`:
  * matching is by Jira project only (config section mapping a Jira project key to an Odoo project), never by task;
  * Odoo is a target only, gtimelog stays the source;
  * routing is exclusive: a worklog goes either to Tempo or to Odoo, never both. The Odoo target must come before the Tempo catch-all, and the routing happens before any Jira lookup, since these issues may not exist in Jira;
  * own lines are recognised through a description convention (e.g. `BSDEV-42: description`), so other timesheets are left alone;
  * to handle: conversion to the company unit of measure, locked timesheet periods (reported like refused attendances).
