"""validation.py works without a server: messages come from the translation function it gets."""

import pytest

from webquiz.validation import validate_config_data, validate_quiz_data


def t(key, **params):
    return (key, params)


def quiz(**question):
    return {"questions": [{"question": "Q", "options": ["A", "B"], "correct_answer": 0, **question}]}


@pytest.mark.parametrize(
    "data, expected",
    [
        ([], ("quiz_not_dict", {})),
        ({"questions": []}, ("quiz_empty", {})),
        (quiz(correct_answer=2), ("q_correct_range", {"n": 1})),
        (quiz(options=5), ("q_options_list", {"n": 1})),
        (quiz(options=None), ("q_options_list", {"n": 1})),
        (quiz(points=0.125), ("q_points_decimals", {"n": 1, "places": 2})),
        (quiz(checker="import os"), ("q_checker_forbidden", {"n": 1, "name": "import"})),
    ],
)
def test_quiz_errors(data, expected):
    errors = []
    assert validate_quiz_data(data, t, errors) is False
    assert errors == [expected]


@pytest.mark.parametrize(
    "data, expected",
    [
        ([], ("config_not_dict", {})),
        ({"language": "de"}, ("language_invalid", {})),
        ({"language": "ru"}, ("language_invalid", {})),
        ({"server": {"port": 0}}, ("port_range", {})),
        ({"appearance": {"background_color": "red"}}, ("hex_color", {"field": "appearance.background_color"})),
        ({"quizzes": [{"name": "n", "folder": "f"}]}, ("quiz_item_missing", {"n": 1, "field": "download_path"})),
    ],
)
def test_config_errors(data, expected):
    errors = []
    assert validate_config_data(data, t, errors) is False
    assert errors == [expected]


def test_valid_data_without_an_error_list():
    assert validate_quiz_data(quiz(points=0.5), t) is True
    assert validate_config_data(None, t) is True
    assert validate_config_data({"server": {"port": 8080}}, t) is True
    assert validate_config_data({"server": {"port": "8080"}}, t) is False
