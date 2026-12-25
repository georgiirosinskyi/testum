"""Validation of quiz files and of the server configuration: structure, types and allowed values.

Pure functions: the messages come from the translation function passed as ``t``.
"""

import re

from .checker_runner import checker_violation
from .utils import POINTS_DECIMAL_PLACES

HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def validate_quiz_data(data, t, errors=None):
    """Validate quiz data structure.

    Checks for required fields, valid data types, correct answer indices,
    and optional settings like min_correct, show_right_answer, etc.

    Args:
        data: Quiz data dictionary to validate
        t: Translation function: t(key, **params) returns the message in the configured language
        errors: Optional list to append error messages to

    Returns:
        True if valid, False otherwise (errors list contains details)
    """
    if errors is None:
        errors = []

    if not isinstance(data, dict):
        errors.append(t("quiz_not_dict"))
        return False

    if "questions" not in data:
        errors.append(t("quiz_no_questions"))
        return False

    questions = data["questions"]
    if not isinstance(questions, list):
        errors.append(t("questions_not_list"))
        return False

    if len(questions) == 0:
        errors.append(t("quiz_empty"))
        return False

    for i, question in enumerate(questions):
        if not isinstance(question, dict):
            errors.append(t("q_not_dict", n=i + 1))
            continue

        # Check if this is a text input question (has checker)
        is_text_question = "checker" in question

        # Either question text OR image must be provided (for all question types)
        has_question = "question" in question and question["question"]
        has_image = "image" in question and question["image"]
        if not has_question and not has_image:
            errors.append(t("q_text_or_image", n=i + 1))

        if is_text_question:
            # Text input question validation
            # Optional fields: default_value, correct_value, checker
            if "default_value" in question and not isinstance(question["default_value"], str):
                errors.append(t("q_field_str", n=i + 1, field="default_value"))
            if "correct_value" in question and not isinstance(question["correct_value"], str):
                errors.append(t("q_field_str", n=i + 1, field="correct_value"))
            if "checker" in question and not isinstance(question["checker"], str):
                errors.append(t("q_field_str", n=i + 1, field="checker"))

            # Validate checker is valid Python syntax
            checker_code = question.get("checker", "")
            if checker_code and isinstance(checker_code, str):
                try:
                    compile(checker_code, f"<question {i+1} checker>", "exec")
                except SyntaxError as e:
                    errors.append(t("q_checker_syntax", n=i + 1, error=e.msg, line=e.lineno))
                else:
                    forbidden = checker_violation(checker_code)
                    if forbidden is not None:
                        errors.append(t("q_checker_forbidden", n=i + 1, name=forbidden))

        else:
            # Choice question validation
            # Validate required fields
            required_fields = ["options", "correct_answer"]
            for field in required_fields:
                if field not in question:
                    errors.append(t("q_missing_field", n=i + 1, field=field))

            # Validate options
            if "options" in question:
                options = question["options"]
                if not isinstance(options, list):
                    errors.append(t("q_options_list", n=i + 1))
                elif len(options) < 2:
                    errors.append(t("q_two_options", n=i + 1))
                elif not all(isinstance(opt, str) for opt in options):
                    errors.append(t("q_options_strings", n=i + 1))

        # Validate correct_answer (can be integer for single answer or list for multiple answers)
        # Only for choice questions (options that are not a list are reported above)
        if not is_text_question and "correct_answer" in question and isinstance(question.get("options"), list):
            correct_answer = question["correct_answer"]
            options_count = len(question["options"])

            if isinstance(correct_answer, int):
                # Single answer validation
                if correct_answer < 0 or correct_answer >= options_count:
                    errors.append(t("q_correct_range", n=i + 1))
            elif isinstance(correct_answer, list):
                # Multiple answers validation
                if len(correct_answer) == 0:
                    errors.append(t("q_correct_empty", n=i + 1))
                elif not all(isinstance(idx, int) for idx in correct_answer):
                    errors.append(t("q_correct_ints", n=i + 1))
                elif any(idx < 0 or idx >= options_count for idx in correct_answer):
                    errors.append(t("q_correct_array_range", n=i + 1))
                elif len(set(correct_answer)) != len(correct_answer):
                    errors.append(t("q_correct_duplicates", n=i + 1))
            else:
                errors.append(t("q_correct_type", n=i + 1))

        # Validate min_correct (only valid for multiple choice questions)
        if not is_text_question and "min_correct" in question:
            min_correct = question["min_correct"]
            if "correct_answer" not in question:
                errors.append(t("q_min_no_correct", n=i + 1))
            elif not isinstance(question["correct_answer"], list):
                errors.append(t("q_min_multiple_only", n=i + 1))
            elif not isinstance(min_correct, int):
                errors.append(t("q_min_int", n=i + 1))
            elif min_correct < 1:
                errors.append(t("q_min_positive", n=i + 1))
            elif min_correct > len(question["correct_answer"]):
                errors.append(t("q_min_exceeds", n=i + 1))

        # Validate points (valid for all question types)
        if "points" in question:
            points = question["points"]
            if isinstance(points, bool) or not isinstance(points, (int, float)):
                errors.append(t("q_points_number", n=i + 1))
            elif points <= 0:
                errors.append(t("q_points_positive", n=i + 1))
            elif round(points, POINTS_DECIMAL_PLACES) != points:
                errors.append(t("q_points_decimals", n=i + 1, places=POINTS_DECIMAL_PLACES))

        # Validate stick_to_the_previous (valid for all question types)
        if "stick_to_the_previous" in question:
            stick_value = question["stick_to_the_previous"]
            if not isinstance(stick_value, bool):
                errors.append(t("q_sticky_bool", n=i + 1))
            elif i == 0 and stick_value is True:
                errors.append(t("q_first_sticky"))

    # Validate optional top-level fields
    if "show_right_answer" in data and not isinstance(data["show_right_answer"], bool):
        errors.append(t("quiz_field_bool", field="show_right_answer"))

    if "randomize_questions" in data and not isinstance(data["randomize_questions"], bool):
        errors.append(t("quiz_field_bool", field="randomize_questions"))

    if "show_answers_on_completion" in data and not isinstance(data["show_answers_on_completion"], bool):
        errors.append(t("quiz_field_bool", field="show_answers_on_completion"))

    if "show_final_list" in data and not isinstance(data["show_final_list"], bool):
        errors.append(t("quiz_field_bool", field="show_final_list"))

    if "title" in data and not isinstance(data["title"], str):
        errors.append(t("quiz_title_str"))

    return len(errors) == 0


