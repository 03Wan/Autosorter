from __future__ import annotations

import configparser

import config


def test_atomic_text_write_replaces_complete_file(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("old", encoding="utf-8")
    config.atomic_write_text(str(path), "new content")
    assert path.read_text(encoding="utf-8") == "new content"
    assert not (tmp_path / "config.json.tmp").exists()


def test_save_config_reports_success(tmp_path, monkeypatch):
    target = tmp_path / "config.ini"
    monkeypatch.setattr(config, "CONFIG_FILE", str(target))
    parser = configparser.ConfigParser()
    parser["ui"] = {"theme": "dark"}
    assert config.save_config(parser)
    assert "theme = dark" in target.read_text(encoding="utf-8")


def test_allowed_extensions_are_an_exact_user_whitelist():
    parser = configparser.ConfigParser()
    parser["monitor"] = {"allowed_extensions": ".pdf,.custom"}

    assert config.get_allowed_extensions(parser) == {".pdf", ".custom"}

    config.set_allowed_extensions(parser, [])
    assert config.get_allowed_extensions(parser) == set()
