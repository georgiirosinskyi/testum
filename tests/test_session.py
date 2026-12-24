"""The state of a quiz run without the server: registration, answering, time, finishing, results."""

from datetime import datetime, timedelta

import pytest

from webquiz.session import (
    TIME_LIMIT_GRACE_SECONDS,
    AlreadyAnswered,
    NotApproved,
    QuestionNotFound,
    Quiz,
    QuizRun,
    TimeIsUp,
)


def make_run(**settings):
    questions = [
        {"question": "One", "options": ["A", "B"], "correct_answer": 0},
        {"question": "Many", "options": ["A", "B", "C"], "correct_answer": [0, 2], "points": 1.5, "file": "a.txt"},
        {"question": "Text", "checker": "", "correct_value": "yes"},
    ]
    return QuizRun(Quiz.from_data({"title": "T", "questions": questions, **settings}), version="v1")


def give(run, participant, question_id, selected, is_correct):
    question = run.question_to_answer(participant, question_id)
    return run.answer(participant, question, selected, is_correct)


def rewind(participant, seconds):
    participant.started_at -= timedelta(seconds=seconds)


def test_quiz_defaults_and_question_ids():
    quiz = make_run().quiz
    assert [q["id"] for q in quiz.questions] == [1, 2, 3]
    assert (quiz.show_right_answer, quiz.show_final_list, quiz.time_limit, quiz.default_mark) == (True, True, 0, 2)
    assert [m["grade"] for m in quiz.marks] == [5, 4, 3]
    assert quiz.has_checkers is False


def test_random_order_keeps_sticky_questions_together():
    questions = [{"question": str(i), "options": ["A", "B"], "correct_answer": 0} for i in range(6)]
    questions[2]["stick_to_the_previous"] = questions[3]["stick_to_the_previous"] = True
    quiz = Quiz.from_data({"questions": questions})
    for _ in range(30):
        order = quiz.random_order()
        assert sorted(order) == [1, 2, 3, 4, 5, 6]
        start = order.index(2)
        assert order[start : start + 3] == [2, 3, 4]


def test_registration_token_and_usernames():
    run = make_run()
    ann = run.register("Ann", {"grade": "5"}, token="t")
    assert run.find_by_token("t") is ann
    assert run.find_by_token("other") is None
    assert run.find_by_token(None) is None
    assert run.username_taken("Ann")
    assert not run.username_taken("Ann", except_for=ann)
    assert ann.public_data()["grade"] == "5"


def test_a_field_cannot_change_the_state_of_the_user():
    participant = make_run().register("Ann", {"approved": "yes"}, approved=False)
    assert participant.approved is False


def test_the_test_starts_with_the_approval():
    run = make_run(allow_skip_questions=True)
    participant = run.register("Ann", {}, approved=False)
    assert participant.started_at is None and participant.question_states == {}
    with pytest.raises(NotApproved):
        run.check_approved(participant)
    with pytest.raises(NotApproved):
        run.skip(participant, 1)

    run.approve(participant)
    assert participant.started_at is not None
    assert participant.started_question_id == 1
    assert participant.question_states == {1: {"state": "think", "time_taken": None}}


def test_answers_in_any_order_finish_the_test():
    run = make_run()
    participant = run.register("Ann", {})
    give(run, participant, 3, "yes", True)
    give(run, participant, 1, 1, False)
    assert participant.stats is None and not run.all_completed()

    record = give(run, participant, 2, [2, 0], True)
    assert (record["selected_answer"], record["correct_answer"]) == ("A|C", "A|C")
    assert (record["file"], record["earned_points"]) == ("/attach/a.txt", 1.5)
    assert participant.finished_at is not None
    assert (participant.stats["correct_count"], participant.stats["earned_points"]) == (2, 2.5)
    assert [r["question_id"] for r in participant.stats["test_results"]] == [1, 2, 3]
    assert run.all_completed()


