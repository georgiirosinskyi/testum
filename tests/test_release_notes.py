"""Tests of .github/scripts/release_notes.py: the version check and the text of a release."""

import importlib.util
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


@pytest.fixture
def project(tmp_path):
    def make(version="3.0.1", package_version=None):
        (tmp_path / "testum").mkdir()
        (tmp_path / ".github").mkdir()
        (tmp_path / "pyproject.toml").write_text(f'[tool.poetry]\nversion = "{version}"\n', encoding="utf-8")
        (tmp_path / "testum" / "__init__.py").write_text(
            f'__version__ = "{package_version or version}"\n', encoding="utf-8"
        )
        (tmp_path / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
        (tmp_path / ".github" / "release_install.md").write_text("pip install testum=={VERSION}\n", encoding="utf-8")
        return tmp_path

    return make


def test_notes_have_only_the_section_of_the_version(project):
    version, notes = script.release_notes(project())
    assert version == "3.0.1"
    assert notes == "### Нове\n\n- Перша.\n\npip install testum==3.0.1\n"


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


def test_versions_of_this_project_match():
    assert script.read_version(SCRIPT.parents[2])
