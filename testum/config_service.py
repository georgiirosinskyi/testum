"""The config file: loading with CLI overrides, the settings form, saving with rollback.

Nothing here knows the running server: it passes ``save_config`` a function that applies the new
configuration.
"""

import logging
import os
from io import StringIO
from pathlib import Path
from typing import Awaitable, Callable, List, Optional

import aiofiles
import yaml
from ruamel.yaml import YAML as RuamelYAML

from .config import DEFAULT_BACKGROUND_COLOR, AppConfig, load_config_from_yaml
from .system_language import default_language
from .utils import read_package_resource

logger = logging.getLogger(__name__)

# Top-level config keys the settings form edits: the ones a settings file exports and imports
# (never the master key, server or paths)
FORM_CONFIG_KEYS = ("language", "extra_answers_with_users_csv", "question_navigation", "registration", "appearance")


def config_form_data(parsed) -> dict:
    """Parts of a parsed config file the settings form edits (language, CSV, registration, appearance)."""
    if not isinstance(parsed, dict):
        parsed = {}
    registration = parsed.get("registration")
    appearance = parsed.get("appearance")
    if not isinstance(appearance, dict):
        appearance = {}
    return {
        "language": parsed.get("language") or default_language(),
        "extra_answers_with_users_csv": bool(parsed.get("extra_answers_with_users_csv", False)),
        "question_navigation": bool(parsed.get("question_navigation", False)),
        "registration": registration if isinstance(registration, dict) else {},
        "appearance": {
            "background_color": appearance.get("background_color") or DEFAULT_BACKGROUND_COLOR,
            "background_image": appearance.get("background_image") or "",
            "logo_left": appearance.get("logo_left") or "",
            "logo_right": appearance.get("logo_right") or "",
        },
    }


def form_settings(parsed) -> dict:
    """The sections of a parsed config the settings form edits, as they are in the file."""
    return {key: parsed[key] for key in FORM_CONFIG_KEYS if key in parsed} if isinstance(parsed, dict) else {}


def config_page_data(config_path: Optional[str]) -> dict:
    """Config file path, content and structured data for the settings page form editor."""
    # Config file content and structured data for the form editor (only if a config file was provided)
    config_content = None
    config_data = None
    if config_path:
        config_content = ""
        config_data = config_form_data({})
    if config_path and os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config_content = f.read()
            config_data = config_form_data(yaml.safe_load(config_content) if config_content.strip() else {})
        except Exception as e:
            logger.warning(f"Could not read config file: {e}")

    return {"configPath": config_path or None, "configContent": config_content, "configData": config_data}


def get_default_config_path() -> Optional[str]:
    """Get default config file path, creating one if it doesn't exist.

    Determines the appropriate location for the config file (binary directory
    or current working directory) and creates a default config file if none exists.
    A webquiz.yaml left from the time the project was called WebQuiz is used when
    there is no testum.yaml, so an update keeps the settings.

    Returns:
        Path to config file or None if creation failed
    """
    # Determine where to look for/create config file
    binary_dir = os.environ.get("TESTUM_BINARY_DIR")
    config_dir = Path(binary_dir) if binary_dir else Path.cwd()
    config_path = config_dir / "testum.yaml"

    # If config file exists, return it
    if config_path.exists():
        return str(config_path)

    old_config_path = config_dir / "webquiz.yaml"
    if old_config_path.exists():
        logger.info(f"Using the config file with the old name: {old_config_path} (rename it to testum.yaml)")
        return str(old_config_path)

    # Create default config file
    try:
        create_default_config_file(config_path)
        return str(config_path)
    except Exception as e:
        logger.warning(f"Could not create default config file at {config_path}: {e}")
        return None


def create_default_config_file(config_path: Path):
    """Create a default config file with example content.

    Args:
        config_path: Path where the config file should be created

    Raises:
        Various exceptions if file cannot be written
    """
    example_content = read_package_resource("server_config.yaml.example")

    with open(config_path, "w", encoding="utf-8") as f:
        f.write(example_content)
    logger.info(f"Created default config file: {config_path}")


def load_config_with_overrides(config_path: Optional[str] = None, **cli_overrides) -> AppConfig:
    """Load configuration with CLI parameter overrides.

    Priority: CLI parameters > environment variables > config file > defaults

    Args:
        config_path: Optional path to config file
        **cli_overrides: CLI parameters that override config file values

    Returns:
        AppConfig object with final merged configuration
    """
    # Use default config file if none provided
    if not config_path:
        config_path = get_default_config_path()

    # Start with config file or defaults
    if config_path:
        if os.path.exists(config_path):
            config = load_config_from_yaml(config_path)
            logger.info(f"Loaded configuration from: {config_path}")
        else:
            # Config file specified but doesn't exist - create from example
            create_default_config_file(Path(config_path))
            config = load_config_from_yaml(config_path)
            logger.info(f"Loaded configuration from newly created: {config_path}")
    else:
        config = AppConfig()
        logger.info("Using default configuration")

    # Apply CLI overrides
    for key, value in cli_overrides.items():
        if value is not None:  # Only override if CLI parameter was provided
            if key in ["host", "port", "url_format"]:
                setattr(config.server, key, value)
            elif key in ["quizzes_dir", "archive_dir", "static_dir"]:
                setattr(config.paths, key, value)
            elif key in ["master_key"]:
                setattr(config.admin, key, value)

    # Environment variable override for master key
    env_master_key = os.environ.get("TESTUM_MASTER_KEY")
    if env_master_key and not cli_overrides.get("master_key"):
        config.admin.master_key = env_master_key
        logger.info("Master key loaded from environment variable")

    # Store the actual config path that was used
    config.config_path = config_path

    return config


