"""Grading: whether an answer is right, its text for the CSV and the admin page, points, grades and final stats.

Functions without state; the server passes the question and the grade rules of the current quiz.
"""

import logging

from .checker_runner import run_checker
from .utils import normalize_points

logger = logging.getLogger(__name__)

#: Grade rules used when a quiz has no ``marks``
DEFAULT_MARKS = [
    {"grade": 5, "min_score": 95},
    {"grade": 4, "min_score": 80},
    {"grade": 3, "min_score": 60},
]
DEFAULT_MARK = 2


def answer_parts(answer, question) -> list:
    """Answer as a list of texts for the admin page: the typed text or the chosen options (image paths stay paths)."""
    if "checker" in question or isinstance(answer, str):
        return [str(answer)]
    options = question.get("options") or []
    indices = sorted(answer) if isinstance(answer, list) else [answer]
    return [options[i] if isinstance(i, int) and 0 <= i < len(options) else str(i) for i in indices]


def validate_answer(selected_answer, question):
    """Validate answer for single choice, multiple choice, and text input questions.

    For single answer: checks if selected index matches correct index.
    For multiple answers: validates all selected are correct, no incorrect
    selected, and minimum correct requirement is met.
    For text input: executes the checker code with the user's answer.

    Args:
        selected_answer: Integer index, list of integer indices, or string (for text input)
        question: Question dictionary with options and correct_answer (or checker for text)

    Returns:
        For choice questions: True if answer is correct, False otherwise
        For text questions: tuple (is_correct: bool, error_message: str or None)
    """
    # Handle text input questions (has checker)
    if "checker" in question:
        return execute_checker(selected_answer, question)

    correct_answer = question["correct_answer"]

    if isinstance(correct_answer, int):
        # Single answer question
        return selected_answer == correct_answer
    elif isinstance(correct_answer, list):
        # Multiple answer question
        if not isinstance(selected_answer, list):
            return False

        # Convert to sets for comparison
        selected_set = set(selected_answer)
        correct_set = set(correct_answer)

        # Check if any incorrect answers were selected
        if not selected_set.issubset(set(range(len(question["options"])))):
            return False  # Invalid option indices

        # Check if any incorrect answers were selected
        incorrect_selected = selected_set - correct_set
        if incorrect_selected:
            return False  # Any incorrect answer makes it wrong

        # Check minimum correct requirement
        min_correct = question.get("min_correct", len(correct_answer))
        correct_selected = selected_set & correct_set

        return len(correct_selected) >= min_correct
    else:
        return False  # Invalid correct_answer format


def execute_checker(user_answer, question):
    """Execute checker code to validate a text input answer.

    The checker code is executed in a restricted environment with limited
    builtins and access to the user's answer via the 'user_answer' variable.

    Args:
        user_answer: The user's text answer string
        question: Question dictionary with 'checker' code

    Returns:
        tuple: (is_correct: bool, error_message: str or None)
               is_correct is True if checker runs without exceptions
               error_message contains the exception message if validation failed
    """
    checker_code = question.get("checker", "")
    if not checker_code:
        # No checker code - consider correct if answer matches correct_value
        correct_value = question.get("correct_value", "")
        return (user_answer.strip() == correct_value.strip(), None)

    return run_checker(checker_code, user_answer)


def format_answer_text(answer_indices, options, is_text_question=False):
    """Format answer text for CSV with | separator for multiple answers.

    Args:
        answer_indices: Integer index, list of integer indices, or string (for text input)
        options: List of option strings (None for text questions)
        is_text_question: True if this is a text input question

    Returns:
        Formatted answer string (single option or pipe-separated options)
    """
    # Handle text input questions
    if is_text_question or isinstance(answer_indices, str):
        return str(answer_indices)

    if isinstance(answer_indices, int):
        # Validate index bounds
        if options and 0 <= answer_indices < len(options):
            return options[answer_indices]
        else:
            logger.warning(
                f"Invalid answer index {answer_indices} for options with length {len(options) if options else 0}"
            )
            return f"Invalid index: {answer_indices}"
    elif isinstance(answer_indices, list):
        # Sort indices and join corresponding option texts with |
        sorted_indices = sorted(answer_indices)
        valid_options = []
        for idx in sorted_indices:
            if options and 0 <= idx < len(options):
                valid_options.append(options[idx])
            else:
                logger.warning(
                    f"Invalid answer index {idx} in list for options with length {len(options) if options else 0}"
                )
                valid_options.append(f"Invalid index: {idx}")
        return "|".join(valid_options)
    else:
        return str(answer_indices)


def sort_marks(marks):
    """The usable ``marks`` rules of a quiz, best grade first (rules without a numeric ``min_score`` are ignored)."""
    return sorted(
        [
            m
            for m in marks
            if isinstance(m, dict)
            and "grade" in m
            and isinstance(m.get("min_score"), (int, float))
            and not isinstance(m.get("min_score"), bool)
        ],
        key=lambda x: x["min_score"],
        reverse=True,
    )


def get_mark(percentage, marks, default_mark):
    """Convert a score percentage into a grade using the quiz ``marks`` rules.

    Rules are sorted by ``min_score`` descending (see sort_marks); when none matches, ``default_mark`` is used.
    """
    for rule in marks:
        if percentage >= rule["min_score"]:
            return rule["grade"]
    return default_mark


def calculate_stats(answers, question_order, marks, default_mark) -> dict:
    """Final numbers of a finished test: answers in the order of the questions, counts, points, grade and time.

    Args:
        answers: Answers of the user, one per question (``time_taken`` is -1 for a question left unanswered)
        question_order: IDs of the questions in the order the user saw them
        marks: Grade rules from sort_marks
        default_mark: Grade below every rule
    """
    question_position = {}

    for idx, qid in enumerate(question_order):
        question_position[qid] = idx

    sorted_answers = sorted(
        answers,
        key=lambda a: question_position.get(a["question_id"], float("inf"))
    )

    # Calculate stats from user_answers
    correct_count = 0
    total_time = 0
    earned_points = 0
    total_points = 0

    for answer in sorted_answers:
        if answer["is_correct"]:
            correct_count += 1
        if answer["time_taken"] > 0:
            total_time += answer["time_taken"]
        earned_points += answer.get("earned_points", 1 if answer["is_correct"] else 0)
        total_points += answer.get("points", 1)

    # Points can be decimals, so round the running sums back to 2 decimals
    earned_points = normalize_points(earned_points)
    total_points = normalize_points(total_points)

    total_count = len(sorted_answers)
    percentage = round((correct_count / total_count) * 100) if total_count > 0 else 0
    points_percentage = round((earned_points / total_points) * 100) if total_points > 0 else 0

    # time_taken == -1 indicates a placeholder answer generated after the quiz timeout
    given_answers_count = len([a for a in sorted_answers if a["time_taken"] != -1])

    # The grade follows the points percentage, which equals the plain percentage when all points are 1
    mark = get_mark(points_percentage, marks, default_mark)

    return {
        # Copies, to avoid reference issues
        "test_results": [answer.copy() for answer in sorted_answers],
        "correct_count": correct_count,
        "total_count": given_answers_count,
        "percentage": percentage,
        "mark": mark,
        "earned_points": earned_points,
        "total_points": total_points,
        "points_percentage": points_percentage,
        "total_time": total_time,
    }
