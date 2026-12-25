#!/usr/bin/env python3

import subprocess
import sys
import os
from pathlib import Path


def main():
    """Build a binary executable using PyInstaller."""

    # Get the project root directory
    project_root = Path(__file__).parent.parent

    # Check if PyInstaller is available
    try:
        subprocess.run(["pyinstaller", "--version"], check=True, capture_output=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("PyInstaller is not installed or not in PATH. Install it with: poetry install")
        sys.exit(1)

    # The pages built from frontend/ must exist, or the binary would ship without them
    ui_dir = project_root / "testum" / "ui"
    if not (ui_dir / "admin.html").exists():
        print("Frontend is not built. Run: cd frontend && npm ci && npm run build")
        sys.exit(1)

    # PyInstaller command - use the binary entry point
    binary_entry = project_root / "testum" / "binary_entry.py"
    cmd = [
        "pyinstaller",
        "--onefile",
        "--name",
        "testum",
        "--add-data",
        f"{project_root / 'testum' / 'img'}:testum/img",
        "--add-data",
        f"{project_root / 'testum' / 'templates'}:testum/templates",
        "--add-data",
        f"{ui_dir}:testum/ui",
        "--add-data",
        f"{project_root / 'testum' / 'server_config.yaml.example'}:testum/",
        # asyncssh imports its key and cipher modules by name, so PyInstaller does not see them
        "--collect-submodules",
        "asyncssh",
        "--hidden-import",
        "testum.server",
    ]
    # Only a Windows binary holds an icon: macOS needs an .app bundle for it, Linux a .desktop file
    if sys.platform == "win32":
        cmd += ["--icon", str(project_root / "assets" / "icon.ico")]
    cmd.append(str(binary_entry))

    print(f"Building binary with PyInstaller...")
    print(f"Working directory: {project_root}")

    # Run PyInstaller
    try:
        result = subprocess.run(cmd, cwd=project_root, check=True)
        print("\n[SUCCESS] Build completed successfully!")
        print(f"[INFO] Binary location: {project_root}/dist/testum")
        print("\n[INFO] To run the binary:")
        print("   ./dist/testum")
        print("   ./dist/testum --help")
        print("   ./dist/testum --master-key secret123")
    except subprocess.CalledProcessError as e:
        print(f"[ERROR] Build failed with exit code {e.returncode}")
        sys.exit(1)


if __name__ == "__main__":
    main()
