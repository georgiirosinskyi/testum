"""
Test CLI interface directory and file creation functionality.

This test verifies that the webquiz CLI creates the expected directories
and files when initialized.
"""

import pytest
import tempfile
import shutil
import os
import socket
import subprocess
import sys
import time

# CLI tests start a real server, so they need ports outside the 8080-8087 range
# used by the custom_webquiz_server fixture in conftest.py. Otherwise a CLI test
# running on one xdist worker holds a port another worker is trying to bind.
CLI_TEST_PORTS = [8090, 8091, 8092, 8093, 8094, 8095, 8096, 8097]


def cli_test_port():
    """Get a CLI-test port unique to the current pytest-xdist worker."""
    worker_id = os.environ.get("PYTEST_XDIST_WORKER", "master")
    if isinstance(worker_id, str) and worker_id.startswith("gw"):
        try:
            return CLI_TEST_PORTS[int(worker_id[2:]) % len(CLI_TEST_PORTS)]
        except ValueError:
            pass
    return CLI_TEST_PORTS[0]


def run_webquiz_cli_briefly(args=None):
    """Helper to start webquiz CLI briefly for directory creation tests."""
    args = list(args) if args else []
    # Always bind a worker-specific port unless the test sets one itself
    if "--port" not in args:
        args += ["--port", str(cli_test_port())]
    cmd = [sys.executable, "-m", "webquiz.cli"] + args
    # DEVNULL, not PIPE: an unread pipe fills up on Windows and blocks the server
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # The port opens after the server has created its files; a fixed pause is too short on a busy machine
    port = int(args[args.index("--port") + 1])
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and proc.poll() is None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.1)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(0.1)
    # Terminate the process
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    # On Windows the venv python is a launcher and the server is its child, which
    # keeps the port and the log file open for a moment after proc exits
    for _ in range(50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.1)
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                break
        time.sleep(0.1)


@pytest.fixture
def temp_dir():
    """Create a temporary directory for testing and change to it."""
    old_cwd = os.getcwd()
    temp_dir = tempfile.mkdtemp()
    os.chdir(temp_dir)
    try:
        yield temp_dir
    finally:
        os.chdir(old_cwd)
        shutil.rmtree(temp_dir)


def run_log(archive_dir):
    """The log of the (only) run in an archive folder."""
    runs = sorted(os.listdir(archive_dir))
    assert runs, f"No run folder in {archive_dir}"
    return os.path.join(archive_dir, runs[-1], "server.log")


def test_webquiz_cli_creates_all_files(temp_dir):
    """Test that webquiz CLI creates all expected directories and files."""
    run_webquiz_cli_briefly()
    print(f"Contents of temp_dir: {os.listdir(temp_dir)}")
    expected_dirs = ["quizzes", "archive", "static"]
    for dir_name in expected_dirs:
        dir_path = os.path.join(temp_dir, dir_name)
        assert os.path.exists(dir_path), f"Directory {dir_name} was not created by CLI command"
        assert os.path.isdir(dir_path), f"Path {dir_name} is not a directory"
    imgs_dir = os.path.join(temp_dir, "quizzes", "imgs")
    assert os.path.exists(imgs_dir), "quizzes/imgs directory was not created"
    default_quiz = os.path.join(temp_dir, "quizzes", "default.yaml")
    assert os.path.exists(default_quiz), "Default quiz file was not created by CLI command"
    assert os.path.isfile(run_log(os.path.join(temp_dir, "archive"))), "No log file was created by CLI command"
    index_file = os.path.join(temp_dir, "static", "index.html")
    assert os.path.exists(index_file), "index.html was not created in static directory"


def test_webquiz_cli_with_custom_directories(temp_dir):
    """Test that webquiz CLI respects custom directory arguments."""
    custom_quizzes = os.path.join(temp_dir, "my_quizzes")
    custom_archive = os.path.join(temp_dir, "my_archive")
    custom_static = os.path.join(temp_dir, "my_static")
    run_webquiz_cli_briefly(
        [
            "--quizzes-dir",
            custom_quizzes,
            "--archive-dir",
            custom_archive,
            "--static",
            custom_static,
        ]
    )
    custom_dirs = [custom_quizzes, custom_archive, custom_static]
    for dir_path in custom_dirs:
        assert os.path.exists(dir_path), f"Custom directory {dir_path} was not created"
        assert os.path.isdir(dir_path), f"Path {dir_path} is not a directory"
    default_quiz = os.path.join(custom_quizzes, "default.yaml")
    assert os.path.exists(default_quiz), "Default quiz file was not created in custom quizzes directory"


def test_webquiz_cli_handles_existing_directories(temp_dir):
    """Test that webquiz CLI handles pre-existing directories gracefully."""
    quizzes_dir = os.path.join(temp_dir, "quizzes")
    os.makedirs(quizzes_dir)
    custom_file = os.path.join(quizzes_dir, "custom.yaml")
    with open(custom_file, "w") as f:
        f.write("title: Custom Quiz\nquestions: []")
    run_webquiz_cli_briefly()
    assert os.path.exists(quizzes_dir)
    assert os.path.exists(custom_file)
    with open(custom_file, "r") as f:
        content = f.read()
        assert "Custom Quiz" in content
    for dir_name in ["archive", "static"]:
        dir_path = os.path.join(temp_dir, dir_name)
        assert os.path.exists(dir_path), f"Directory {dir_name} was not created"


