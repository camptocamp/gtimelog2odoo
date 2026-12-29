# Copyright 2026 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import date, datetime
from unittest import mock

import pytest
from click.testing import CliRunner

from gtimelog2odoo import cli
from gtimelog2odoo.gtimelog import Entries
from gtimelog2odoo.models import Worklog

TOKENS = {"JIRA_API_TOKEN": "jt", "TEMPO_API_TOKEN": "tt", "ODOO_PASSWORD": "op"}


@pytest.fixture
def world(monkeypatch):
    """Replace the clients and the gtimelog reader of the CLI by fakes."""
    for name in TOKENS:
        monkeypatch.delenv(name, raising=False)

    jira = mock.Mock(account_id="acc")
    jira.populate_issue_field.side_effect = lambda logs: (logs, {})
    jira.get_display_name.return_value = "Alice"
    tempo = mock.Mock()
    tempo.get_worklogs.return_value = []
    tempo.get_timesheet_state.return_value = "OPEN"
    tempo.get_reviewers.return_value = [{"accountId": "a1", "self": "u"}]
    reader = mock.Mock()
    reader.get_entries.return_value = Entries(
        [(datetime(2024, 1, 2, 9), datetime(2024, 1, 2, 10))],
        [Worklog(None, "ABC-1", 3600, date(2024, 1, 2), "work")],
        [],
    )
    monkeypatch.setattr(cli, "JiraClient", mock.Mock(return_value=jira))
    monkeypatch.setattr(cli, "TempoClient", mock.Mock(return_value=tempo))
    monkeypatch.setattr(cli, "GtimelogParser", mock.Mock(return_value=reader))
    return mock.Mock(jira=jira, tempo=tempo, reader=reader)


@pytest.fixture
def run(config_file):
    def _run(*args, input=None, env=None, config=None):
        runner = CliRunner()
        return runner.invoke(
            cli.main,
            ["-c", config or config_file(), "-w", "1", "-y", "2024", *args],
            input=input,
            env=env,
        )

    return _run


def test_help(run):
    result = CliRunner().invoke(cli.main, ["--help"])
    assert result.exit_code == 0
    assert "--no-interactive" in result.output
    assert "-h, --help" in result.output


def test_non_interactive_applies_without_any_prompt(run, world):
    result = run("--no-interactive", "--no-attendance", env=TOKENS)
    assert result.exit_code == 0, result.output
    world.tempo.create_worklog.assert_called_once()
    assert "Apply these changes?" not in result.output
    assert "Skipping Odoo attendances" in result.output
    assert "Create in Tempo (1)" in result.output and "ABC-1" in result.output
    assert "week 1 / 2024" in result.output
    assert "1 worklogs created" in result.output


def test_non_interactive_needs_the_credentials(run, world):
    result = run("--no-interactive", "--no-attendance", env={"JIRA_API_TOKEN": "jt"})
    assert result.exit_code == 1
    assert "Tempo API token missing in non-interactive, set with TEMPO_API_TOKEN" in (
        result.output
    )
    world.tempo.create_worklog.assert_not_called()


def test_non_interactive_needs_the_odoo_password_with_attendances(run, world):
    env = {k: v for k, v in TOKENS.items() if k != "ODOO_PASSWORD"}
    result = run("--no-interactive", env=env)
    assert result.exit_code == 1
    assert "ODOO_PASSWORD" in result.output


def test_credentials_are_asked_when_missing(run, world):
    result = run("--no-attendance", input="jira-secret\ntempo-secret\nn\n")
    assert result.exit_code == 0, result.output
    assert "Jira API token:" in result.output
    settings = cli.JiraClient.call_args[0][0]
    assert settings.jira_api_token == "jira-secret"
    assert cli.TempoClient.call_args[0][0].tempo_api_token == "tempo-secret"
    assert "jira-secret" not in result.output  # the input is not echoed


