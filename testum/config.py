import os
from pathlib import Path
from dataclasses import dataclass, field
import yaml
import logging

from typing import Dict, List, Optional

from .system_language import default_language

logger = logging.getLogger(__name__)


def resolve_path_relative_to_binary(path_str: str) -> str:
    """Resolve relative paths relative to binary directory when running as binary.

    When running as a PyInstaller binary, relative paths are resolved from the
    binary's directory. When running normally, paths are returned as-is.

    Args:
        path_str: Path string to resolve

    Returns:
        Resolved absolute path when running as binary, original path otherwise
    """
    if not path_str or os.path.isabs(path_str):
        return path_str

    binary_dir = os.environ.get("TESTUM_BINARY_DIR")
    if binary_dir:
        # Running as binary - resolve relative to binary directory
        resolved = Path(binary_dir) / path_str
        return str(resolved)
    else:
        # Running normally - return as-is (relative to cwd)
        return path_str


@dataclass
class ServerConfig:
    """Server configuration data class"""

    host: str = "0.0.0.0"
    port: int = 8080
    include_ipv6: bool = False
    url_format: str = "http://{IP}:{PORT}/"


# Replaced by paths.archive_dir; still accepted in old config files and ignored
REMOVED_PATH_KEYS = ("logs_dir", "csv_dir")


@dataclass
class PathsConfig:
    """Paths configuration data class"""

    quizzes_dir: str = None
    # One folder per quiz run (CSV files, log, summary), see the Archive section of the admin app
    archive_dir: str = None
    static_dir: str = None

    def __post_init__(self):
        if self.quizzes_dir is None:
            self.quizzes_dir = resolve_path_relative_to_binary("quizzes")
        if self.archive_dir is None:
            self.archive_dir = resolve_path_relative_to_binary("archive")
        if self.static_dir is None:
            self.static_dir = resolve_path_relative_to_binary("static")


@dataclass
class AdminConfig:
    """Admin configuration data class"""

    master_key: Optional[str] = None
    trusted_ips: List[str] = None

    def __post_init__(self):
        if self.trusted_ips is None:
            self.trusted_ips = ["127.0.0.1"]


@dataclass
class RegistrationConfig:
    """Registration configuration data class"""

    fields: List[str] = None
    disabled_fields: List[str] = None
    # Field label -> the values a user chooses from (in this order) instead of typing
    field_options: Dict[str, List[str]] = None
    approve: bool = False
    username_label: str = ""  # Empty = use translation for current language

    def __post_init__(self):
        if self.fields is None:
            self.fields = []
        if self.disabled_fields is None:
            self.disabled_fields = []
        if self.field_options is None:
            self.field_options = {}


DEFAULT_BACKGROUND_COLOR = "#1f2937"


@dataclass
class AppearanceConfig:
    """Look of the user quiz page"""

    background_color: str = DEFAULT_BACKGROUND_COLOR  # CSS hex color: #rgb or #rrggbb
    background_image: str = ""  # Image path (e.g. /imgs/background.jpg) or URL; empty = color only
    # Logos in the top corners (wide screens only): image path or URL; empty = no logo
    logo_left: str = ""
    logo_right: str = ""


@dataclass
class DownloadableQuiz:
    """Downloadable quiz configuration"""

    name: str
    download_path: str
    folder: str


@dataclass
class QuizzesConfig:
    """Downloadable quizzes configuration data class"""

    quizzes: List[DownloadableQuiz] = None

    def __post_init__(self):
        if self.quizzes is None:
            self.quizzes = []


@dataclass
class CheckerTemplate:
    """Checker template for text input questions"""

    name: str
    code: str


@dataclass
class CheckerTemplatesConfig:
    """Checker templates configuration data class"""

    templates: List[CheckerTemplate] = None

    def __post_init__(self):
        if self.templates is None:
            self.templates = []


@dataclass
class TunnelServerConfig:
    """Tunnel server configuration data class (fetched from server or provided locally)"""

    username: str
    socket_directory: str
    base_url: str


@dataclass
class TunnelConfig:
    """SSH Tunnel configuration data class"""

    server: Optional[str] = None
    public_key: Optional[str] = None
    private_key: Optional[str] = None
    socket_name: Optional[str] = None
    config: Optional[TunnelServerConfig] = None

    def __post_init__(self):
        """Resolve key paths relative to binary directory when running as binary"""
        if self.public_key:
            self.public_key = resolve_path_relative_to_binary(self.public_key)
        if self.private_key:
            self.private_key = resolve_path_relative_to_binary(self.private_key)


