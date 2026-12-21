---
name: write-tests
description: Conventions for writing or extending tests in gtimelog2odoo. Use when adding a feature, fixing a bug, or increasing coverage before a refactor.
---

# Writing tests

- Tests live in `tests/` and mirror the modules: `gtimelog2odoo/periods.py` -> `tests/test_periods.py`.
- No network, no real gtimelog data, no real Odoo:
  - HTTP clients (`jira.py`, `tempo.py`): mock `requests` sessions (`unittest.mock`); build clients with `Client.__new__(Client)` to skip the login in `__init__`.
  - `gtimelog.py`: patch `gtimelog2odoo.gtimelog.Settings` and `TimeLog` and feed fake window entries.
  - The CLI (`cli.py`, Click): use `click.testing.CliRunner` (`input=` for the prompts, `env=` for the credentials) and replace `JiraClient`, `TempoClient` and `GtimelogParser` in `gtimelog2odoo.cli` by mocks (see `tests/test_cli.py`).
  - Use cases (`sync.py`) and `ui.py`: plain objects (`Plan`, `ApplyResult`, `Settings` from the `make_settings` fixture), mocks of the clients and `capsys`.
  - `ui.py` (Rich): replace `ui.console` by `Console(file=StringIO(), width=120, color_system=None)` (the `out` fixture of `tests/test_ui.py`) and assert on the plain text; prompts read from `builtins.input` (only valid answers, Rich asks again otherwise: a test answering something invalid forever never ends).
- Freeze time with `freezegun` (`@freeze_time(...)`) for anything relying on "now" (weeks, today's attendance).
- Shared fixtures (`make_settings`, `config_file`) are in `tests/conftest.py`.
- A known bug that is not fixed yet is pinned with `@pytest.mark.xfail(strict=True, reason=...)`, so fixing it flips the test and forces the marker removal.
- Pin the current behaviour first when refactoring; change the behaviour in a separate commit.
- New test files need the header described in the `file-headers` skill.

Run with `uv run pytest` (see the `run-checks` skill).
