import asyncio
import html
import json
import yaml
import os
import secrets
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from aiohttp import web
import aiofiles
import logging

from .config import AppConfig
from .config_service import (  # noqa: F401 (some names are only re-exported for the CLI and the tests)
    config_form_data,
    get_default_config_path,
    load_config_with_overrides,
)
from .translations import admin_text, get_translations
from .tunnel import TunnelManager
from .transfer import TransferManager
from . import archive
from .checker_runner import CheckerPool
from .grading import answer_parts, format_answer_text, validate_answer
from .handlers import admin_auth, admin_quizzes, admin_users, admin_ws, media, pages, participants
from .handlers import archive as archive_handlers
from .handlers import config as config_handlers
from .handlers import transfer as transfer_handlers
from .handlers import tunnel as tunnel_handlers
from .quiz_library import QuizLibrary
from .run_writer import RunData, RunWriter
from .session import (
    Participant,
    Quiz,
    QuizRun,
)
from .utils import (  # noqa: F401 (some names are only re-exported for the CLI and the tests)
    UI_DATA_MARKER,
    UI_DIR,
    UI_PAGES,
    copy_resource,
    ensure_directory_exists,
    error_middleware,
    get_client_ip,
    get_file_version,
    get_package_version,
    inject_page_data,
    log_startup_environment,
    normalize_points,
    read_package_resource,
    render_ui_page,
    sum_points,
)
from .validation import validate_config_data, validate_quiz_data

from testum import __version__ as package_version

# Logger will be configured in create_app() with custom log file
logger = logging.getLogger(__name__)

#: Modules with the routes, see handlers/__init__.py
HANDLER_MODULES = (
    participants,
    pages,
    media,
    admin_auth,
    admin_users,
    admin_quizzes,
    config_handlers,
    tunnel_handlers,
    transfer_handlers,
    archive_handlers,
    admin_ws,
)


