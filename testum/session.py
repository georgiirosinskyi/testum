"""State of a quiz run: the quiz, its participants and the rules of answering.

Everything the server knows about the users of a run lives in one ``QuizRun``, so switching a quiz means
replacing that object. The module knows nothing about HTTP: a refused action raises a ``SessionError`` and the
handlers turn it into a response. The methods never await, so every change of the state is complete before
another request can see it.
"""

import asyncio
import logging
import math
import random
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from .grading import (
    DEFAULT_MARK,
    DEFAULT_MARKS,
    calculate_stats,
    format_answer_text,
    sort_marks,
)
from .utils import normalize_points

logger = logging.getLogger(__name__)

#: Answers arriving this many seconds after the time limit are still accepted (slow or retried requests)
TIME_LIMIT_GRACE_SECONDS = 10

DEFAULT_TITLE = "Система Тестування"


class SessionError(Exception):
    """An action the state of the test does not allow."""


class NotApproved(SessionError):
    """The admin has not approved the user yet, so the test has not started."""


class QuestionNotFound(SessionError):
    """The quiz has no question with this ID."""


class AlreadyAnswered(SessionError):
    """Each question is answered once (a placeholder of a finished test counts as an answer)."""


class TimeIsUp(SessionError):
    """The time limit has passed; the test is finished by now."""


@dataclass
class Quiz:
    """Questions and settings of a quiz file. Question IDs are their positions, starting with 1."""

    questions: List[Dict[str, Any]] = field(default_factory=list)
    title: str = DEFAULT_TITLE
    show_right_answer: bool = True
    randomize_questions: bool = False
    show_answers_on_completion: bool = False
    show_final_list: bool = True
    time_limit: int = 0  # Seconds for the whole test, 0 = no limit
    allow_skip_questions: bool = False
    marks: List[Dict[str, Any]] = field(default_factory=lambda: sort_marks(DEFAULT_MARKS))
    default_mark: Any = DEFAULT_MARK  # Grade when no rule matches (below the lowest min_score)

    @classmethod
    def from_data(cls, data: dict, default_title: str = DEFAULT_TITLE) -> "Quiz":
        """Quiz from the parsed YAML file; adds the IDs to the questions."""
        questions = data["questions"]
        for i, question in enumerate(questions):
            question["id"] = i + 1
        return cls(
            questions=questions,
            title=data.get("title", default_title),
            show_right_answer=data.get("show_right_answer", True),
            randomize_questions=data.get("randomize_questions", False),
            show_answers_on_completion=data.get("show_answers_on_completion", False),
            show_final_list=data.get("show_final_list", True),
            time_limit=data.get("time_limit", 0),
            allow_skip_questions=data.get("allow_skip_questions", False),
            marks=sort_marks(data.get("marks") or DEFAULT_MARKS),
            default_mark=data.get("default_mark", DEFAULT_MARK),
        )

    @property
    def has_checkers(self) -> bool:
        return any(q.get("checker") for q in self.questions)

    def question(self, question_id: int) -> Dict[str, Any]:
        """The question with this ID; raises QuestionNotFound."""
        for question in self.questions:
            if question["id"] == question_id:
                return question
        raise QuestionNotFound(question_id)

    def random_order(self) -> List[int]:
        """Question IDs in a random order.

        A question with ``stick_to_the_previous`` stays right after its predecessor: such groups are
        shuffled as units.
        """
        groups: List[List[int]] = []
        for question in self.questions:
            if question.get("stick_to_the_previous", False) and groups:
                groups[-1].append(question["id"])
            else:
                groups.append([question["id"]])
        random.shuffle(groups)
        return [question_id for group in groups for question_id in group]


