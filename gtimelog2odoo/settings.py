# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

import configparser
from dataclasses import dataclass, field, fields
from datetime import datetime
from pathlib import Path

from .periods import DateWindow, date_range_for_week, parse_week

NOT_BEFORE = datetime(2019, 4, 1)

MANDATORY_FIELDS = ("jira_url", "tempo_url", "jira_account_email")
ODOO_MANDATORY_FIELDS = ("odoo_url", "odoo_db", "odoo_user")


class ConfigError(Exception):
    """The configuration (file or options) is not usable."""


@dataclass
class Settings:
    """Everything the tool needs to run, whatever its origin (file, options, env)."""

    jira_url: str
    tempo_url: str
    jira_account_email: str
    date_window: DateWindow
    jira_api_token: str = ""
    tempo_api_token: str = ""
    odoo_url: str = ""
    odoo_db: str = ""
    odoo_user: str = ""
    odoo_password: str = ""
    odoo_port: str | None = None
    odoo_protocol: str | None = None
    no_attendance: bool = False
    line_format: str = ""
    tempo_reviewer_id: str | None = None
    aliases: dict = field(default_factory=dict)


def default_config_path():
    """Config file used when `-c` is not given.

    A `gtimelogrc` in the current directory wins, otherwise use gtimelog's own
    configuration file, which is where the `[gtimelog_exporter]` section lives.
    """
    local = Path.cwd() / "gtimelogrc"
    if local.exists():
        return local
    return Path.home() / ".config" / "gtimelog" / "gtimelogrc"


def parse_config(config_file, *, week=None, year=None, no_attendance=False):
    """Read the config file and return the `Settings` for the given week.

    Secrets (tokens, Odoo password) are not read from the file.
    """
    config_file = Path(config_file).expanduser().resolve()
    if not config_file.exists():
        raise ConfigError(f"Configuration file {config_file} does not exist.")

    config = configparser.ConfigParser()
    config.optionxform = str  # do not lowercase the aliases section!
    config.read(config_file)

    if not config.has_section("gtimelog_exporter"):
        raise ConfigError(
            f"Section [gtimelog_exporter] is not present in {config_file} config file."
        )

    values = dict(config.items("gtimelog_exporter"))
    no_attendance = bool(no_attendance or values.get("no_attendance"))

    mandatory = list(MANDATORY_FIELDS)
    if not no_attendance:
        mandatory.extend(ODOO_MANDATORY_FIELDS)
    if any(name not in values for name in mandatory):
        raise ConfigError(
            f"Not all mandatory fields are present in {config_file} config file."
        )

    date_window = DateWindow(*date_range_for_week(*parse_week(week, year)))
    if date_window.start < NOT_BEFORE:
        raise ConfigError(
            "This script is not intended to manage attendences prior to April 1st, 2019"
        )

    aliases = {}
    if config.has_section("gtimelog_exporter:aliases"):
        aliases = dict(config.items("gtimelog_exporter:aliases"))

    computed = {"date_window", "aliases", "no_attendance"}
    secrets = {"jira_api_token", "tempo_api_token", "odoo_password"}
    known = {f.name for f in fields(Settings)} - computed - secrets
    return Settings(
        date_window=date_window,
        aliases=aliases,
        no_attendance=no_attendance,
        **{name: value for name, value in values.items() if name in known},
    )
