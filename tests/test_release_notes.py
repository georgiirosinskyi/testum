"""Tests of .github/scripts/release_notes.py: the version check and the text of a release."""

import importlib.util
import re
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / ".github" / "scripts" / "release_notes.py"
spec = importlib.util.spec_from_file_location("release_notes", SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)

CHANGELOG = """# Історія змін

## 3.0.10 — 2027-01-02

- Десята.

## 3.0.1 — 2027-01-01

### Нове

- Перша.

## 3.0.0 — 2026-12-25
"""
CHANGELOG_EN = CHANGELOG.replace("Нове", "New").replace("Перша", "First").replace("Десята", "Tenth")


@pytest.fixture
def project(tmp_path):
    def make(version="3.0.1", package_version=None):
        (tmp_path / "testum").mkdir()
        (tmp_path / ".github").mkdir()
        (tmp_path / "pyproject.toml").write_text(f'[tool.poetry]\nversion = "{version}"\n', encoding="utf-8")
        (tmp_path / "testum" / "__init__.py").write_text(
            f'__version__ = "{package_version or version}"\n', encoding="utf-8"
        )
        (tmp_path / "CHANGELOG.md").write_text(CHANGELOG_EN, encoding="utf-8")
        (tmp_path / "CHANGELOG.uk.md").write_text(CHANGELOG, encoding="utf-8")
        for name, text in (("release_install.md", "Install"), ("release_install.uk.md", "Встановлення")):
            (tmp_path / ".github" / name).write_text(f"{text} testum=={{VERSION}}\n", encoding="utf-8")
        return tmp_path

    return make


def test_notes_have_only_the_section_of_the_version(project):
    version, notes = script.release_notes(project())
    assert version == "3.0.1"
    assert notes == (
        "<details>\n<summary><b>Українською</b></summary>\n\n"
        "### Нове\n\n- Перша.\n\nВстановлення testum==3.0.1\n\n</details>\n\n"
        "### New\n\n- First.\n\nInstall testum==3.0.1\n"
    )


def test_different_versions_are_refused(project):
    with pytest.raises(ValueError, match="differ"):
        script.release_notes(project(package_version="3.0.0"))


@pytest.mark.parametrize("version", ["3.0", "3.0.1rc1"])
def test_version_must_have_three_numbers(project, version):
    with pytest.raises(ValueError, match="X.Y.Z"):
        script.release_notes(project(version))


@pytest.mark.parametrize("version", ["3.0.2", "3.0.0"])
def test_missing_or_empty_section_is_refused(project, version):
    with pytest.raises(ValueError, match="no section"):
        script.release_notes(project(version))


def test_section_is_required_in_both_languages(project):
    root = project()
    (root / "CHANGELOG.uk.md").write_text("# Історія змін\n", encoding="utf-8")
    with pytest.raises(ValueError, match="CHANGELOG.uk.md has no section"):
        script.release_notes(root)


def test_versions_of_this_project_match():
    assert script.read_version(SCRIPT.parents[2])


def test_changelogs_have_the_same_versions_and_items():
    def outline(name):
        text = (SCRIPT.parents[2] / name).read_text(encoding="utf-8")
        versions = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
        return [(v.splitlines()[0], v.count("\n### "), v.count("\n- ")) for v in versions]

    assert outline("CHANGELOG.md") == outline("CHANGELOG.uk.md")
