from pathlib import Path

from gtimelog2odoo.exporter import default_config_path


def test_local_gtimelogrc_wins(tmp_path, monkeypatch):
    (tmp_path / "gtimelogrc").write_text("")
    monkeypatch.chdir(tmp_path)
    assert default_config_path() == tmp_path / "gtimelogrc"


def test_falls_back_to_gtimelog_config_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert default_config_path() == Path.home() / ".config/gtimelog/gtimelogrc"
