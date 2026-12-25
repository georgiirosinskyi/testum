"""Tests for the PyInstaller command of testum/build.py."""

from pathlib import Path
from unittest.mock import patch

import pytest

from testum import build


def test_binary_includes_all_asyncssh_modules():
    # asyncssh imports modules such as sk_eddsa by name: without this option the
    # binary builds, but stops on start with ModuleNotFoundError
    with patch.object(build.subprocess, "run") as run, patch.object(build.Path, "exists", return_value=True):
        build.main()

    cmd = run.call_args_list[-1].args[0]
    assert cmd[cmd.index("--collect-submodules") + 1] == "asyncssh"


@pytest.mark.parametrize("platform, has_icon", [("win32", True), ("darwin", False), ("linux", False)])
def test_windows_binary_has_the_icon(platform, has_icon):
    with (
        patch.object(build.sys, "platform", platform),
        patch.object(build.subprocess, "run") as run,
        patch.object(build.Path, "exists", return_value=True),
    ):
        build.main()

    cmd = run.call_args_list[-1].args[0]
    assert ("--icon" in cmd) == has_icon
    if has_icon:
        assert Path(cmd[cmd.index("--icon") + 1]).is_file()
    assert cmd[-1].endswith("binary_entry.py")