def test_a_question_is_answered_once():
    run = make_run()
    participant = run.register("Ann", {})
    question = run.question_to_answer(participant, 1)
    run.answer(participant, question, 0, True)
    assert run.stored_response(participant, 1, 0)["is_correct"] is True
    assert run.stored_response(participant, 1, 1) is None
    with pytest.raises(AlreadyAnswered):
        run.question_to_answer(participant, 1)
    with pytest.raises(AlreadyAnswered):
        run.answer(participant, question, 0, True)
    with pytest.raises(QuestionNotFound):
        run.question_to_answer(participant, 99)


def test_the_response_hides_the_right_answer():
    run = make_run(show_right_answer=False)
    participant = run.register("Ann", {})
    give(run, participant, 1, 0, True)
    assert set(run.stored_response(participant, 1, 0)) == {"time_taken", "message"}


def test_timing_follows_the_shown_question():
    run = make_run()
    participant = run.register("Ann", {})
    participant.question_started_at -= timedelta(seconds=30)
    run.start_question(participant, 1)  # Repeated notice: the start time stays
    assert participant.take_question_time(1) == pytest.approx(30, abs=1)
    assert participant.take_question_time(1) == 0

    run.start_question(participant, 2)
    participant.question_started_at -= timedelta(seconds=30)
    assert participant.take_question_time(3) == 0

    give(run, participant, 1, 0, True)
    run.start_question(participant, 1)  # Late notice after the answer
    assert participant.question_started_at is None
    assert participant.question_states[1]["state"] == "ok"


def test_skipped_question_can_be_answered_later():
    run = make_run(allow_skip_questions=True)
    participant = run.register("Ann", {})
    run.skip(participant, 1)
    run.skip(participant, 1)
    assert participant.skipped_questions == [1]
    assert participant.question_states[1]["state"] == "skip"
    assert run.next_question_index(participant) == 1
    give(run, participant, 1, 0, True)
    with pytest.raises(AlreadyAnswered):
        run.skip(participant, 1)


def test_a_question_whose_checker_runs_cannot_be_skipped():
    run = make_run(allow_skip_questions=True)
    participant = run.register("Ann", {})
    participant.in_progress[3] = None
    with pytest.raises(AlreadyAnswered):
        run.skip(participant, 3)


def test_time_limit_with_grace():
    run = make_run(time_limit=60)
    participant = run.register("Ann", {})
    assert participant.remaining_seconds == 60
    rewind(participant, 60 + TIME_LIMIT_GRACE_SECONDS - 5)
    assert participant.remaining_seconds == 0
    give(run, participant, 1, 0, True)

    rewind(participant, 10)
    with pytest.raises(TimeIsUp):
        run.question_to_answer(participant, 2)
    assert participant.finish_reason == "timeout"
    assert participant.finished_at == participant.deadline
    assert [a["time_taken"] for a in participant.answers[1:]] == [-1, -1]
    assert participant.stats["total_count"] == 1


def test_finish_does_not_change_a_finished_test():
    run = make_run()
    participant = run.register("Ann", {})
    assert run.finish(participant, "manual") is True
    finished_at = participant.finished_at
    assert run.finish(participant, "timeout") is False
    assert (participant.finished_at, participant.finish_reason) == (finished_at, "manual")
    assert finished_at <= datetime.now()


def test_answers_open_when_all_approved_users_finish():
    run = make_run(show_right_answer=False, show_answers_on_completion=True)
    ann, bob = run.register("Ann", {}), run.register("Bob", {})
    run.register("Waiting", {}, approved=False)
    run.finish(ann, "manual")
    results = run.final_results(ann)
    assert results["all_completed"] is False
    assert "correct_answer" not in results["test_results"][0] and "is_correct" not in results["test_results"][0]
    assert "correct_answer" in ann.stats["test_results"][0]  # The stored results stay whole

    run.finish(bob, "manual")
    assert run.final_results(ann)["test_results"][0]["correct_answer"] == "A"


def test_admin_opens_the_answers():
    run = make_run(show_right_answer=False, show_answers_on_completion=True)
    ann = run.register("Ann", {})
    run.register("Bob", {})
    run.finish(ann, "manual")
    run.force_all_completed = True
    assert "is_correct" in run.final_results(ann)["test_results"][0]


def test_nobody_registered_is_not_completed():
    assert make_run().all_completed() is False