@dataclass(eq=False)
class Participant:
    """A registered user and everything they did in the run."""

    user_id: str
    username: str
    fields: Dict[str, str]  # Additional registration fields: name -> value
    approved: bool
    time_limit: int
    allow_skip_questions: bool
    question_order: Optional[List[int]] = None  # Only with randomization
    registered_at: str = field(default_factory=lambda: datetime.now().isoformat())

    # The test: from the registration or the approval to the last answer
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    finish_reason: Optional[str] = None

    # Timing of the question on the screen
    question_started_at: Optional[datetime] = None
    started_question_id: Optional[int] = None

    last_question_id: int = 0  # Last answered or skipped question
    skipped_questions: List[int] = field(default_factory=list)
    # Answers in the order they came, with placeholders (time_taken -1) for questions left unanswered
    answers: List[Dict[str, Any]] = field(default_factory=list)
    # question_id -> {"selected_answer", "response"}: a repeated request gets the stored response
    results: Dict[int, Dict[str, Any]] = field(default_factory=dict)
    # question_id -> future of an answer whose checker is still running
    in_progress: Dict[int, asyncio.Future] = field(default_factory=dict)
    # question_id -> {"state": think/ok/fail/skip, "time_taken"} for the admin overview
    question_states: Dict[int, Dict[str, Any]] = field(default_factory=dict)
    stats: Optional[Dict[str, Any]] = None  # Final results, set when the test is finished

    def public_data(self) -> Dict[str, Any]:
        """Registration data for the user's own page."""
        data = {
            "user_id": self.user_id,
            "username": self.username,
            "registered_at": self.registered_at,
            "approved": self.approved,
            "skipped_questions": self.skipped_questions,
            "time_limit": self.time_limit,
            "allow_skip_questions": self.allow_skip_questions,
            **self.fields,
        }
        if self.question_order is not None:
            data["question_order"] = self.question_order
        return data

    def has_answered(self, question_id: int) -> bool:
        return any(answer["question_id"] == question_id for answer in self.answers)

    def set_question_state(self, question_id: int, state: str, time_taken: Optional[float] = None):
        self.question_states[question_id] = {"state": state, "time_taken": time_taken}

    def start_timing(self, question_id: Optional[int]):
        self.question_started_at = datetime.now()
        self.started_question_id = question_id

    def stop_timing(self):
        self.question_started_at = None
        self.started_question_id = None

    def take_question_time(self, question_id: int) -> float:
        """Seconds spent on the question; stops its timing.

        The start time only counts when it belongs to this question: with navigation the user may have
        moved to another question since.
        """
        start, started_question_id = self.question_started_at, self.started_question_id
        self.stop_timing()
        if start is None or (started_question_id is not None and started_question_id != question_id):
            return 0
        return (datetime.now() - start).total_seconds()

    @property
    def deadline(self) -> Optional[datetime]:
        """The moment the time runs out, None without a time limit or before the start."""
        if not self.time_limit or not self.started_at:
            return None
        return self.started_at + timedelta(seconds=self.time_limit)

    @property
    def remaining_seconds(self) -> Optional[int]:
        """Whole seconds left, None without a time limit."""
        if self.deadline is None:
            return None
        return max(0, math.ceil((self.deadline - datetime.now()).total_seconds()))

    @property
    def time_is_up(self) -> bool:
        """True when the time limit has passed, allowing TIME_LIMIT_GRACE_SECONDS for slow requests."""
        deadline = self.deadline
        return deadline is not None and datetime.now() > deadline + timedelta(seconds=TIME_LIMIT_GRACE_SECONDS)


def correct_answer_text(question: Dict[str, Any]) -> str:
    """The right answer of a question as text for the results and the CSV."""
    if "checker" in question:
        return question.get("correct_value", "")
    return format_answer_text(question["correct_answer"], question.get("options"))


def answer_record(question, selected_text: str, is_correct: bool, time_taken: float) -> Dict[str, Any]:
    """An entry of ``Participant.answers``."""
    file_value = question.get("file")
    if file_value and not file_value.startswith("/attach/"):
        file_value = f"/attach/{file_value}"
    points = normalize_points(question.get("points", 1))
    return {
        "question": question.get("question", ""),  # Empty for image-only questions
        "question_id": question["id"],
        "image": question.get("image"),
        "file": file_value,
        "selected_answer": selected_text,
        "correct_answer": correct_answer_text(question),
        "is_correct": is_correct,
        "time_taken": time_taken,
        "points": points,
        "earned_points": points if is_correct else 0,
        "is_text": "checker" in question,  # The answer was typed: shown as plain text, never as HTML
    }


# Keys of an answer record that tell whether the answer was right
CORRECTNESS_KEYS = {"correct_answer", "is_correct", "earned_points", "checker_error"}


