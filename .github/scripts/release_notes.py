"""Check the version of a release and write the text of its GitHub release.

Usage: python .github/scripts/release_notes.py notes.md

Prints the version. Stops when pyproject.toml and testum/__init__.py have different
versions or CHANGELOG.md has no section for it. See "Release Management" in README.md.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read_version(root):
    """Return the version, the same in both files that hold it."""
    versions = {}
    for name, pattern in (
        ("pyproject.toml", r'^version = "([^"]+)"'),
        ("testum/__init__.py", r'^__version__ = "([^"]+)"'),
    ):
        match = re.search(pattern, (root / name).read_text(encoding="utf-8"), re.MULTILINE)
        if not match:
            raise ValueError(f"{name} has no version")
        versions[name] = match.group(1)
    if len(set(versions.values())) != 1:
        raise ValueError(f"The versions differ: {versions}")
    version = versions["pyproject.toml"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(f"The version must be X.Y.Z: {version}")
    return version


def changelog_section(text, version):
    """Return the text under the `## <version> — <date>` heading."""
    match = re.search(rf"^## {re.escape(version)}(?=\s)[^\n]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    section = match.group(1).strip() if match else ""
    if not section:
        raise ValueError(f"CHANGELOG.md has no section for {version}")
    return section


def release_notes(root):
    """Return (version, text of the release): the changes, then how to install."""
    version = read_version(root)
    section = changelog_section((root / "CHANGELOG.md").read_text(encoding="utf-8"), version)
    install = (root / ".github" / "release_install.md").read_text(encoding="utf-8").replace("{VERSION}", version)
    return version, f"{section}\n\n{install}"


def main():
    try:
        version, notes = release_notes(ROOT)
    except ValueError as e:
        sys.exit(str(e))
    Path(sys.argv[1]).write_text(notes, encoding="utf-8", newline="\n")
    print(version)


if __name__ == "__main__":
    main()
