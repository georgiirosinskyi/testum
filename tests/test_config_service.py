"""config_service.py works without a server: merging the form, restart reasons, rollback."""

import copy

import pytest
import yaml

from webquiz.config import WebQuizConfig
from webquiz.config_service import (
    ConfigApplyError,
    config_page_data,
    form_settings,
    merge_config,
    restart_reasons,
    save_config,
)

CONFIG = """# Main settings
language: uk

registration:
  approve: true  # wait for the admin
  fields:
    - Клас
admin:
  master_key: secret
"""


def test_merge_keeps_comments_and_other_keys():
    text = merge_config(CONFIG, {"language": "en", "registration": {"approve": False}})
    assert "# Main settings" in text and "# wait for the admin" in text
    assert yaml.safe_load(text) == {
        "language": "en",
        "registration": {"approve": False, "fields": ["Клас"]},
        "admin": {"master_key": "secret"},
    }


@pytest.mark.parametrize("current", [None, "", "  \n", "- a list\n"])
def test_merge_into_nothing(current):
    assert yaml.safe_load(merge_config(current, {"language": "en"})) == {"language": "en"}


def test_form_settings_take_only_the_form_sections():
    assert set(form_settings(yaml.safe_load(CONFIG))) == {"language", "registration"}
    assert form_settings(None) == form_settings(["language"]) == {}


def test_page_data(tmp_path):
    assert config_page_data(None) == {"configPath": None, "configContent": None, "configData": None}
    path = tmp_path / "webquiz.yaml"
    assert config_page_data(str(path))["configContent"] == ""
    path.write_text(CONFIG, encoding="utf-8")
    data = config_page_data(str(path))
    assert data["configContent"] == CONFIG
    assert data["configData"]["registration"]["fields"] == ["Клас"]


def test_restart_reasons_only_for_sections_in_the_file():
    current = WebQuizConfig()
    new = copy.deepcopy(current)
    new.server.port, new.paths.archive_dir, new.admin.master_key = 9999, "other", "new"
    assert restart_reasons(current, new, {}) == []
    raw = {"server": {"port": 9999}, "paths": {"archive_dir": "other"}, "admin": {"master_key": "new"}}
    assert restart_reasons(current, new, raw) == ["server.port", "paths.archive_dir", "admin.master_key"]
    assert restart_reasons(new, new, raw) == []


async def test_save_applies_the_new_file(tmp_path):
    path = tmp_path / "webquiz.yaml"
    path.write_text(CONFIG, encoding="utf-8")
    applied = []

    async def apply(config):
        applied.append((config.language, config.config_path))

    await save_config(str(path), "language: en\n", apply)
    assert applied == [("en", str(path))]
    assert path.read_text(encoding="utf-8") == "language: en\n"


async def test_failed_apply_brings_the_old_file_back(tmp_path):
    path = tmp_path / "webquiz.yaml"
    path.write_text(CONFIG, encoding="utf-8")

    async def apply(config):
        assert path.read_text(encoding="utf-8") == "language: en\n"
        raise RuntimeError("broken")

    with pytest.raises(ConfigApplyError, match="broken"):
        await save_config(str(path), "language: en\n", apply)
    assert path.read_text(encoding="utf-8") == CONFIG