@pytest.mark.parametrize("answer, created", [("y", 1), ("n", 0), ("", 0)])
def test_interactive_confirmation(run, world, answer, created):
    result = run("--no-attendance", env=TOKENS, input=f"{answer}\n")
    assert result.exit_code == 0, result.output
    assert world.tempo.create_worklog.call_count == created


def test_nothing_to_do(run, world):
    world.reader.get_entries.return_value = Entries([], [], [])
    result = run("--no-attendance", env=TOKENS)
    assert result.exit_code == 0
    assert "All done, nothing to do." in result.output
    assert "Apply these changes?" not in result.output
    world.tempo.create_worklog.assert_not_called()


def test_timesheet_state_is_shown_after_the_sync(run, world):
    world.tempo.get_timesheet_state.return_value = "APPROVED"
    result = run("--no-attendance", env=TOKENS, input="n\n")
    assert result.exit_code == 0, result.output
    assert "Timesheet week 1 is in state APPROVED" in result.output
    world.tempo.submit_timesheet.assert_not_called()


def test_submit_with_configured_reviewer(run, world, config_file):
    body = (
        "[gtimelog_exporter]\njira_url = x\ntempo_url = y\njira_account_email = z\n"
        "no_attendance = 1\ntempo_reviewer_id = boss\n"
    )
    result = run(
        "--submit", env=TOKENS, input="n\ny\nmy comment\n", config=config_file(body)
    )
    assert result.exit_code == 0, result.output
    assert "submitted successfully" in result.output
    args, kwargs = world.tempo.submit_timesheet.call_args
    assert args[1] == "boss" and kwargs == {"comment": "my comment"}
    world.tempo.get_reviewers.assert_not_called()


def test_submit_choosing_the_reviewer(run, world):
    result = run("--submit", "--no-attendance", env=TOKENS, input="n\ny\n1\nthanks\n")
    assert result.exit_code == 0, result.output
    assert "tempo_reviewer_id = a1" in result.output
    assert world.tempo.submit_timesheet.call_args[0][1] == "a1"


def test_closed_timesheet_is_not_submitted(run, world):
    world.tempo.get_timesheet_state.return_value = "APPROVED"
    result = run("--submit", "--no-attendance", env=TOKENS, input="n\n")
    assert result.exit_code == 0
    world.tempo.submit_timesheet.assert_not_called()


def test_configuration_errors_are_reported_cleanly(run, tmp_path):
    result = run(config=str(tmp_path / "missing"))
    assert result.exit_code == 1
    assert "Error: Configuration file" in result.output
    assert "Traceback" not in result.output


def test_summary_shows_the_last_four_weeks_and_changes_nothing(run, world):
    world.tempo.get_worklogs.return_value = [
        Worklog(10, "ABC-1", 3600, date(2024, 1, 2), "work")
    ]
    result = run("--summary", env={"JIRA_API_TOKEN": "jt", "TEMPO_API_TOKEN": "tt"})
    assert result.exit_code == 0, result.output
    assert world.tempo.get_worklogs.call_count == 4
    assert world.tempo.get_timesheet_state.call_count == 4
    assert "Week 1 / 2024" in result.output
    assert "1h 00m" in result.output
    world.reader.get_entries.assert_not_called()
    world.tempo.create_worklog.assert_not_called()
    world.tempo.delete_worklog.assert_not_called()


def test_print_tempo_shows_the_tempo_worklogs_and_changes_nothing(run, world):
    world.tempo.get_worklogs.return_value = [
        Worklog(10, "ABC-1", 3600, date(2024, 1, 2), "work")
    ]
    # no Odoo password: the command does not need Odoo
    result = run("--print-tempo", env={"JIRA_API_TOKEN": "jt", "TEMPO_API_TOKEN": "tt"})
    assert result.exit_code == 0, result.output
    assert "ABC-1" in result.output and "Total 1h 00m" in result.output
    assert "Timesheet week 1 is in state OPEN" in result.output
    assert "Skipping Odoo attendances" not in result.output
    world.reader.get_entries.assert_not_called()
    world.tempo.create_worklog.assert_not_called()
    world.tempo.delete_worklog.assert_not_called()
