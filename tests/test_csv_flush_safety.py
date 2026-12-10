"""Answers must not be lost while they are written to the run's CSV files."""

import asyncio
import csv

import pytest

from webquiz.config import WebQuizConfig
from webquiz.server import TestingServer

HEADER = "Дата і час"


def make_server(tmp_path):
    server = TestingServer(WebQuizConfig())
    server.users = {"100001": {"username": "Іван"}}
    server.csv_file = str(tmp_path / "answers.csv")
    server.user_csv_file = str(tmp_path / "users.csv")
    return server


def answer(question_id):
    return {
        "user_id": "100001",
        "username": "Іван",
        "question_id": question_id,
        "question": f"Питання {question_id}",
        "selected_answer": "A",
        "correct_answer": "A",
        "is_correct": True,
        "time_taken_seconds": 1,
        "timestamp": "2026-12-10T10:00:00",
    }


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


async def test_failed_write_keeps_answers_for_the_next_flush(tmp_path):
    server = make_server(tmp_path)
    good_path = server.csv_file
    # A folder in place of the file: opening it fails like a file locked by Excel or a full disk
    server.csv_file = str(tmp_path)
    server.user_responses.append(answer(1))

    with pytest.raises(OSError):
        await server.flush_responses_to_csv()
    assert len(server.user_responses) == 1

    server.csv_file = good_path
    await server.flush_responses_to_csv()
    assert server.user_responses == []
    rows = read_rows(good_path)
    assert rows[0][0] == HEADER
    assert [row[2] for row in rows[1:]] == ["Питання 1"]


async def test_concurrent_flushes_write_the_header_once(tmp_path):
    server = make_server(tmp_path)
    server.user_responses.append(answer(1))
    first = asyncio.ensure_future(server.flush_responses_to_csv())
    await asyncio.sleep(0)  # the first flush is writing now
    server.user_responses.append(answer(2))
    await asyncio.gather(first, server.flush_responses_to_csv())

    rows = read_rows(server.csv_file)
    assert [row[0] for row in rows].count(HEADER) == 1
    assert sorted(row[2] for row in rows[1:]) == ["Питання 1", "Питання 2"]
    assert server.user_responses == []


async def test_answer_arriving_during_the_final_flush_is_written(tmp_path):
    server = make_server(tmp_path)
    server.run_dir = str(tmp_path)
    server.user_responses.append(answer(1))

    flush_users = server._flush_users
    arrived = []

    async def flush_users_while_an_answer_arrives():
        if not arrived:
            arrived.append(True)
            server.user_responses.append(answer(2))
        await flush_users()

    server._flush_users = flush_users_while_an_answer_arrives
    async with server.csv_lock:
        await server._finish_run_locked()
        # switch_quiz resets the state right here: nothing may be left in memory
        assert server.user_responses == []

    rows = read_rows(server.csv_file)
    assert sorted(row[2] for row in rows[1:]) == ["Питання 1", "Питання 2"]


async def test_failed_extra_csv_keeps_its_rows_without_repeating_answers(tmp_path):
    server = make_server(tmp_path)
    good_path = str(tmp_path / "answers_with_users.csv")
    server.answers_with_users_csv_file = str(tmp_path)  # fails like a locked file
    server.user_responses.append(answer(1))

    with pytest.raises(OSError):
        await server.flush_responses_to_csv()
    assert server.user_responses == []
    assert len(server.answers_with_users_pending) == 1

    server.answers_with_users_csv_file = good_path
    server.user_responses.append(answer(2))
    await server.flush_responses_to_csv()

    assert [row[2] for row in read_rows(server.csv_file)[1:]] == ["Питання 1", "Питання 2"]
    extra = read_rows(good_path)
    assert [row[2] for row in extra[1:]] == ["Питання 1", "Питання 2"]
    assert server.answers_with_users_pending == []
