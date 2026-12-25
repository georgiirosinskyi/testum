"""Texts outside the pages follow the `language` option: CSV files, checker messages, the server's own pages."""

import csv
from types import SimpleNamespace

import pytest

from testum.checker_runner import run_checker
from testum.config import AppConfig
from testum.handlers.archive import left_aligned_headers
from testum.run_writer import RunData, RunWriter
from testum.server import QuizServer
from testum.session import Quiz, QuizRun
from testum.translations import ADMIN_TRANSLATIONS, CSV_TEXTS, TRANSLATIONS

ANSWERS_HEADER = {
    "uk": ["Дата і час", "ПІБ", "Питання", "Відповідь", "Правильна відповідь", "Результат", "Витрачено часу"],
    "en": ["Date and time", "Name", "Question", "Answer", "Correct answer", "Result", "Time taken"],
}


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def answer(is_correct):
    return {
        "user_id": "1",
        "username": "Olena",
        "question": "Q",
        "selected_answer": "A",
        "correct_answer": "B",
        "is_correct": is_correct,
        "time_taken_seconds": 1,
        "timestamp": "2026-12-10T10:00:00",
    }


@pytest.mark.parametrize("texts", [TRANSLATIONS, ADMIN_TRANSLATIONS, CSV_TEXTS])
def test_both_languages_have_the_same_keys(texts):
    assert texts["uk"].keys() == texts["en"].keys()


@pytest.mark.parametrize("language, results", [("uk", ["Вірно", "Помилка"]), ("en", ["Correct", "Incorrect"])])
async def test_csv_files_are_in_the_language_of_the_run(tmp_path, language, results):
    run = QuizRun(Quiz(title="Quiz"))
    run.register("Olena", {"grade": "9"})
    data = RunData(quiz="quiz.yaml", run=run, registration_fields=["Grade"])
    writer = RunWriter(str(tmp_path), lambda: data)
    writer.start("quiz.yaml", False, language)
    writer.add(answer(True))
    writer.add(answer(False))
    await writer.flush_answers()
    await writer.flush_users()

    rows = read_rows(writer.csv_file)
    assert rows[0] == ANSWERS_HEADER[language]
    assert [row[5] for row in rows[1:]] == results

    header = read_rows(writer.user_csv_file)[0]
    texts = CSV_TEXTS[language]
    assert header[:4] == [texts["number"], texts["name"], "Grade", texts["grade"]]
    assert len(set(header)) == len(header), "The grade column differs from a registration field named Grade"


def test_text_columns_are_left_aligned_in_both_languages():
    headers = left_aligned_headers(SimpleNamespace(config=AppConfig()))
    assert {"ПІБ", "Питання", "Name", "Question", "Answer", "username"} <= headers


@pytest.mark.parametrize(
    "code, answer_text",
    [("to_int(user_answer)", "x"), ("distance(user_answer)", "x"), ("direction_angle(user_answer)", "x")],
)
def test_checker_helpers_explain_the_format_in_the_language(code, answer_text):
    assert run_checker(code, answer_text, "en")[1].startswith("Wrong answer format")
    assert run_checker(code, answer_text, "uk")[1].startswith("Неправильний формат")


@pytest.mark.parametrize("language, title", [("uk", "Тестовий Quiz"), ("en", "Example quiz")])
async def test_example_quiz_is_in_the_language(tmp_path, language, title):
    config = AppConfig()
    config.language = language
    server = QuizServer(config)
    path = tmp_path / "default.yaml"
    await server.create_default_config_yaml(str(path))
    assert (await server.read_quiz(str(path))).title == title


@pytest.mark.parametrize("language, text", [("uk", "Доступні тести:"), ("en", "Available quizzes:")])
async def test_selection_page_is_in_the_language(tmp_path, language, text):
    config = AppConfig()
    config.language = language
    server = QuizServer(config)
    server.static_dir = str(tmp_path)
    server.library.quizzes_dir = str(tmp_path)
    await server.create_admin_selection_page()
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert text in page
    assert f'<html lang="{language}">' in page
    assert "{{" not in page
