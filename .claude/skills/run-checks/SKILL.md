---
name: run-checks
description: Set up the dev environment and run the tests and linters of gtimelog2odoo (uv, pytest, pre-commit). Use before committing or pushing, or when asked to check that the project is healthy.
---

# Run the checks

The project is a Python package managed with `uv` (see `pyproject.toml`).

1. Sync the environment: `uv sync`
2. Tests: `uv run pytest` (add `--cov` for coverage)
3. Linters and formatters: `uv run pre-commit run -a` (ruff check + format, codespell, basic hooks)

Rules:
- CI runs the same two commands (`.github/workflows/tests.yml` and `pre-commit.yml`): both must pass.
- Formatting fixes made by pre-commit belong in the commit that introduced the lines, not in a separate "format" commit.
- Do not add `Co-Authored-By` or any Claude mention to commits or PR descriptions.
