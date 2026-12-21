# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

import configparser
from getpass import getpass
from os import getenv
from pathlib import Path

from .periods import DateWindow, date_range_for_week, parse_week


def default_config_path():
    """Config file used when `-c` is not given.

    A `gtimelogrc` in the current directory wins, otherwise use gtimelog's own
    configuration file, which is where the `[gtimelog_exporter]` section lives.
    """
    local = Path.cwd() / "gtimelogrc"
    if local.exists():
        return local
    return Path.home() / ".config" / "gtimelog" / "gtimelogrc"


def parse_config(args):
    config_file = Path(args.config).expanduser().resolve()
    if not config_file.exists():
        raise Exception(f"Configuration file {config_file} does not exist.")

    config = configparser.ConfigParser()
    config.optionxform = str  # do not lowercase the aliases section!
    config.read(config_file)

    if not config.has_section("gtimelog_exporter"):
        raise Exception(
            f"Section [gtimelog_exporter] is not present in {config_file} config file."
        )

    result = dict(config.items("gtimelog_exporter"))
    mandatory_fields = [
        "jira_url",
        "tempo_url",
        "jira_account_email",
    ]

    if not (args.no_attendance or result.get("no_attendance")):
        mandatory_fields.extend(["odoo_url", "odoo_db", "odoo_user"])
    if any(fld not in result for fld in mandatory_fields):
        raise Exception(
            f"Not all mandatory fields are present in {config_file} config file."
        )

    week, year = parse_week(args)
    result["date_window"] = DateWindow(*date_range_for_week(week, year))

    if config.has_section("gtimelog_exporter:aliases"):
        result["aliases"] = dict(config.items("gtimelog_exporter:aliases"))
    else:
        result["aliases"] = {}

    return result


def get_odoo_conf(config, no_interactive):
    odoo_config = config.copy()
    odoo_password = getenv("ODOO_PASSWORD")
    if not odoo_password:
        if no_interactive:
            raise Exception(
                "Password missing in non-interactive, set with ODOO_PASSWORD"
            )
        odoo_password = getpass("Odoo password: ")
    odoo_config["odoo_password"] = odoo_password
    return odoo_config
