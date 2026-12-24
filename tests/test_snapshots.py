"""Snapshots of whole quiz runs: every API response, the admin overview, the archive and the CSV files.

They pin the behaviour down before and during the refactoring of server.py. The tests use only
HTTP and the WebSocket, never the server's classes, so moving code around does not touch them.
IDs, dates and durations are replaced with placeholders.

After an intended change of behaviour rewrite the snapshots and read their diff:
    UPDATE_SNAPSHOTS=1 python -m pytest tests/test_snapshots.py
"""

import difflib
import json
import os
import re
from pathlib import Path

import requests
from websockets.sync.client import connect

from conftest import custom_webquiz_server, get_admin_session, get_page_data

SNAPSHOTS_DIR = Path(__file__).parent / "snapshots"

#: Measured times (floats). The integers 0 and -1 (no answer) and None have a meaning and stay.
SECONDS_KEYS = {"time_taken", "total_time"}
#: The same, but these are rounded, so even 0 depends on the speed
ROUNDED_SECONDS_KEYS = {"elapsed_seconds", "remaining_seconds", "avg_time_per_question"}

TEXT_PATTERNS = [
    (re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?"), "<datetime>"),
    (re.compile(r"\d\d\.\d\d\.\d{4} \d\d:\d\d:\d\d"), "<datetime>"),
    (re.compile(r"\d{4}-\d\d-\d\d-\d{6}-"), "<run date>-"),
    (re.compile(r"\b\d\d:\d\d:\d\d\b"), "<duration>"),
]


class Recorder:
    """Runs requests against a test server and collects their normalized results."""

    def __init__(self, port):
        self.base_url = f"http://localhost:{port}"
        self.port = port
        self.cookies = get_admin_session(port)
        self.user_ids = {}  # user_id -> name
        self.steps = []

    def normalize(self, value, key=None):
        if isinstance(value, dict):
            return {self.normalize(k): self.normalize(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [self.normalize(item) for item in value]
        if isinstance(value, str):
            for user_id, name in self.user_ids.items():
                value = value.replace(user_id, f"<id of {name}>")
            for pattern, placeholder in TEXT_PATTERNS:
                value = pattern.sub(placeholder, value)
            return value
        if isinstance(value, (int, float)):
            if key in ROUNDED_SECONDS_KEYS or (key in SECONDS_KEYS and isinstance(value, float)):
                return "<seconds>"
            if key == "size":
                return "<size>"
        return value

    def record(self, step, value):
        self.steps.append({"step": step, "result": self.normalize(value)})

    def call(self, step, method, path, body=None, admin=False):
        response = requests.request(
            method, f"{self.base_url}{path}", json=body, cookies=self.cookies if admin else None, timeout=30
        )
        data = response.json()
        if path == "/api/register" and response.ok:
            self.user_ids[data["user_id"]] = data["username"]
        self.record(step, {"status": response.status_code, "body": data})
        return data

    def register(self, name, **fields):
        return self.call(f"{name}: register", "POST", "/api/register", {"username": name, **fields})["user_id"]

    def user_call(self, path, user_id, method="POST", **body):
        details = " ".join(f"{key}={json.dumps(value, ensure_ascii=False)}" for key, value in body.items())
        step = f"{self.user_ids[user_id]}: {path} {details}".strip()
        return self.call(step, method, f"/api/{path}", {"user_id": user_id, **body})

    def answer(self, user_id, question_id, selected_answer):
        """Show the question and answer it, as the page does."""
        started = requests.post(
            f"{self.base_url}/api/question-start", json={"user_id": user_id, "question_id": question_id}, timeout=30
        )
        assert started.status_code == 200, started.text
        return self.user_call("submit-answer", user_id, question_id=question_id, selected_answer=selected_answer)

    def verify(self, user_id, note=""):
        step = f"{self.user_ids[user_id]}: verify-user {note}".strip()
        return self.call(step, "GET", f"/api/verify-user/{user_id}")

    def page(self):
        """Data of the quiz page: what a user can see before answering."""
        response = requests.get(f"{self.base_url}/", timeout=30)
        data = get_page_data(response.content.decode("utf-8"))["page"]
        data.pop("translations", None)
        assert data.pop("quizVersion")
        self.record("quiz page data", data)

    def overview(self):
        """First message of the admin WebSocket: the quiz and the records of all users."""
        cookie = "; ".join(f"{name}={value}" for name, value in self.cookies.items())
        with connect(f"ws://localhost:{self.port}/ws/admin", additional_headers={"Cookie": cookie}) as websocket:
            message = json.loads(websocket.recv(timeout=10))
        self.record("admin overview", {key: message[key] for key in ("type", "quiz", "users")})

    def archive(self):
        """The archive list and the content of every file except the log. The request flushes the current run."""
        response = requests.get(f"{self.base_url}/api/admin/archive", cookies=self.cookies, timeout=30)
        data = response.json()
        self.record("archive list", data)
        for run in data["runs"]:
            for file in run["files"]:
                if file["name"] == "server.log":
                    continue
                content = requests.get(
                    f"{self.base_url}/api/admin/archive/{run['name']}/{file['name']}?download=1",
                    cookies=self.cookies,
                    timeout=30,
                ).content.decode("utf-8")
                if file["name"] == "answers_with_users.csv":
                    # The last column is the time with fractions of a second
                    content = re.sub(r",(?!0\r?$)[\d.e-]+(\r?)$", r",<seconds>\1", content, flags=re.MULTILINE)
                self.record(f"file {run['name']}/{file['name']}", content.splitlines(keepends=True))

    def assert_matches(self, name):
        # Run names in the step titles carry dates too
        steps = [{"step": self.normalize(item["step"]), "result": item["result"]} for item in self.steps]
        actual = json.dumps(steps, ensure_ascii=False, indent=2) + "\n"
        path = SNAPSHOTS_DIR / f"{name}.json"
        if os.environ.get("UPDATE_SNAPSHOTS"):
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(actual.encode("utf-8"))  # Bytes: no \r\n on Windows
            return
        assert path.exists(), f"No snapshot {path}, create it with UPDATE_SNAPSHOTS=1"
        expected = path.read_text(encoding="utf-8")
        if actual != expected:
            diff = difflib.unified_diff(
                expected.splitlines(), actual.splitlines(), "snapshot", "actual", lineterm="", n=8
            )
            raise AssertionError(f"{name} differs from its snapshot:\n" + "\n".join(diff))


FULL_QUIZ = {
    "title": "Знімок",
    "show_right_answer": True,
    "allow_skip_questions": True,
    "marks": [{"grade": 12, "min_score": 90}, {"grade": 7, "min_score": 30}],
    "default_mark": 1,
    "questions": [
        {"question": "Один варіант", "options": ["A", "B", "C"], "correct_answer": 1},
        {
            "question": 'Кілька, з комою і "лапками"',
            "options": ["A", "B", "C", "D"],
            "correct_answer": [0, 2],
            "points": 2.5,
        },
        {"question": "Мінімум один", "options": ["A", "B", "C"], "correct_answer": [0, 1], "min_correct": 1},
        {
            "question": "Перевірка кодом",
            "checker": "assert to_int(user_answer) == 42, 'Не те число'",
            "correct_value": "42",
            "default_value": "0",
            "points": 0.1,
        },
        {"question": "Точний збіг", "checker": "", "correct_value": "Київ", "points": 0.2, "file": "data.txt"},
    ],
}


def test_run_with_approval_and_all_question_types(temp_dir):
    config = {
        "registration": {"approve": True, "fields": ["Клас", "Номер школи"], "field_options": {"Клас": ["9", "10"]}},
        "extra_answers_with_users_csv": True,
    }
    with custom_webquiz_server(config=config, quizzes={"grade 9/full.yaml": FULL_QUIZ}) as (proc, port):
        run = Recorder(port)  # The only quiz is selected at the start
        run.page()

        olena = run.register("Олена", клас="9", номер_школи="5")
        petro = run.register("Петро", клас="10", номер_школи="5")
        run.register("Чекає", клас="9", номер_школи="7")
        run.call("register: the name is taken", "POST", "/api/register", {"username": "Олена"})
        run.call(
            "register: not in the list", "POST", "/api/register", {"username": "x", "клас": "8", "номер_школи": "1"}
        )

        run.verify(olena, "before approval")
        run.user_call("submit-answer", olena, question_id=1, selected_answer=1)
        run.user_call("skip-question", olena, question_id=1)
        run.user_call("finish-test", olena)
        run.user_call("update-registration", petro, method="PUT", username="Петро П.")
        for user_id in (olena, petro):
            name = run.user_ids[user_id]
            run.call(f"approve {name}", "PUT", "/api/admin/approve-user", {"user_id": user_id}, admin=True)
        run.user_call("update-registration", petro, method="PUT", username="Пізно")

        # Олена answers everything correctly, not in order
        run.answer(olena, 1, 1)
        run.user_call("submit-answer", olena, question_id=1, selected_answer=1)  # A repeated request
        run.user_call("submit-answer", olena, question_id=1, selected_answer=2)  # Another answer
        run.answer(olena, 3, [1])
        run.user_call("skip-question", olena, question_id=2)
        run.verify(olena, "in the middle")
        run.archive()  # The next answers are appended to files that exist
        run.answer(olena, 2, [2, 0])
        run.answer(olena, 4, " 42 ")
        run.answer(olena, 5, "Київ")

        # Петро makes mistakes and leaves the rest
        run.answer(petro, 1, 0)
        run.answer(petro, 2, [0, 1])
        run.answer(petro, 4, "сорок")
        run.user_call("skip-question", petro, question_id=5)
        run.user_call("submit-answer", petro, question_id=99, selected_answer=1)
        run.user_call("finish-test", petro, reason="timeout")
        run.user_call("submit-answer", petro, question_id=3, selected_answer=[0])  # After the end

        run.verify(olena, "finished")
        run.verify(petro, "finished")
        run.overview()
        run.archive()
        run.assert_matches("run_with_approval")


HIDDEN_QUIZ = {
    "title": "Hidden answers",
    "show_right_answer": False,
    "show_answers_on_completion": True,
    "randomize_questions": True,
    "time_limit": 600,
    "questions": [
        {"question": "One", "options": ["A", "B"], "correct_answer": 0},
        # Everything sticks to the first question, so the "random" order is always 1, 2
        {
            "question": "Two",
            "checker": "assert user_answer == 'x'",
            "correct_value": "x",
            "stick_to_the_previous": True,
        },
    ],
}


def test_hidden_answers_and_quiz_switch(temp_dir):
    config = {"language": "en"}
    quizzes = {"hidden.yaml": HIDDEN_QUIZ, "other.yaml": {"title": "Other", "questions": HIDDEN_QUIZ["questions"][:1]}}
    with custom_webquiz_server(config=config, quizzes=quizzes) as (proc, port):
        run = Recorder(port)
        run.call("select the quiz", "POST", "/api/admin/switch-quiz", {"quiz_filename": "hidden.yaml"}, admin=True)
        run.page()

        ann = run.register("Ann")
        bob = run.register("Bob")
        run.user_call("skip-question", ann, question_id=1)  # Skipping is off
        run.answer(ann, 1, 0)
        run.answer(ann, 2, "y")
        run.verify(ann, "finished, the answers are hidden")
        run.answer(bob, 1, 1)
        run.answer(bob, 2, "x")
        run.verify(ann, "everyone finished, the answers are shown")
        run.overview()

        run.call("switch the quiz", "POST", "/api/admin/switch-quiz", {"quiz_filename": "other.yaml"}, admin=True)
        run.verify(ann, "after the switch")
        run.overview()
        run.archive()
        run.assert_matches("hidden_answers_and_switch")
