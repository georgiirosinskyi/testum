"""Answers must not be lost while they are written to the run's CSV files."""

import asyncio
import csv

import pytest

from webquiz.run_writer import RunData, RunWriter

HEADER = "Дата і час"


def make_writer(tmp_path):
    data = RunData(
        quiz="quiz.yaml",
        title="Quiz",
        questions=[],
        users={"100001": {"username": "Іван"}},
        user_answers={},
        registration_fields=[],
        marks=[],
        default_mark=2,
    )
    writer = RunWriter(str(tmp_path), lambda: data)
    writer.csv_file = str(tmp_path / "answers.csv")
    writer.user_csv_file = str(tmp_path / "users.csv")
    return writer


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
    writer = make_writer(tmp_path)
    good_path = writer.csv_file
    # A folder in place of the file: opening it fails like a file locked by Excel or a full disk
    writer.csv_file = str(tmp_path)
    writer.add(answer(1))

    with pytest.raises(OSError):
        await writer.flush_answers()
    assert len(writer.pending) == 1

    writer.csv_file = good_path
    await writer.flush_answers()
    assert writer.pending == []
    rows = read_rows(good_path)
    assert rows[0][0] == HEADER
    assert [row[2] for row in rows[1:]] == ["Питання 1"]


async def test_concurrent_flushes_write_the_header_once(tmp_path):
    writer = make_writer(tmp_path)
    writer.add(answer(1))
    first = asyncio.ensure_future(writer.flush_answers())
    await asyncio.sleep(0)  # the first flush is writing now
    writer.add(answer(2))
    await asyncio.gather(first, writer.flush_answers())

    rows = read_rows(writer.csv_file)
    assert [row[0] for row in rows].count(HEADER) == 1
    assert sorted(row[2] for row in rows[1:]) == ["Питання 1", "Питання 2"]
    assert writer.pending == []


async def test_answer_arriving_during_the_final_flush_is_written(tmp_path):
    writer = make_writer(tmp_path)
    writer.run_dir = str(tmp_path)
    writer.add(answer(1))

    flush_users = writer._flush_users
    arrived = []

    async def flush_users_while_an_answer_arrives():
        if not arrived:
            arrived.append(True)
            writer.add(answer(2))
        await flush_users()

    writer._flush_users = flush_users_while_an_answer_arrives
    async with writer.lock:
        await writer.finish_locked()
        # switch_quiz resets the state right here: nothing may be left in memory
        assert writer.pending == []

    rows = read_rows(writer.csv_file)
    assert sorted(row[2] for row in rows[1:]) == ["Питання 1", "Питання 2"]


async def test_failed_extra_csv_keeps_its_rows_without_repeating_answers(tmp_path):
    writer = make_writer(tmp_path)
    good_path = str(tmp_path / "answers_with_users.csv")
    writer.answers_with_users_csv_file = str(tmp_path)  # fails like a locked file
    writer.add(answer(1))

    with pytest.raises(OSError):
        await writer.flush_answers()
    assert writer.pending == []
    assert len(writer.answers_with_users_pending) == 1

    writer.answers_with_users_csv_file = good_path
    writer.add(answer(2))
    await writer.flush_answers()

    assert [row[2] for row in read_rows(writer.csv_file)[1:]] == ["Питання 1", "Питання 2"]
    extra = read_rows(good_path)
    assert [row[2] for row in extra[1:]] == ["Питання 1", "Питання 2"]
    assert writer.answers_with_users_pending == []
