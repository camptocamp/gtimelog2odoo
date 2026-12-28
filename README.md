# GTimeLog Exporter

This helper is designed to push the attendances and worklogs from GTimeLog
respectively to Odoo and Jira.

## Installation

The project is a Python package managed with [uv](https://docs.astral.sh/uv/).

Install the tool:

```
uv tool install git+https://github.com/camptocamp/gtimelog2odoo
# with Odoo attendances support (deprecated)
uv tool install "gtimelog2odoo[attendance] @ git+https://github.com/camptocamp/gtimelog2odoo"
```

## Usage

The command is available as `gtimelog2odoo` and as the shorter `g2o`.

```
gtimelog2odoo [OPTIONS]
```

Run `gtimelog2odoo --help` for the full list. The main options are:

* -c : Configuration file location (default: `./gtimelogrc` if it exists, otherwise `~/.config/gtimelog/gtimelogrc`)
* -w : ISO 8601 week number to synchronize (default: current week)
* -y : Year of the week to synchronize (default: current year)
* --no-interactive : Do not prompt for passwords or confirmations (credentials must be in the environment, see below)
* --no-attendance : Do not push attendances in Odoo
* --submit : Offer to submit the Tempo timesheet
* --select-reviewer : Choose the timesheet reviewer, even if one is configured
* -r, --repair-estimate : Update the "Remaining Estimate" of the impacted issues

### Week selection

A negative week is relative to the current week (`-1` is the previous week), and the `-y` parameter is then ignored.
A positive week uses the year given with `-y` (default: current year).

For instance: `-w -1` synchronizes the previous week, whatever the year,
and `-w 2 -y 2020` synchronizes week 2 of 2020.

### Attendances

If you want to skip attendances you can use `--no-attendance` or set `no_attendance = 1` in `gtimelogrc`.

### Submitting the timesheet

To submit the Tempo timesheet, use the `--submit` option.

## Configuration

By default, the tool uses a `gtimelogrc` file in the current directory if there is one,
otherwise GTimeLog's own configuration file (`~/.config/gtimelog/gtimelogrc`).
You can change the location with the `-c` parameter.

Copy the content of `gtimelogrc.example` into your configuration file and add your changes.

### Aliases

You can add as many aliases as you want in the corresponding configuration file section.
Each alias is a key/value combination:

```
daily_alias = BSDEV-42
```

### Passwords

Upon script execution, you will be prompted for your Jira and Tempo tokens, and for your Odoo password unless attendances are skipped.

You can also use `ODOO_PASSWORD`, `JIRA_API_TOKEN` and `TEMPO_API_TOKEN` environment variables to pass to the script.
In case the flag non-interactive is set, it is mandatory to use environment variables.

TIP: copy `set_passwords.example` to `set_passwords` and modify it according to your LastPass entries.
Then source it to set all credentials on the fly with:

```
. ./set_passwords
```

## GTimeLog entry format

The script will parse GTimeLog entries with the following format:

```
[TASK|alias for a task]: description | comment
```

or if you want to keep the category for your own usage:

```
category: [TASK|alias for a task] description | comment
```

Where

* "TASK" is the card ID on JIRA, eg: "BSMNT-1"
* "alias for a task" is an alias matching your alias configuration, eg: "mgmt" => BS-445
* "description" is what you have done
* (opt) "comment" will be stripped and won't be pushed to Tempo

If `line_format = categorized` is set in the configuration file:

* (opt) "category" for instance a project name it won't be pushed

### Examples

* Log work to task BSMP-42 with description "Investigate Issue"

  ```
  BSMP-42: Investigate issue
  ```

* Log work to task aliased by `daily` with description "Daily Meeting"

  ```
  daily: Daily Meeting
  ```

## Development

From a checkout:

```
uv sync
uv run gtimelog2odoo -h
uv run pytest
uv run pre-commit run --all-files
```

## Roadmap

* Check if conflicting worklogs could be updated instead of deleting and recreating them
* Optimize logs aggregation
* Better error management
* Add a `--detail` option to show the detailed summary of each card (every entry with its day and comment); by default group the worklogs by issue, e.g. a single `BSDEV-42` line with the sum of the time

## License

MIT, see [LICENSE](LICENSE).
