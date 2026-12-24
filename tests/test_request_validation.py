"""Malformed student requests get 400 (not 500), and wrong master keys are limited per IP address."""

import pytest
import requests

from conftest import custom_webquiz_server
from webquiz.config import WebQuizConfig
from webquiz.handlers.admin_auth import LOGIN_MAX_FAILURES, LOGIN_WINDOW_SECONDS, is_master_key, login_wait_seconds
from webquiz.server import TestingServer

QUIZ = {
    "title": "Validation",
    "allow_skip_questions": True,
    "questions": [
        {"question": "One", "options": ["A", "B", "C"], "correct_answer": 1},
        {"question": "Many", "options": ["A", "B", "C"], "correct_answer": [0, 2]},
    ],
}


@pytest.fixture
def quiz_url():
    with custom_webquiz_server(quizzes={"default.yaml": QUIZ}) as (proc, port):
        yield f"http://localhost:{port}"


def assert_bad_request(response, context):
    assert response.status_code == 400, (context, response.text)
    assert response.json()["error"], context


def test_malformed_bodies_get_400(quiz_url):
    user_id = requests.post(f"{quiz_url}/api/register", json={"username": "user"}).json()["user_id"]

    for method, path in [
        ("POST", "register"),
        ("PUT", "update-registration"),
        ("POST", "submit-answer"),
        ("POST", "skip-question"),
        ("POST", "question-start"),
        ("POST", "finish-test"),
    ]:
        url = f"{quiz_url}/api/{path}"
        for body in (b"", b"{", b"\xff\xfe", b"[]", b'"text"', b"null", b"{}"):
            assert_bad_request(requests.request(method, url, data=body), (path, body))
        assert_bad_request(requests.request(method, url, json={"user_id": ["x"], "question_id": 1}), path)

    for path in ("submit-answer", "skip-question", "question-start"):
        for question_id in (None, "1", [1], {"a": 1}, True):
            body = {"user_id": user_id, "question_id": question_id, "selected_answer": 1}
            assert_bad_request(requests.post(f"{quiz_url}/api/{path}", json=body), (path, question_id))

    assert_bad_request(requests.post(f"{quiz_url}/api/register", json={"username": 5}), "username")


def test_wrong_answer_types_get_400_and_record_nothing(quiz_url):
    user_id = requests.post(f"{quiz_url}/api/register", json={"username": "user"}).json()["user_id"]
    url = f"{quiz_url}/api/submit-answer"

    for question_id in (1, 2):
        assert_bad_request(requests.post(url, json={"user_id": user_id, "question_id": question_id}), "missing")
        for answer in (None, "1", True, 1.5, {"a": 1}, [[0]], ["0"], [0, None]):
            body = {"user_id": user_id, "question_id": question_id, "selected_answer": answer}
            assert_bad_request(requests.post(url, json=body), (question_id, answer))

    # Nothing was stored: both questions still take their answers
    for question_id, answer in ((1, 1), (2, [0, 2])):
        body = {"user_id": user_id, "question_id": question_id, "selected_answer": answer}
        response = requests.post(url, json=body)
        assert response.status_code == 200
        assert response.json()["is_correct"] is True


def test_login_is_refused_after_too_many_wrong_keys():
    with custom_webquiz_server(config={"language": "en"}) as (proc, port):
        url = f"http://localhost:{port}/api/admin/auth"
        for _ in range(LOGIN_MAX_FAILURES):
            assert requests.post(url, json={"master_key": "wrong"}).status_code == 401

        response = requests.post(url, json={"master_key": "test123"})
        assert response.status_code == 429
        assert 1 <= int(response.headers["Retry-After"]) <= LOGIN_WINDOW_SECONDS
        assert "Too many" in response.json()["error"]


def test_successful_login_forgets_wrong_keys():
    with custom_webquiz_server() as (proc, port):
        url = f"http://localhost:{port}/api/admin/auth"
        for _ in range(2):
            for _ in range(LOGIN_MAX_FAILURES - 1):
                assert requests.post(url, json={"master_key": "wrong"}).status_code == 401
            assert requests.post(url, json={"master_key": "test123"}).status_code == 200


def test_login_wait_ends_with_the_window_and_is_per_address(monkeypatch):
    server = TestingServer(WebQuizConfig())
    now = 1000.0
    monkeypatch.setattr("webquiz.handlers.admin_auth.time.monotonic", lambda: now)
    server.login_failures["10.0.0.1"] = [now] * LOGIN_MAX_FAILURES

    assert login_wait_seconds(server, "10.0.0.1") == LOGIN_WINDOW_SECONDS
    assert login_wait_seconds(server, "10.0.0.2") == 0

    now += LOGIN_WINDOW_SECONDS
    assert login_wait_seconds(server, "10.0.0.1") == 0
    assert server.login_failures == {}


@pytest.mark.parametrize(
    "master_key, provided, expected",
    [
        ("ключ", "ключ", True),
        ("ключ", "інший", False),
        (12345, "12345", True),
        ("key", None, False),
        ("key", ["key"], False),
        ("key", "\ud800", False),
    ],
)
def test_master_key_comparison(master_key, provided, expected):
    server = TestingServer(WebQuizConfig())
    server.master_key = master_key
    assert is_master_key(server, provided) is expected
