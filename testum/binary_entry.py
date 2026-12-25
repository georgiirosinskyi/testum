#!/usr/bin/env python3
"""
Entry point for PyInstaller binary.
Sets executable directory for relative path resolution.
"""

import multiprocessing
import sys
import os
from pathlib import Path
import testum.cli


def hold_running_mutex():
    """Windows: tell the installer that the server is running (AppMutex in installer/testum.iss).

    The mutex lives until the process ends. The handle is not closed on purpose.
    """
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.CreateMutexW(None, False, "TestumServerRunning")


def main():
    hold_running_mutex()

    # The bootloader ignores PYTHONIOENCODING/PYTHONUTF8, and output redirected to a file on
    # Windows uses the ANSI code page, so the emoji in the startup messages would crash the server
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    # Set executable directory for relative path resolution
    # For PyInstaller binaries, we need to detect the correct executable path
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        # Running in a PyInstaller bundle
        exe_dir = Path(sys.argv[0]).parent.resolve()
    else:
        # Running normally (should not happen in binary_entry.py, but fallback)
        exe_dir = Path(sys.executable).parent

    os.environ["TESTUM_BINARY_DIR"] = str(exe_dir)

    # Change working directory to binary location (important for macOS)
    os.chdir(exe_dir)

    # Mark this as binary execution for browser auto-opening
    os.environ["TESTUM_IS_BINARY"] = "1"

    # Start the main application
    testum.cli.main()


if __name__ == "__main__":
    # Checker processes start the binary again: this runs them instead of a second server
    multiprocessing.freeze_support()
    main()
