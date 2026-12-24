"""grading.py works without a server: marks, stats of a finished test and texts of answers."""

import pytest

from webquiz.grading import DEFAULT_MARK, DEFAULT_MARKS, answer_parts, calculate_stats, get_mark, sort_marks


@pytest.mark.parametrize("percentage, mark", [(100, 5), (95, 5), (94, 4), (80, 4), (60, 3), (59, 2), (0, 2)])
def test_default_marks(percentage, mark):
    assert get_mark(percentage, sort_marks(DEFAULT_MARKS), DEFAULT_MARK) == mark


def test_sort_marks_orders_rules_and_ignores_broken_ones():
    good = {"grade": "good", "min_score": 50}
    best = {"grade": "best", "min_score": 90.5}
    broken = [None, {"min_score": 1}, {"grade": 1}, {"grade": 1, "min_score": "10"}, {"grade": 1, "min_score": True}]
    assert sort_marks([good, *broken, best]) == [best, good]


def answer(question_id, points, is_correct, time_taken):
    return {
        "question_id": question_id,
        "points": points,
        "earned_points": points if is_correct else 0,
        "is_correct": is_correct,
        "time_taken": time_taken,
    }


def test_stats_follow_the_question_order_and_grade_the_points():
    answers = [answer(1, 0.1, True, 2.5), answer(2, 0.2, True, 1.5), answer(3, 0.7, False, -1)]
    stats = calculate_stats(answers, [3, 1, 2], [{"grade": 7, "min_score": 30}], 1)

    assert [result["question_id"] for result in stats["test_results"]] == [3, 1, 2]
    assert stats["test_results"][1] is not answers[0]
    del stats["test_results"]
    assert stats == {
        "correct_count": 2,
        "total_count": 2,  # The question left unanswered is not counted
        "percentage": 67,
        "mark": 7,
        "earned_points": 0.3,
        "total_points": 1,
        "points_percentage": 30,
        "total_time": 4.0,
    }


def test_answer_parts():
    question = {"options": ["A", "B", "C"]}
    assert answer_parts([2, 0], question) == ["A", "C"]
    assert answer_parts(1, question) == ["B"]
    assert answer_parts(7, question) == ["7"]
    assert answer_parts("text", {"checker": ""}) == ["text"]