@dataclass
class AppConfig:
    """Main configuration data class"""

    language: str = field(default_factory=default_language)  # The language of the system
    extra_answers_with_users_csv: bool = False
    # Numbered question bar on the quiz page when the quiz does not allow skipping
    question_navigation: bool = False
    server: ServerConfig = field(default_factory=ServerConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)
    admin: AdminConfig = field(default_factory=AdminConfig)
    registration: RegistrationConfig = field(default_factory=RegistrationConfig)
    appearance: AppearanceConfig = field(default_factory=AppearanceConfig)
    quizzes: QuizzesConfig = field(default_factory=QuizzesConfig)
    tunnel: TunnelConfig = field(default_factory=TunnelConfig)
    checker_templates: CheckerTemplatesConfig = field(default_factory=CheckerTemplatesConfig)
    config_path: Optional[str] = None  # Path to the config file that was loaded


def load_config_from_yaml(config_path: str) -> AppConfig:
    """Load configuration from YAML file.

    Args:
        config_path: Path to the YAML configuration file

    Returns:
        AppConfig object with loaded configuration or defaults if file not found
    """
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config_data = yaml.safe_load(f)

        if not config_data:
            return AppConfig()

        # Create config objects from YAML data
        server_config = ServerConfig(**(config_data.get("server", {})))
        paths_data = dict(config_data.get("paths") or {})
        for removed in REMOVED_PATH_KEYS:
            if paths_data.pop(removed, None) is not None:
                logger.warning(f"paths.{removed} is no longer used: quiz data and logs are kept in paths.archive_dir")
        paths_config = PathsConfig(**paths_data)
        admin_config = AdminConfig(**(config_data.get("admin", {})))
        registration_config = RegistrationConfig(**(config_data.get("registration", {})))
        appearance_config = AppearanceConfig(**(config_data.get("appearance") or {}))
        if not appearance_config.background_color:
            appearance_config.background_color = DEFAULT_BACKGROUND_COLOR
        for key in ("background_image", "logo_left", "logo_right"):
            setattr(appearance_config, key, getattr(appearance_config, key) or "")

        # Parse downloadable quizzes configuration
        quizzes_data = config_data.get("quizzes", [])
        downloadable_quizzes = []
        if quizzes_data:
            for quiz_data in quizzes_data:
                downloadable_quizzes.append(
                    DownloadableQuiz(
                        name=quiz_data["name"], download_path=quiz_data["download_path"], folder=quiz_data["folder"]
                    )
                )
        quizzes_config = QuizzesConfig(quizzes=downloadable_quizzes)

        # Parse tunnel configuration
        tunnel_data = config_data.get("tunnel", {})
        tunnel_server_config = None

        # Check for nested config subsection
        if "config" in tunnel_data:
            config_subsection = tunnel_data.pop("config")  # Remove from dict to avoid unpacking error
            tunnel_server_config = TunnelServerConfig(**config_subsection)

        tunnel_config = TunnelConfig(**tunnel_data, config=tunnel_server_config)

        # Parse checker templates configuration
        checker_templates_data = config_data.get("checker_templates", [])
        checker_templates = []
        if checker_templates_data:
            for template_data in checker_templates_data:
                checker_templates.append(CheckerTemplate(name=template_data["name"], code=template_data["code"]))
        checker_templates_config = CheckerTemplatesConfig(templates=checker_templates)

        # Parse language setting
        language = config_data.get("language") or default_language()
        if language == "ru":
            logger.error("Language 'ru' is not supported, using 'uk'")
            language = "uk"

        # Parse extra_answers_with_users_csv setting
        extra_answers_with_users_csv = bool(config_data.get("extra_answers_with_users_csv", False))
        question_navigation = bool(config_data.get("question_navigation", False))

        return AppConfig(
            language=language,
            extra_answers_with_users_csv=extra_answers_with_users_csv,
            question_navigation=question_navigation,
            server=server_config,
            paths=paths_config,
            admin=admin_config,
            registration=registration_config,
            appearance=appearance_config,
            quizzes=quizzes_config,
            tunnel=tunnel_config,
            checker_templates=checker_templates_config,
        )
    except FileNotFoundError:
        logger.warning(f"Config file not found: {config_path}, using defaults")
        return AppConfig()
    except Exception as e:
        logger.error(f"Error loading config from {config_path}: {e}")
        return AppConfig()
