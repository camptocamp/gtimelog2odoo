---
name: write-tests
description: Conventions for writing or extending tests in gtimelog2odoo. Use when adding a feature, fixing a bug, or increasing coverage before a refactor.
---

# Writing tests

- Tests live in `tests/` and mirror the modules: `gtimelog2odoo/periods.py` -> `tests/test_periods.py`.
- No network, no real gtimelog data, no real Odoo:
  - HTTP clients (`jira.py`, `tempo.py`): mock `requests` sessions (`unittest.mock`); build clients with `Client.__new__(Client)` to skip the login in `__init__`.
  - `gtimelog.py`: patch `gtimelog2odoo.gtimelog.Settings` and `TimeLog` and feed fake window entries.
  - Prompts: patch `builtins.input`; passwords: patch `gtimelog2odoo.settings.getpass`.
- Freeze time with `freezegun` (`@freeze_time(...)`) for anything relying on "now" (weeks, today's attendance).
- Shared fixtures (`make_args`, `config_file`) are in `tests/conftest.py`.
- A known bug that is not fixed yet is pinned with `@pytest.mark.xfail(strict=True, reason=...)`, so fixing it flips the test and forces the marker removal.
- Pin the current behaviour first when refactoring; change the behaviour in a separate commit.
- New test files need the header described in the `file-headers` skill.

Run with `uv run pytest` (see the `run-checks` skill).