def validate_config_data(data, t, errors=None):
    """Validate server configuration data structure.

    All sections are optional - empty config is valid.
    Validates structure and types for server, paths, admin, registration, and quizzes sections.

    Args:
        data: Config data dictionary to validate
        t: Translation function: t(key, **params) returns the message in the configured language
        errors: Optional list to append error messages to

    Returns:
        True if valid, False otherwise (errors list contains details)
    """
    if errors is None:
        errors = []

    # Config can be None or empty dict - both are valid
    if data is None:
        return True

    if not isinstance(data, dict):
        errors.append(t("config_not_dict"))
        return False

    # Validate language (optional)
    if "language" in data:
        if data["language"] not in ("uk", "en"):
            errors.append(t("language_invalid"))

    # Validate extra_answers_with_users_csv (optional)
    if "extra_answers_with_users_csv" in data:
        if not isinstance(data["extra_answers_with_users_csv"], bool):
            errors.append(t("field_bool", field="extra_answers_with_users_csv"))

    # Validate question_navigation (optional)
    if "question_navigation" in data:
        if not isinstance(data["question_navigation"], bool):
            errors.append(t("field_bool", field="question_navigation"))

    # Validate server section (optional)
    if "server" in data:
        server = data["server"]
        if not isinstance(server, dict):
            errors.append(t("section_dict", field="server"))
        else:
            if "host" in server and not isinstance(server["host"], str):
                errors.append(t("field_str", field="server.host"))
            if "port" in server:
                if not isinstance(server["port"], int):
                    errors.append(t("port_int"))
                elif server["port"] < 1 or server["port"] > 65535:
                    errors.append(t("port_range"))

    # Validate paths section (optional)
    if "paths" in data:
        paths = data["paths"]
        if not isinstance(paths, dict):
            errors.append(t("section_dict", field="paths"))
        else:
            path_fields = ["quizzes_dir", "archive_dir", "static_dir"]
            for field in path_fields:
                if field in paths and not isinstance(paths[field], str):
                    errors.append(t("field_str", field=f"paths.{field}"))

    # Validate admin section (optional)
    if "admin" in data:
        admin = data["admin"]
        if not isinstance(admin, dict):
            errors.append(t("section_dict", field="admin"))
        else:
            if "master_key" in admin:
                if admin["master_key"] is not None and not isinstance(admin["master_key"], str):
                    errors.append(t("master_key_type"))
            if "trusted_ips" in admin:
                if not isinstance(admin["trusted_ips"], list):
                    errors.append(t("field_list", field="admin.trusted_ips"))
                elif not all(isinstance(ip, str) for ip in admin["trusted_ips"]):
                    errors.append(t("field_list_str", field="admin.trusted_ips"))

    # Validate registration section (optional)
    if "registration" in data:
        registration = data["registration"]
        if not isinstance(registration, dict):
            errors.append(t("section_dict", field="registration"))
        else:
            if "fields" in registration:
                if not isinstance(registration["fields"], list):
                    errors.append(t("field_list", field="registration.fields"))
                elif not all(isinstance(field, str) for field in registration["fields"]):
                    errors.append(t("field_list_str", field="registration.fields"))
            if "disabled_fields" in registration:
                if not isinstance(registration["disabled_fields"], list):
                    errors.append(t("field_list", field="registration.disabled_fields"))
                elif not all(isinstance(field, str) for field in registration["disabled_fields"]):
                    errors.append(t("field_list_str", field="registration.disabled_fields"))
            if "field_options" in registration:
                options = registration["field_options"]
                if not isinstance(options, dict):
                    errors.append(t("section_dict", field="registration.field_options"))
                else:
                    for label, values in options.items():
                        if not isinstance(values, list) or not all(
                            isinstance(value, str) and value.strip() for value in values
                        ):
                            errors.append(t("field_list_str", field=f"registration.field_options.{label}"))
            if "approve" in registration:
                if not isinstance(registration["approve"], bool):
                    errors.append(t("field_bool", field="registration.approve"))
            if "username_label" in registration:
                if not isinstance(registration["username_label"], str):
                    errors.append(t("field_str", field="registration.username_label"))

    # Validate appearance section (optional)
    if "appearance" in data:
        appearance = data["appearance"]
        if appearance is None:
            pass
        elif not isinstance(appearance, dict):
            errors.append(t("section_dict", field="appearance"))
        else:
            color = appearance.get("background_color")
            if color is not None and (not isinstance(color, str) or not HEX_COLOR_RE.match(color)):
                errors.append(t("hex_color", field="appearance.background_color"))
            for key in ("background_image", "logo_left", "logo_right"):
                image = appearance.get(key)
                if image is not None and not isinstance(image, str):
                    errors.append(t("field_str", field=f"appearance.{key}"))

    # Validate quizzes section (optional)
    if "quizzes" in data:
        quizzes = data["quizzes"]
        if not isinstance(quizzes, list):
            errors.append(t("section_list", field="quizzes"))
        else:
            for i, quiz in enumerate(quizzes):
                if not isinstance(quiz, dict):
                    errors.append(t("quiz_item_dict", n=i + 1))
                    continue

                # Check required fields for each quiz
                required_quiz_fields = ["name", "download_path", "folder"]
                for field in required_quiz_fields:
                    if field not in quiz:
                        errors.append(t("quiz_item_missing", n=i + 1, field=field))
                    elif not isinstance(quiz[field], str):
                        errors.append(t("quiz_item_str", n=i + 1, field=field))

    return len(errors) == 0