class QuizServer:
    def __init__(self, config: AppConfig):
        """Initialize the server with its configuration.

        Args:
            config: AppConfig object with server settings
        """
        self.config = config
        self.quizzes_dir = config.paths.quizzes_dir
        self.library = QuizLibrary(self.quizzes_dir)  # Quiz files and folders
        self.master_key = config.admin.master_key
        self.admin_config = config.admin  # Store admin config for IP whitelist access
        self.current_quiz_file = None  # Will be set when quiz is selected
        # The current quiz, its users and their answers; every quiz switch or restart makes a new one
        self.run = QuizRun()
        self.archive_dir = config.paths.archive_dir
        self.static_dir = config.paths.static_dir
        # Files of the current run and the answers waiting to be written
        self.run_writer = RunWriter(self.archive_dir, self._run_data)
        # Processes that run the checkers of text questions
        self.checker_pool = CheckerPool()

        self.admin_websocket_clients: List[web.WebSocketResponse] = []  # Connected admin WebSocket clients

        # SSH Tunnel infrastructure
        self.tunnel_manager = None  # Will be initialized if tunnel is configured

        # File transfer between servers connected to the same tunnel server
        self.transfer = TransferManager(
            get_directories=lambda: {
                "quizzes": self.quizzes_dir,
                "archive": self.archive_dir,
                "images": os.path.join(self.quizzes_dir, "imgs"),
                "attachments": os.path.join(self.quizzes_dir, "attach"),
            },
            get_endpoint=lambda: self.tunnel_manager.get_public_endpoint() if self.tunnel_manager else None,
            notify=self.broadcast_to_admin_websockets,
            get_files_in_use=lambda: [self.run_writer.run_dir, self.current_quiz_file],
            get_language=lambda: self.config.language,
        )

        # Admin session storage for cookie-based authentication
        self.admin_sessions: Dict[str, datetime] = {}  # session_token -> creation_time
        self.login_failures: Dict[str, List[float]] = {}  # IP -> times (monotonic) of recent wrong master keys

        # Load translations based on language config
        self.translations = get_translations(config.language)

        # Preload templates
        self.templates = self._load_templates()

    def _t(self, key: str, **params) -> str:
        """Admin API message in the configured language (see ADMIN_TRANSLATIONS)."""
        return admin_text(self.config.language, key, **params)

    def _load_templates(self) -> Dict[str, str]:
        """Preload all templates at startup.

        Returns:
            Dictionary mapping template filenames to their content
        """
        templates = {}
        template_files = [
            "quiz_selection_required.html",
            "template_error.html",
        ]

        for template_file in template_files:
            try:
                templates[template_file] = read_package_resource(f"templates/{template_file}")
                logger.info(f"Loaded template: {template_file}")
            except Exception as e:
                logger.warning(f"Failed to load template {template_file}: {e}")

        for page in UI_PAGES:
            try:
                templates[f"ui/{page}"] = (UI_DIR / page).read_text(encoding="utf-8")
                logger.info(f"Loaded UI page: {page}")
            except OSError as e:
                logger.warning(f"Failed to load UI page {page} (run `npm run build` in frontend/): {e}")

        return templates

    def _ui_page_data(self, page: Optional[dict] = None) -> dict:
        """Data a built frontend page receives as window.__TESTUM__ (`page` holds the page's own data)."""
        data = {"language": self.config.language, "version": package_version}
        if page is not None:
            data["page"] = page
        return data

    def _run_data(self) -> RunData:
        """What run_writer writes to the files of the current run."""
        return RunData(
            quiz=self._current_quiz_name(),
            run=self.run,
            registration_fields=list(self.config.registration.fields or []),
        )

    async def apply_config_changes(self, new_config: AppConfig):
        """Apply hot-reloadable config changes to running server.

        Updates registration, admin.trusted_ips, quizzes, tunnel config.
        Reloads templates. Disconnects tunnel if connected (admin can reconnect).
        Does NOT change server, paths, or master_key.

        Args:
            new_config: New configuration loaded from file
        """
        # Update language and translations
        self.config.language = new_config.language
        self.translations = get_translations(new_config.language)

        # Update extra_answers_with_users_csv flag (takes effect on next quiz switch / quiz restart)
        self.config.extra_answers_with_users_csv = new_config.extra_answers_with_users_csv

        # Question navigation on the quiz page (the quiz restart after a config save regenerates the page)
        self.config.question_navigation = new_config.question_navigation

        # Update registration config
        self.config.registration = new_config.registration

        # Update the quiz page background (the quiz restart after a config save regenerates the page)
        self.config.appearance = new_config.appearance

        # Update admin.trusted_ips only (keep master_key unchanged)
        self.config.admin.trusted_ips = new_config.admin.trusted_ips

        # Update downloadable quizzes list
        self.config.quizzes = new_config.quizzes

        # Update tunnel config and disconnect if connected
        self.config.tunnel = new_config.tunnel
        if self.tunnel_manager:
            # Update tunnel manager's config reference
            self.tunnel_manager.config = new_config.tunnel
            # Disconnect if connected (admin can reconnect with new config)
            if self.tunnel_manager.status.get("connected"):
                logger.info("Disconnecting tunnel due to config change")
                await self.tunnel_manager.disconnect()

        # Reload templates (in case package was updated)
        self.templates = self._load_templates()

        logger.info("Configuration changes applied to running server")

    async def restart_current_quiz(self):
        """Restart currently running quiz, resetting all state.

        Reloads quiz file, regenerates index.html, notifies clients.
        Does nothing if no quiz is currently active.
        """
        if not self.current_quiz_file or not os.path.exists(self.current_quiz_file):
            return

        quiz_filename = self._current_quiz_name()
        try:
            await self.switch_quiz(quiz_filename)
            logger.info(f"Quiz restarted after config change: {quiz_filename}")
        except Exception as e:
            logger.error(f"Failed to restart quiz after config change: {e}")

    def _current_quiz_name(self):
        """Return the active quiz name relative to quizzes_dir (forward slashes), or None."""
        return self.library.relative_name(self.current_quiz_file) if self.current_quiz_file else None

    def _is_current_quiz(self, filename):
        path = self.library.resolve(filename)
        return bool(self.current_quiz_file and path) and os.path.realpath(self.current_quiz_file) == path

    async def switch_quiz(self, quiz_filename: str):
        """Switch to a different quiz file: a new run without users.

        Loads the questions, regenerates index.html and notifies connected WebSocket clients.

        Args:
            quiz_filename: Name of the quiz file to switch to

        Raises:
            ValueError: If quiz file doesn't exist
        """
        resolved_path = self.library.resolve(quiz_filename)
        if not resolved_path or not os.path.exists(resolved_path):
            raise ValueError(f"Quiz file not found: {quiz_filename}")
        quiz_filename = self.library.relative_name(resolved_path)
        quiz_path = os.path.join(self.quizzes_dir, *quiz_filename.split("/"))

        # Before anything changes, so a file that cannot be read leaves the current run as it is
        quiz = await self.read_quiz(quiz_path)

        async with self.run_writer.lock:
            # The previous run keeps everything its users did. No await between the last write
            # and the new run, so an answer cannot arrive after the write and vanish with the old run.
            await self.run_writer.finish_locked()
            self.run = QuizRun(quiz, version=secrets.token_hex(8))
            self.run_writer.clear()

            # New archive folder for the CSV files and the log of this run
            self.current_quiz_file = quiz_path
            self.run_writer.start(quiz_filename, self.config.extra_answers_with_users_csv, self.config.language)

        if quiz.has_checkers:
            # Start the checker processes now, so the first text answer does not wait for them
            self.checker_pool.warm_up()
        logger.info(
            f"Loaded {len(quiz.questions)} questions from {quiz_path}, "
            f"show_right_answer: {quiz.show_right_answer}, randomize_questions: {quiz.randomize_questions}, "
            f"show_answers_on_completion: {quiz.show_answers_on_completion}, time_limit: {quiz.time_limit}, "
            f"show_final_list: {quiz.show_final_list}"
        )
        self.run_writer.write_summary()

        # Regenerate index.html with new questions
        await self.create_default_index_html()

        img_path = Path(f"{self.static_dir}/img")
        copy_resource("img/top-left.png", img_path)
        copy_resource("img/top-right.png", img_path)

        # Users were cleared, so the admin page must drop its list of users waiting for approval
        await self.broadcast_to_admin_websockets(
            {
                "type": "quiz_switched",
                "current_quiz": quiz_filename,
                "pending_users": {},
                "requires_approval": self._requires_approval(),
                "quiz": self._admin_quiz_info(),
                "users": [],
            }
        )

        logger.info(f"Switched to quiz: {quiz_filename}, run folder: {self.run_writer.run_dir}")

    async def create_admin_selection_page(self):
        """Create a page informing admin to select a quiz first.

        Displays list of available quizzes and instructs admin to use
        the admin panel to select one.
        """
        ensure_directory_exists(self.static_dir)
        index_path = f"{self.static_dir}/index.html"

        # Get list of available quizzes for display
        available_quizzes = self.library.list_quizzes()
        quiz_list_html = ""
        for quiz in available_quizzes:
            if quiz["title"]:
                quiz_list_html += f"<li>{quiz['filename']} - {quiz['title']}</li>"
            else:
                quiz_list_html += f"<li>{quiz['filename']}</li>"

        # Load template and replace placeholders
        template_content = self.templates.get("quiz_selection_required.html", "")
        selection_html = template_content.replace("{{LANGUAGE}}", self.config.language)
        for key in ("title", "text", "list", "how", "button"):
            selection_html = selection_html.replace(f"{{{{{key.upper()}}}}}", self._t(f"selection_{key}"))
        selection_html = selection_html.replace("{{QUIZ_LIST}}", quiz_list_html)

        async with aiofiles.open(index_path, "w", encoding="utf-8") as f:
            await f.write(selection_html)
        logger.info(f"Created admin selection page: {index_path}")

    async def initialize_tunnel(self):
        """Initialize SSH tunnel if configured.

        Checks if tunnel is configured, validates/generates keys, but does not
        auto-connect. Connection is initiated by admin via button click.
        """
        if not self.config.tunnel.server:
            logger.info("SSH tunnel not configured, skipping initialization")
            return

        logger.info(f"Initializing SSH tunnel for server: {self.config.tunnel.server}")

        # Create tunnel manager
        self.tunnel_manager = TunnelManager(
            self.config.tunnel, local_port=self.config.server.port, get_language=lambda: self.config.language
        )

        # Set up status callback to broadcast changes to admin clients
        async def tunnel_status_callback(status):
            # Include configured and server fields in status updates
            tunnel_update = {
                "configured": True,
                "server": self.config.tunnel.server,
                "socket_name": self.config.tunnel.socket_name,
                **status,
            }
            await self.broadcast_to_admin_websockets({"type": "tunnel_status", "tunnel": tunnel_update})

        self.tunnel_manager.set_status_callback(tunnel_status_callback)

        # Ensure keys exist (generate if needed), but don't connect yet
        success, message = await self.tunnel_manager.ensure_keys_exist()

        if success:
            logger.info(f"SSH tunnel initialized successfully: {message}")
        else:
            logger.warning(f"SSH tunnel keys not ready: {message}")

    async def create_default_config_yaml(self, file_path: str = None):
        """Create default quiz YAML file with example questions.

        Args:
            file_path: Path where the file should be created (optional)
        """
        if file_path is None:
            file_path = self.config_file if hasattr(self, "config_file") else "config.yaml"
        if self.config.language == "en":
            title = "Example quiz"
            capital = ("What is the capital of Ukraine?", ["Kharkiv", "Lviv", "Kyiv", "Odesa"])
            addition = "What is 2 + 2?"
        else:
            title = "Тестовий Quiz"
            capital = ("Яка столиця України?", ["Харків", "Львів", "Київ", "Одеса"])
            addition = "Скільки буде 2 + 2?"
        default_questions = {
            "title": title,
            "show_right_answer": False,
            "show_answers_on_completion": True,
            "randomize_questions": False,
            "time_limit": 300,
            "allow_skip_questions": False,
            "marks": [
                {"grade": 5, "min_score": 95},
                {"grade": 4, "min_score": 80},
                {"grade": 3, "min_score": 60},
            ],
            "questions": [
                {
                    "question": addition,
                    "options": ["3", "4", "5", "6"],
                    "correct_answer": 1,
                },
                {
                    "question": capital[0],
                    "options": capital[1],
                    "correct_answer": 2,
                },
            ],
        }

        async with aiofiles.open(file_path, "w", encoding="utf-8") as f:
            await f.write(yaml.dump(default_questions, default_flow_style=False, allow_unicode=True))
        logger.info(f"Created default config file: {file_path}")

    async def read_quiz(self, quiz_file_path: str) -> Quiz:
        """Read a quiz file for a new run; raises when it cannot be read or parsed."""
        async with aiofiles.open(quiz_file_path, "r", encoding="utf-8") as f:
            return Quiz.from_data(yaml.safe_load(await f.read()), self._t("default_quiz_title"))

    async def load_questions(self):
        """Load questions based on available quiz files.

        Handles multiple scenarios:
        - No quiz files: creates default.yaml
        - Single quiz file: uses it automatically
        - Multiple files with default.yaml: uses default.yaml
        - Multiple files without default.yaml: requires admin selection
        """
        # Check if quizzes directory exists
        if not os.path.exists(self.quizzes_dir):
            os.makedirs(self.quizzes_dir)
            logger.info(f"Created quizzes directory: {self.quizzes_dir}")

        # Get available quiz files
        available_quizzes = self.library.list_quizzes()
        quiz_filenames = [q["filename"] for q in available_quizzes]

        if not available_quizzes:
            # No quiz files found, create default
            default_path = os.path.join(self.quizzes_dir, "default.yaml")
            await self.create_default_config_yaml(default_path)
            await self.switch_quiz("default.yaml")
        elif len(available_quizzes) == 1:
            # Only one quiz file - use it as default
            await self.switch_quiz(quiz_filenames[0])
            logger.info(f"Using single quiz file as default: {quiz_filenames[0]}")
        elif "default.yaml" in quiz_filenames or "default.yml" in quiz_filenames:
            # Multiple files but default.yaml exists - use it
            default_file = "default.yaml" if "default.yaml" in quiz_filenames else "default.yml"
            await self.switch_quiz(default_file)
            logger.info(f"Using explicit default file: {default_file}")
        else:
            # Multiple files but no default.yaml - don't load any quiz
            logger.info(f"Multiple quiz files found but no default.yaml - admin must select quiz first")
            await self.create_admin_selection_page()

    async def create_default_index_html(self):
        """Create default index.html file with embedded questions data.

        Embeds questions (without correct answers), registration fields,
        quiz title, and settings into the HTML template.
        """
        ensure_directory_exists(self.static_dir)
        index_path = f"{self.static_dir}/index.html"

        # Prepare questions data for client (without correct answers)
        questions_for_client = []
        for q in self.run.quiz.questions:
            # Check if this is a text input question (has checker)
            is_text_question = "checker" in q

            if is_text_question:
                # Text input question - no options, no correct_answer
                client_question = {
                    "id": q["id"],
                    "type": "text",
                    "default_value": q.get("default_value", ""),
                    "points": normalize_points(q.get("points", 1)),
                }
            else:
                # Choice question
                client_question = {
                    "id": q["id"],
                    "options": q["options"],
                    "is_multiple_choice": isinstance(q["correct_answer"], list),
                    "points": normalize_points(q.get("points", 1)),  # Default 1 point per question
                }
                # Include min_correct for multiple choice questions
                if isinstance(q["correct_answer"], list):
                    client_question["min_correct"] = q.get("min_correct", len(q["correct_answer"]))

            # Include question text if present
            if "question" in q and q["question"]:
                client_question["question"] = q["question"]
            # Include optional image attribute if present
            if "image" in q and q["image"]:
                client_question["image"] = q["image"]
            # Include optional file attribute if present (prepend /attach/ if not already there)
            if "file" in q and q["file"]:
                file_path = q["file"]
                if not file_path.startswith("/attach/"):
                    file_path = f"/attach/{file_path}"
                client_question["file"] = file_path

            questions_for_client.append(client_question)

        # Username label from config; falls back to the translation when not customized
        username_label = self.translations["username_label"]
        if hasattr(self.config, "registration") and getattr(self.config.registration, "username_label", None):
            username_label = self.config.registration.username_label

        registration_fields = []
        if hasattr(self.config, "registration") and self.config.registration.fields:
            for label in self.config.registration.fields:
                field = {"label": label, "name": label.lower().replace(" ", "_")}
                options = self._field_options(label)
                if options:
                    field["options"] = options
                registration_fields.append(field)

        page = {
            "title": self.run.quiz.title,
            "quizVersion": self.run.version or "",
            "questions": questions_for_client,
            "showRightAnswer": self.run.quiz.show_right_answer,
            "showFinalList": self.run.quiz.show_final_list,
            "questionNavigation": self.config.question_navigation,
            "usernameLabel": username_label,
            "registrationFields": registration_fields,
            "translations": self.translations,
            "background": {
                "color": self.config.appearance.background_color,
                "image": self.config.appearance.background_image,
            },
        }

        template = self.templates.get("ui/quiz.html")
        if template is None:
            html_content = "<h1>Frontend is not built</h1><p>Run <code>npm ci && npm run build</code> in <code>frontend/</code>.</p>"
        else:
            html_content = inject_page_data(template, self._ui_page_data(page))
            html_content = html_content.replace(
                "<title>Testum</title>", f"<title>{html.escape(self.run.quiz.title)}</title>"
            )
            # Relative asset URLs: the quiz page may be served under a reverse proxy prefix (server.url_format)
            html_content = html_content.replace('="/ui/', '="ui/')

        # Write to destination
        async with aiofiles.open(index_path, "w", encoding="utf-8") as f:
            await f.write(html_content)

    async def _broadcast_to_websocket_list(
        self, clients_list: List[web.WebSocketResponse], message: dict, client_type: str = "WebSocket"
    ):
        """Generic broadcast function for WebSocket clients.

        Sends message to all connected clients and removes closed connections.

        Args:
            clients_list: List of WebSocket client connections
            message: Dictionary to send as JSON
            client_type: Description of client type for logging

        Returns:
            List of active clients (closed connections removed)
        """
        if not clients_list:
            return []

        # Clean up closed connections and broadcast
        active_clients = []
        for ws in clients_list:
            if not ws.closed:
                try:
                    await ws.send_str(json.dumps(message))
                    active_clients.append(ws)
                except Exception as e:
                    logger.warning(f"Failed to send message to {client_type} client: {e}")

        return active_clients

    async def broadcast_to_admin_websockets(self, message: dict):
        """Broadcast message to all connected admin WebSocket clients.

        Args:
            message: Dictionary to send as JSON
        """
        self.admin_websocket_clients = await self._broadcast_to_websocket_list(
            self.admin_websocket_clients, message, "admin WebSocket"
        )

    def _field_options(self, field_label: str) -> list:
        """The values of a registration field to choose from (empty: the field takes any text)."""
        registration = getattr(self.config, "registration", None)
        return list((getattr(registration, "field_options", None) or {}).get(field_label) or [])

    def _is_field_option(self, field_label: str, value: str) -> bool:
        options = self._field_options(field_label)
        return not options or value in options

    def _registration_field_names(self) -> Dict[str, str]:
        """Label -> name (the key in requests and responses) of the configured registration fields."""
        labels = getattr(getattr(self.config, "registration", None), "fields", None) or []
        return {label: label.lower().replace(" ", "_") for label in labels}

    def _requires_approval(self) -> bool:
        return hasattr(self.config, "registration") and self.config.registration.approve

    def _admin_quiz_info(self) -> dict:
        """Current quiz summary for the admin overview page."""
        quiz = self.run.quiz
        return {
            "filename": self._current_quiz_name(),
            "title": quiz.title,
            "total_questions": len(quiz.questions),
            "total_points": sum_points(q.get("points", 1) for q in quiz.questions),
            "time_limit": quiz.time_limit or 0,
            "randomize_questions": bool(quiz.randomize_questions),
            "allow_skip_questions": bool(quiz.allow_skip_questions),
            "show_answers_on_completion": bool(quiz.show_answers_on_completion),
            "force_all_completed": self.run.force_all_completed,
            "requires_approval": self._requires_approval(),
            # Field name -> its values in their order (the overview sorts these fields by it)
            "field_options": {
                name: self._field_options(label)
                for label, name in self._registration_field_names().items()
                if self._field_options(label)
            },
            "questions": [
                {
                    "id": q["id"],
                    "question": q.get("question", ""),
                    "image": q.get("image"),
                    "points": normalize_points(q.get("points", 1)),
                    "correct_answer": answer_parts(
                        q.get("correct_value", "") if "checker" in q else q.get("correct_answer"), q
                    ),
                }
                for q in quiz.questions
            ],
        }

    def _admin_user_record(self, participant: Participant) -> dict:
        """Everything the admin overview shows about one user: status, progress, points, grade, timing."""
        # time_taken == -1 marks a placeholder for a question left unanswered when the test was finished
        given = [a for a in participant.answers if a["time_taken"] != -1]
        stats = participant.stats

        if not participant.approved:
            status = "pending"
        elif stats is not None:
            status = "time_up" if participant.finish_reason == "timeout" else "completed"
        else:
            status = "in_progress"

        start = participant.started_at
        elapsed = int(((participant.finished_at or datetime.now()) - start).total_seconds()) if start else None

        return {
            "user_id": participant.user_id,
            "username": participant.username,
            "registration_fields": participant.fields,
            "status": status,
            "registered_at": participant.registered_at,
            "answered": len(given),
            "correct": sum(1 for a in given if a["is_correct"]),
            "skipped": len(participant.skipped_questions),
            "earned_points": sum_points(a["earned_points"] for a in participant.answers),
            "mark": stats["mark"] if stats else None,
            "points_percentage": stats["points_percentage"] if stats else None,
            "elapsed_seconds": elapsed,
            "remaining_seconds": participant.remaining_seconds if status == "in_progress" else None,
            "question_order": self.run.question_ids(participant),
            "live_stats": participant.question_states,
            "answers": {
                str(question_id): answer_parts(result["selected_answer"], self.run.quiz.question(question_id))
                for question_id, result in participant.results.items()
            },
        }

    async def notify_admin_user_updated(self, participant: Participant):
        """Send the user's current record to the admin pages (unless the quiz has switched since)."""
        if participant.user_id in self.run.participants and self.admin_websocket_clients:
            await self.broadcast_to_admin_websockets(
                {"type": "user_updated", "user": self._admin_user_record(participant)}
            )

    def _validate_answer(self, selected_answer, question):
        """See grading.validate_answer."""
        return validate_answer(selected_answer, question)

    def _format_answer_text(self, answer_indices, options, is_text_question=False):
        """See grading.format_answer_text."""
        return format_answer_text(answer_indices, options, is_text_question)

    # Admin API endpoints

    def _validate_quiz_data(self, data, errors=None):
        """See validation.validate_quiz_data; messages are in the configured language."""
        return validate_quiz_data(data, self._t, errors)

    def _validate_config_data(self, data, errors=None):
        """See validation.validate_config_data; messages are in the configured language."""
        return validate_config_data(data, self._t, errors)


