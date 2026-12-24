"""Checkers of text questions: no way out of their namespace, no freezing the server."""

import os
import signal
import subprocess
import sys
import time

import pytest
import requests

from webquiz.checker_runner import checker_violation, run_checker
from webquiz.config import WebQuizConfig
from webquiz.server import TestingServer
from tests.conftest import custom_webquiz_server

ESCAPES = [
    "().__class__.__base__.__subclasses__()",
    "g = (g.gi_frame.f_back.f_globals for _ in [1])\nfor x in g: pass",
    "'{0.__class__}'.format(user_answer)",
    "str.format('{0._' + '_class_' + '_}', 1)",
    "type(user_answer).mro()",
    "import os",
    "from os import system",
    "__builtins__",
    "assert to_int.__globals__",
]

ALLOWED = [
    "assert user_answer.strip() == '4', 'Expected 4'",
    "result = float(user_answer.strip())\nassert abs(result - math.sqrt(16)) < 0.01, f'Expected 4, got {result}'",
    "assert to_int(user_answer) == 42",
    "assert distance(user_answer) == 2000",
    "assert direction_angle(user_answer) == 2030",
    "for _ in range(3):\n    pass\nassert user_answer.lower().split() == ['a', 'b']",
    "_value = user_answer.replace(',', '.')\nassert float(_value) > 0",
]


@pytest.mark.parametrize("code", ESCAPES)
def test_escapes_are_rejected(code):
    assert checker_violation(code) is not None
    is_correct, error = run_checker(code, "1")
    assert is_correct is False
    assert "forbidden" in error


@pytest.mark.parametrize("code", ALLOWED)
def test_ordinary_checkers_are_allowed(code):
    assert checker_violation(code) is None


def test_quiz_validation_rejects_a_forbidden_checker():
    server = TestingServer(WebQuizConfig())
    errors = []
    quiz = {"questions": [{"question": "Q", "correct_value": "1", "checker": "().__class__"}]}
    assert server._validate_quiz_data(quiz, errors) is False
    assert any("__class__" in error for error in errors)


@pytest.fixture
def endless_checker_server():
    quiz = {
        "title": "Checker safety",
        "show_right_answer": True,
        "questions": [
            {"question": "Endless", "correct_value": "1", "checker": "while True:\n    pass"},
            {"question": "Two", "correct_value": "2", "checker": "assert user_answer.strip() == '2'"},
            {"question": "Escape", "correct_value": "3", "checker": "().__class__.__base__.__subclasses__()"},
        ],
    }
    with custom_webquiz_server(quizzes={"default.yaml": quiz}) as (proc, port):
        yield f"http://localhost:{port}"


def test_endless_checker_fails_the_answer_and_the_server_keeps_working(endless_checker_server):
    base_url = endless_checker_server
    user_id = requests.post(f"{base_url}/api/register", json={"username": "user"}).json()["user_id"]

    started = time.monotonic()
    response = requests.post(
        f"{base_url}/api/submit-answer",
        json={"user_id": user_id, "question_id": 1, "selected_answer": "1"},
        timeout=30,
    )
    assert response.status_code == 200
    assert response.json()["is_correct"] is False
    assert response.json()["checker_error"]
    assert time.monotonic() - started < 20

    # The checker processes were replaced: the next text answer is checked as usual
    response = requests.post(
        f"{base_url}/api/submit-answer",
        json={"user_id": user_id, "question_id": 2, "selected_answer": "2"},
        timeout=30,
    )
    assert response.status_code == 200
    assert response.json()["is_correct"] is True


def test_checker_from_a_hand_edited_quiz_cannot_escape(endless_checker_server):
    base_url = endless_checker_server
    user_id = requests.post(f"{base_url}/api/register", json={"username": "user"}).json()["user_id"]
    response = requests.post(
        f"{base_url}/api/submit-answer",
        json={"user_id": user_id, "question_id": 3, "selected_answer": "3"},
        timeout=30,
    )
    assert response.status_code == 200
    assert response.json()["is_correct"] is False
    assert "forbidden" in response.json()["checker_error"]


POOL_WITH_A_RUNNING_CHECKER = """
import time
from webquiz.checker_runner import CheckerPool, run_checker

executor = CheckerPool(max_workers=2)._get_executor()
executor.submit(run_checker, "pass", "").result()
executor.submit(run_checker, "while True: pass", "")
executor.submit(run_checker, "pass", "").result()
print(*executor._processes, flush=True)
time.sleep(60)
"""


def test_checker_processes_end_with_a_killed_server():
    server = subprocess.Popen([sys.executable, "-c", POOL_WITH_A_RUNNING_CHECKER], stdout=subprocess.PIPE, text=True)
    pids = [int(pid) for pid in server.stdout.readline().split()]
    assert pids
    server.kill()
    try:
        # The checker processes inherited the output: it closes only when all of them are gone
        server.communicate(timeout=15)
    except subprocess.TimeoutExpired:
        for pid in pids:
            os.kill(pid, signal.SIGTERM)
        raise AssertionError("The checker processes outlived the server")