class QuizRun:
    """One run of a quiz with its participants.

    Args:
        quiz: Quiz of the run (an empty one until the admin selects a quiz)
        version: Changes with every run; quiz pages built for another version must reload
    """

    def __init__(self, quiz: Optional[Quiz] = None, version: Optional[str] = None):
        self.quiz = quiz or Quiz()
        self.version = version
        self.participants: Dict[str, Participant] = {}
        self.registration_tokens: Dict[str, str] = {}  # registration_token -> user_id, for retried registrations
        self.force_all_completed = False  # The admin opened the answers before everybody finished

    # Registration

    def find_by_token(self, token: Optional[str]) -> Optional[Participant]:
        """The user registered by an earlier attempt of the same request."""
        return self.participants.get(self.registration_tokens.get(token or "", ""))

    def username_taken(self, username: str, except_for: Optional[Participant] = None) -> bool:
        return any(p.username == username and p is not except_for for p in self.participants.values())

    def register(
        self, username: str, fields: Dict[str, str], approved: bool = True, token: Optional[str] = None
    ) -> Participant:
        """Add a user; the test of an approved one starts at once."""
        participant = Participant(
            # The ID is all a request needs to act as this user, so it must be impossible to guess.
            # Hex, because Excel takes a CSV cell that starts with "-" (token_urlsafe) for a formula.
            user_id=secrets.token_hex(16),
            username=username,
            fields=fields,
            approved=approved,
            time_limit=self.quiz.time_limit,
            allow_skip_questions=self.quiz.allow_skip_questions,
        )
        if self.quiz.randomize_questions:
            participant.question_order = self.quiz.random_order()
            logger.info(f"Random question order for user {participant.user_id}: {participant.question_order}")
        self.participants[participant.user_id] = participant
        if token:
            self.registration_tokens[token] = participant.user_id
        if approved:
            self._start(participant)
        return participant

    def approve(self, participant: Participant):
        """Let a waiting user in: the test and its timing start now."""
        participant.approved = True
        self._start(participant)

    def _start(self, participant: Participant):
        order = self.question_ids(participant)
        first_question_id = order[0] if order else None
        participant.started_at = datetime.now()
        participant.start_timing(first_question_id)
        if first_question_id is not None:
            participant.set_question_state(first_question_id, "think")

    # Questions

    def question_ids(self, participant: Participant) -> List[int]:
        """Question IDs in the order the user sees them."""
        return participant.question_order or [q["id"] for q in self.quiz.questions]

    def next_question_index(self, participant: Participant) -> int:
        """Position after the last answered or skipped question."""
        order = self.question_ids(participant)
        if participant.last_question_id not in order:
            return 0
        return order.index(participant.last_question_id) + 1

    def start_question(self, participant: Participant, question_id: int):
        """The user sees the question: its timing starts."""
        # A repeated notice that arrives after the answer must not start timing again
        if question_id in participant.results:
            return
        # Navigation can move to another question before answering: timing follows the shown question.
        # A repeated notice for the same question keeps the original start time.
        if participant.question_started_at is None or participant.started_question_id != question_id:
            participant.start_timing(question_id)
        participant.set_question_state(question_id, "think")

    def check_approved(self, participant: Participant):
        """The test starts with the admin's approval, not with the first answer; raises NotApproved."""
        if not participant.approved:
            raise NotApproved(participant.user_id)

    def _check_time(self, participant: Participant):
        """Finish the test and raise TimeIsUp when the time limit has passed."""
        if participant.time_is_up:
            self.finish(participant, "timeout")
            raise TimeIsUp(participant.user_id)

    def skip(self, participant: Participant, question_id: int) -> float:
        """Mark the question as skipped and return the seconds spent on it."""
        self.check_approved(participant)
        if question_id in participant.in_progress:
            raise AlreadyAnswered(question_id)
        self.quiz.question(question_id)
        self._check_time(participant)
        if participant.has_answered(question_id):
            raise AlreadyAnswered(question_id)

        time_taken = participant.take_question_time(question_id)
        if question_id not in participant.skipped_questions:
            participant.skipped_questions.append(question_id)
        participant.last_question_id = question_id
        participant.set_question_state(question_id, "skip", time_taken)
        return time_taken

    def stored_response(self, participant: Participant, question_id: int, selected_answer) -> Optional[dict]:
        """The response of an earlier request with the same answer (only its response was lost)."""
        result = participant.results.get(question_id)
        if result is not None and result["selected_answer"] == selected_answer:
            return result["response"]
        return None

    def question_to_answer(self, participant: Participant, question_id: int) -> Dict[str, Any]:
        """The question, if the user may answer it now (in any order, but only once)."""
        if participant.has_answered(question_id):
            raise AlreadyAnswered(question_id)
        self._check_time(participant)
        return self.quiz.question(question_id)

    def answer(
        self,
        participant: Participant,
        question: Dict[str, Any],
        selected_answer,
        is_correct: bool,
        checker_error: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Store a checked answer and return its record; the last one finishes the test.

        The response for the user is in ``participant.results`` right away, so a retry that arrives while
        the handler awaits something else gets it instead of a second answer.
        """
        question_id = question["id"]
        # While the checker ran, the test may have been finished with a placeholder for this question
        if participant.has_answered(question_id):
            raise AlreadyAnswered(question_id)

        time_taken = participant.take_question_time(question_id)
        selected_text = format_answer_text(selected_answer, question.get("options"), "checker" in question)
        record = answer_record(question, selected_text, is_correct, time_taken)
        if checker_error:
            record["checker_error"] = checker_error
        participant.answers.append(record)
        participant.last_question_id = question_id
        participant.set_question_state(question_id, "ok" if is_correct else "fail", time_taken)
        participant.results[question_id] = {
            "selected_answer": selected_answer,
            "response": self._answer_response(question, is_correct, time_taken, checker_error),
        }

        # The number of answers, not the question ID: questions come in any order
        if self.is_completed(participant):
            participant.finished_at = datetime.now()
            self._store_stats(participant)
        return record

    def _answer_response(self, question, is_correct, time_taken, checker_error) -> Dict[str, Any]:
        """Response to an answer; tells whether it is right only with show_right_answer."""
        response = {"time_taken": time_taken, "message": "Answer submitted successfully"}
        if not self.quiz.show_right_answer:
            return response
        response["is_correct"] = is_correct
        if "checker" in question:
            response["is_text_question"] = True
            response["correct_value"] = question.get("correct_value", "")
            if checker_error:
                response["checker_error"] = checker_error
        else:
            response["correct_answer"] = question["correct_answer"]
            response["is_multiple_choice"] = isinstance(question["correct_answer"], list)
        return response

    # Results

    def is_completed(self, participant: Participant) -> bool:
        return len(participant.answers) >= len(self.quiz.questions)

    def finish(self, participant: Participant, reason: str) -> bool:
        """Finish the test: unanswered questions get wrong placeholder answers.

        Returns False and changes nothing when the test is already finished, so a late or repeated
        request does not move the finish time.
        """
        if self.is_completed(participant) and participant.stats is not None:
            logger.info(f"Test of user {participant.user_id} is already completed, finish ({reason}) ignored")
            return False

        now = datetime.now()
        deadline = participant.deadline
        participant.finish_reason = reason
        participant.finished_at = min(now, deadline) if reason == "timeout" and deadline is not None else now

        for question in self.quiz.questions:
            if not participant.has_answered(question["id"]):
                # time_taken == -1 marks a question the user did not answer
                participant.answers.append(answer_record(question, "", False, -1))
                participant.set_question_state(question["id"], "fail", 0)
        participant.stop_timing()
        self._store_stats(participant)
        return True

    def _store_stats(self, participant: Participant):
        if not participant.answers:
            logger.warning(f"No answers found for user {participant.user_id} during stats calculation")
            return
        stats = calculate_stats(
            participant.answers, self.question_ids(participant), self.quiz.marks, self.quiz.default_mark
        )
        participant.stats = stats
        logger.info(
            f"Test completed for user {participant.user_id}: "
            f"{stats['correct_count']}/{len(stats['test_results'])} ({stats['percentage']}%), "
            f"points: {stats['earned_points']}/{stats['total_points']} ({stats['points_percentage']}%)"
        )

    @property
    def completed_count(self) -> int:
        return sum(1 for p in self.participants.values() if p.stats is not None)

    def all_completed(self) -> bool:
        """True when every approved user has finished (and there is one), or the admin opened the answers."""
        if self.force_all_completed:
            return True
        approved_count = sum(1 for p in self.participants.values() if p.approved)
        return approved_count > 0 and self.completed_count >= approved_count

    def final_results(self, participant: Participant) -> Dict[str, Any]:
        """Results for the user's page.

        The right answers are there with ``show_right_answer``, or with ``show_answers_on_completion``
        once all users have finished.
        """
        if participant.stats is None:  # A quiz without questions
            return {
                "test_results": [],
                "correct_count": 0,
                "total_count": 0,
                "percentage": 0,
                "earned_points": 0,
                "total_points": 0,
                "points_percentage": 0,
                "total_time": 0,
                "all_completed": False,
                "show_answers_on_completion": False,
            }

        all_completed = self.all_completed()
        results = {
            **participant.stats,
            "all_completed": all_completed,
            "show_answers_on_completion": self.quiz.show_answers_on_completion,
        }
        if not (self.quiz.show_right_answer or (self.quiz.show_answers_on_completion and all_completed)):
            results["test_results"] = [
                {key: value for key, value in result.items() if key not in CORRECTNESS_KEYS}
                for result in results["test_results"]
            ]
        return results