async def create_app(config: AppConfig):
    """Create and configure the application"""

    server = QuizServer(config)

    # The log goes into the folder of the current run (startup lines wait for the first run)
    logging.basicConfig(
        level=logging.INFO,
        format=archive.LOG_FORMAT,
        handlers=[archive.run_log_handler, logging.StreamHandler()],  # Also log to console
        force=True,  # Override any existing configuration
    )

    # Log startup environment information for troubleshooting
    log_startup_environment(config)

    # Initialize SSH tunnel if configured (checks keys, but doesn't auto-connect)
    await server.initialize_tunnel()

    # Load questions and create HTML with embedded data (CSV will be initialized in switch_quiz)
    await server.load_questions()

    # Start periodic flush task
    asyncio.create_task(server.run_writer.periodic_flush())

    @web.middleware
    async def quiz_version_middleware(request, handler):
        stale = participants.stale_quiz_response(server, request)
        if stale is not None:
            return stale
        return await handler(request)

    # Create app with middleware
    app = web.Application(middlewares=[error_middleware, quiz_version_middleware])

    async def stop_checker_processes(app):
        server.checker_pool.shutdown()

    app.on_cleanup.append(stop_checker_processes)

    for module in HANDLER_MODULES:
        module.register(app, server)

    # Ensure imgs and attach directories exist
    ensure_directory_exists(os.path.join(config.paths.quizzes_dir, "imgs"))
    ensure_directory_exists(os.path.join(config.paths.quizzes_dir, "attach"))
    app.router.add_static(
        "/imgs/",
        path=os.path.join(config.paths.quizzes_dir, "imgs"),
        show_index=True,
        name="imgs",
    )
    # Assets of the pages built from frontend/ (file names carry a content hash)
    if UI_DIR.is_dir():
        app.router.add_static("/ui/", path=UI_DIR, name="ui")
    else:
        logger.warning(f"Frontend build not found at {UI_DIR}; run `npm ci && npm run build` in frontend/")
    # Serve static files from configured static directory
    app.router.add_static("/", path=config.paths.static_dir, name="static")

    return app
