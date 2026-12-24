"""Tests for the PyInstaller command of webquiz/build.py."""

from unittest.mock import patch

from webquiz import build


def test_binary_includes_all_asyncssh_modules():
    # asyncssh imports modules such as sk_eddsa by name: without this option the
    # binary builds, but stops on start with ModuleNotFoundError
    with patch.object(build.subprocess, "run") as run, patch.object(build.Path, "exists", return_value=True):
        build.main()

    cmd = run.call_args_list[-1].args[0]
    assert cmd[cmd.index("--collect-submodules") + 1] == "asyncssh"