def restart_reasons(current: AppConfig, new_config: AppConfig, raw_config: Optional[dict] = None) -> List[str]:
    """Check which config changes require server restart.

    Only checks sections that were explicitly specified in the raw config.
    If a section is missing from raw_config, the user didn't change it.

    Args:
        current: Configuration the server runs with (CLI options applied)
        new_config: New configuration to compare with it
        raw_config: Raw parsed YAML data to check which sections were specified

    Returns:
        List of config paths that require restart (empty if none)
    """
    reasons = []
    raw_config = raw_config or {}

    # Check server config (only if server section was specified)
    if "server" in raw_config:
        server_data = raw_config.get("server", {})
        if "host" in server_data and current.server.host != new_config.server.host:
            reasons.append("server.host")
        if "port" in server_data and current.server.port != new_config.server.port:
            reasons.append("server.port")

    # Check paths (only if paths section was specified)
    if "paths" in raw_config:
        paths_data = raw_config.get("paths", {})
        if "quizzes_dir" in paths_data and current.paths.quizzes_dir != new_config.paths.quizzes_dir:
            reasons.append("paths.quizzes_dir")
        if "archive_dir" in paths_data and current.paths.archive_dir != new_config.paths.archive_dir:
            reasons.append("paths.archive_dir")
        if "static_dir" in paths_data and current.paths.static_dir != new_config.paths.static_dir:
            reasons.append("paths.static_dir")

    # Check master_key (only if admin.master_key was specified)
    if "admin" in raw_config:
        admin_data = raw_config.get("admin", {})
        if "master_key" in admin_data and current.admin.master_key != new_config.admin.master_key:
            reasons.append("admin.master_key")

    return reasons


def merge_config(current_content: Optional[str], changes: dict) -> str:
    """Text of a config file with the sections of the settings form merged into it.

    ruamel.yaml in round-trip mode keeps comments and blank lines between sections.
    """
    rt_yaml = RuamelYAML()
    rt_yaml.preserve_quotes = True
    rt_yaml.allow_unicode = True
    rt_yaml.indent(mapping=2, sequence=4, offset=2)

    current_config = None
    if current_content and current_content.strip():
        try:
            current_config = rt_yaml.load(current_content)
        except Exception:
            current_config = None
    if not isinstance(current_config, dict):
        current_config = rt_yaml.load("{}\n") or {}

    # Shallow-merge each section so existing keys/comments inside a
    # section are kept when the form only sets some of them.
    for section_key, section_value in changes.items():
        if isinstance(section_value, dict) and isinstance(current_config.get(section_key), dict):
            for k, v in section_value.items():
                current_config[section_key][k] = v
        else:
            current_config[section_key] = section_value

    buf = StringIO()
    rt_yaml.dump(current_config, buf)
    return buf.getvalue()


class ConfigApplyError(Exception):
    """A saved configuration could not be applied; the config file has its previous text again."""


async def read_config_file(config_path: str) -> Optional[str]:
    """Text of the config file, None when there is no file."""
    if not os.path.exists(config_path):
        return None
    async with aiofiles.open(config_path, "r", encoding="utf-8") as f:
        return await f.read()


async def _write_config_file(config_path: str, content: str):
    """Write the config file with fsync for SD card/slow storage reliability."""
    async with aiofiles.open(config_path, "w", encoding="utf-8") as f:
        await f.write(content)
        await f.flush()
        os.fsync(f.fileno())


async def save_config(config_path: str, content: str, apply: Callable[[AppConfig], Awaitable[None]]):
    """Write the config file and apply it; the previous text comes back when that fails.

    Args:
        config_path: Path of the config file
        content: New, already validated text
        apply: Applies the configuration loaded from the new file to the running server

    Raises:
        ConfigApplyError: The new configuration could not be loaded or applied (the file is rolled back)
    """
    original_content = await read_config_file(config_path)
    await _write_config_file(config_path, content or "")
    logger.info(f"Configuration file updated: {config_path}")

    try:
        new_config = load_config_from_yaml(config_path)
        new_config.config_path = config_path
        await apply(new_config)
    except Exception as e:
        logger.error(f"Failed to apply config changes: {e}")
        if original_content is not None:
            await _write_config_file(config_path, original_content)
            logger.info("Configuration file rolled back to previous state")
        raise ConfigApplyError(str(e)) from e
