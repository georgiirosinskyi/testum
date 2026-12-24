"""Start a built binary and check that it serves its pages.

Usage: python .github/scripts/check_binary.py dist/webquiz

A module that PyInstaller missed does not fail the build: the binary only stops
on start. The binary runs from a copy in a temp folder, because it creates its
config, quizzes and archive next to itself.
"""

import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

START_TIMEOUT = 90  # seconds; the first start unpacks the binary and may be scanned by the system
PAGES = ["/", "/admin/"]


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def stop(proc):
    """Stop the binary with its children: the server is a child of the PyInstaller bootloader."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    proc.wait(timeout=10)


def wait_for_page(proc, url):
    """Return None when the page answers 200, or the reason why it does not."""
    deadline = time.monotonic() + START_TIMEOUT
    error = "no answer"
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return f"the binary stopped with exit code {proc.returncode}"
        try:
            with urllib.request.urlopen(url, timeout=5):
                return None
        except urllib.error.HTTPError as e:
            return f"HTTP {e.code}"
        except OSError as e:
            error = str(e)
        time.sleep(0.5)
    return f"{error} in {START_TIMEOUT} s"


def main():
    binary = Path(sys.argv[1])
    port = free_port()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        copy = Path(shutil.copy2(binary, folder)).resolve()
        log_path = Path(folder) / "output.log"
        with open(log_path, "wb") as log:
            proc = subprocess.Popen(
                [str(copy), "--port", str(port)],
                cwd=folder,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=os.name != "nt",
            )
            try:
                for page in PAGES:
                    error = wait_for_page(proc, f"http://127.0.0.1:{port}{page}")
                    if error:
                        break
                    print(f"{page}: OK")
            finally:
                stop(proc)
        if error:
            output = log_path.read_text(encoding="utf-8", errors="replace")
            sys.stdout.reconfigure(errors="replace")
            print(output[-5000:])
            sys.exit(f"{binary} does not work: {page}: {error}")


if __name__ == "__main__":
    main()