def test_webquiz_cli_with_config_file(temp_dir):
    """Test that webquiz CLI respects configuration file."""
    # Create a custom config file
    config_content = """
server:
  host: "127.0.0.1"
  port: 9090

paths:
  quizzes_dir: "custom_quizzes"
  archive_dir: "custom_archive"
  static_dir: "custom_static"

admin:
  master_key: "test123"
"""
    config_file = os.path.join(temp_dir, "test_config.yaml")
    with open(config_file, "w") as f:
        f.write(config_content)

    run_webquiz_cli_briefly(["--config", config_file])

    # Check that custom directories from config were created
    expected_dirs = ["custom_quizzes", "custom_archive", "custom_static"]
    for dir_name in expected_dirs:
        dir_path = os.path.join(temp_dir, dir_name)
        assert os.path.exists(dir_path), f"Config directory {dir_name} was not created"
        assert os.path.isdir(dir_path), f"Path {dir_name} is not a directory"

    # Check that default quiz file was created in custom quizzes directory
    default_quiz = os.path.join(temp_dir, "custom_quizzes", "default.yaml")
    assert os.path.exists(default_quiz), "Default quiz file was not created in custom quizzes directory"


def test_webquiz_cli_config_file_with_cli_overrides(temp_dir):
    """Test that CLI arguments override configuration file settings."""
    # Create a config file with one set of paths
    config_content = """
paths:
  quizzes_dir: "config_quizzes"
  archive_dir: "config_archive"
  static_dir: "config_static"
"""
    config_file = os.path.join(temp_dir, "test_config.yaml")
    with open(config_file, "w") as f:
        f.write(config_content)

    # Run with config file but override some paths via CLI
    override_quizzes = os.path.join(temp_dir, "cli_override_quizzes")
    override_archive = os.path.join(temp_dir, "cli_override_archive")

    run_webquiz_cli_briefly(
        ["--config", config_file, "--quizzes-dir", override_quizzes, "--archive-dir", override_archive]
    )

    # CLI overrides should take precedence
    assert os.path.exists(override_quizzes), "CLI override for quizzes directory failed"
    assert os.path.exists(override_archive), "CLI override for archive directory failed"

    # Config file values should be used where no CLI override exists
    assert os.path.exists(os.path.join(temp_dir, "config_static")), "Config static directory not created"

    # Config directories that were overridden should NOT exist
    assert not os.path.exists(
        os.path.join(temp_dir, "config_quizzes")
    ), "Config quizzes dir should not exist (overridden)"
    assert not os.path.exists(
        os.path.join(temp_dir, "config_archive")
    ), "Config archive dir should not exist (overridden)"


def test_webquiz_cli_with_master_key(temp_dir):
    """Test that webquiz CLI accepts master key configuration."""
    # Test with master key via CLI argument
    run_webquiz_cli_briefly(["--master-key", "secret123"])

    # Check that all directories are still created normally
    expected_dirs = ["quizzes", "archive", "static"]
    for dir_name in expected_dirs:
        dir_path = os.path.join(temp_dir, dir_name)
        assert os.path.exists(dir_path), f"Directory {dir_name} was not created with master key"

    # Check that webquiz.yaml config file was created (it contains master key info)
    config_file = os.path.join(temp_dir, "webquiz.yaml")
    if os.path.exists(config_file):
        with open(config_file, "r") as f:
            content = f.read()
            # Config file should contain admin section when master key is set
            assert "admin:" in content or "master_key:" in content


def test_webquiz_cli_creates_webquiz_yaml_config(temp_dir):
    """Test that webquiz CLI creates a webquiz.yaml configuration file."""
    run_webquiz_cli_briefly()

    # Check that webquiz.yaml was created
    config_file = os.path.join(temp_dir, "webquiz.yaml")
    assert os.path.exists(config_file), "webquiz.yaml configuration file was not created"

    # Check that the config file contains expected sections
    with open(config_file, "r") as f:
        content = f.read()
        expected_sections = ["server:", "paths:", "admin:"]
        for section in expected_sections:
            assert section in content, f"Config file missing {section} section"


def test_webquiz_cli_version():
    """Test that --version prints the version of the package."""
    from webquiz import __version__

    result = subprocess.run(
        [sys.executable, "-m", "webquiz.cli", "--version"], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0
    assert result.stdout.strip() == f"webquiz {__version__}"


def test_webquiz_cli_port_override(temp_dir):
    """Test that --port overrides the port coming from the config file."""
    config_content = """
server:
  port: 9099
"""
    config_file = os.path.join(temp_dir, "test_config.yaml")
    with open(config_file, "w") as f:
        f.write(config_content)

    override_port = cli_test_port()
    run_webquiz_cli_briefly(["--config", config_file, "--port", str(override_port)])

    with open(run_log(os.path.join(temp_dir, "archive")), "r", encoding="utf-8") as f:
        log_content = f.read()

    assert f"Port: {override_port}" in log_content, "CLI --port was not applied"
    assert "Port: 9099" not in log_content, "Config port was used instead of the CLI override"
