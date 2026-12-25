"""
Docstring for testum.checker

A list of checker functions for different types of questions.
"""

__all__ = [
    "to_int",
    "distance",
    "direction_angle",
]


class AnswerFormatError(ValueError):
    """The answer cannot be read; the message is in the language of the interface (see run_checker).

    Args:
        key: Key of the message in translations.TRANSLATIONS
    """

    def __init__(self, key: str):
        super().__init__(key)
        self.key = key


def to_int(user_answer: str) -> int:
    """Convert user input to integer."""
    try:
        return int(user_answer.strip())
    except ValueError:
        raise AnswerFormatError("server_answer_not_integer") from None


def distance(user_answer: str) -> int:
    """
    Calculate the distance from the correct answer.

    Accepted formats:
    - "42"
    - "  42  "
    - "42m"
    - "42м"
    - "2км" (2000 meters)
    - "2km" (2000 meters)
    - "0.5km" (500 meters)
    - "2км." (2000 meters)

    """
    user_answer = user_answer.strip().rstrip(".").lower().replace("км", "km").replace("м", "m")
    try:
        if user_answer.endswith("km"):
            value = float(user_answer[:-2].strip())
            return int(value * 1000)
        elif user_answer.endswith("m"):
            value = float(user_answer[:-1].strip())
            return int(value)
        else:
            return int(float(user_answer))
    except Exception:
        raise AnswerFormatError("server_answer_not_distance") from None


def direction_angle(user_answer: str) -> int:
    """
    Convert user input to direction angle in degrees.

    Accepted formats:
    - "20" (2000)
    - "  20  " (2000)
    - "20-00" (2000)
    """
    user_answer = user_answer.strip()
    parts = user_answer.split("-")
    if len(parts) > 2:
        raise AnswerFormatError("server_answer_not_angle")

    try:
        degrees = int(parts[0].strip())
        minutes = int(parts[1].strip()) if len(parts) == 2 else 0
    except ValueError:
        raise AnswerFormatError("server_answer_not_angle") from None
    return degrees * 100 + minutes
