"""Files of the current quiz run: answers.csv, users.csv, answers_with_users.csv and summary.json.

``RunWriter`` owns the answers that are not written yet and the lock of the files. An answer leaves
memory only after its write succeeded, and writes never overlap, so answers are neither lost nor repeated.
"""

import asyncio
import csv
import logging
import os
from dataclasses import dataclass
from datetime import datetime
from io import StringIO
from typing import Any, Callable, Dict, List, Optional

import aiofiles

from . import archive
from .grading import get_mark
from .session import QuizRun
from .translations import get_csv_texts
from .utils import sum_points

logger = logging.getLogger(__name__)


@dataclass
class RunData:
    """What the files are made of: the quiz with its users."""

    quiz: Optional[str]  # File name
    run: QuizRun
    registration_fields: List[str]


def format_seconds_to_hms(seconds):
    """Seconds as HH:MM:SS."""
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    seconds = seconds % 60
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


class RunWriter:
    """Writes the files of the current run in its archive folder.

    Args:
        archive_dir: Folder of all runs
        get_data: Returns the current RunData; called for every write
    """

    def __init__(self, archive_dir: str, get_data: Callable[[], RunData]):
        self.archive_dir = archive_dir
        self._get_data = get_data
        self.run_dir: Optional[str] = None  # Folder of the current run (see start)
        self.started_at: Optional[datetime] = None
        self.csv_file: Optional[str] = None
        self.user_csv_file: Optional[str] = None
        # Per-answer rows with user_id, username and registration fields prepended (optional)
        self.answers_with_users_csv_file: Optional[str] = None
        # Answers not written yet
        self.pending: List[Dict[str, Any]] = []
        # Rows already in answers.csv that still wait for the answers_with_users CSV
        self.answers_with_users_pending: List[Dict[str, Any]] = []
        self.csv_texts = get_csv_texts("uk")  # Headers of the current run (see start)
        self._written_summary: Optional[dict] = None
        self._lock: Optional[asyncio.Lock] = None

    @property
    def run_name(self) -> Optional[str]:
        """Name of the current run's folder, None before the first run."""
        return os.path.basename(self.run_dir) if self.run_dir else None

    @property
    def lock(self) -> asyncio.Lock:
        """Writes and the quiz switch take turns (created on first use, inside the event loop)."""
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    def start(self, quiz_filename: str, with_users_csv: bool, language: str = "uk"):
        """Create the archive folder of a new run and point the CSV files and the log to it.

        Args:
            quiz_filename: Quiz of the run (gives the folder its name)
            with_users_csv: Also write answers_with_users.csv
            language: Language of the CSV headers; a run keeps it to its end, so a file never mixes two
        """
        self.run_dir = archive.create_run_dir(self.archive_dir, quiz_filename)
        self.started_at = datetime.now()
        self.csv_texts = get_csv_texts(language)
        self._written_summary = None
        self.csv_file = os.path.join(self.run_dir, archive.ANSWERS_CSV)
        self.user_csv_file = os.path.join(self.run_dir, archive.USERS_CSV)
        if with_users_csv:
            self.answers_with_users_csv_file = os.path.join(self.run_dir, archive.ANSWERS_WITH_USERS_CSV)
        else:
            self.answers_with_users_csv_file = None
        archive.run_log_handler.set_file(os.path.join(self.run_dir, archive.LOG_FILE))

    def add(self, response: Dict[str, Any]):
        """Queue an answer for the next flush."""
        self.pending.append(response)

    def clear(self):
        """Forget the answers in memory (a quiz switch, after finish_locked)."""
        self.pending.clear()
        self.answers_with_users_pending.clear()

    async def finish_locked(self):
        """Write what is still in memory to the current run's files (the caller holds the lock).

        Answers keep arriving while the files are written, so it repeats until nothing is left:
        the caller then resets the state without another await in between.
        """
        if not self.run_dir:
            return
        try:
            for _ in range(10):
                await self._flush_answers()
                await self._flush_users()
                if not self.pending:
                    break
            self.write_summary()
        except Exception as e:
            logger.exception(f"Could not save the run {self.run_dir}: {e}")

    async def periodic_flush(self):
        """Periodically flush responses and users to CSV every 5 seconds."""
        while True:
            await asyncio.sleep(5)
            try:
                await self.flush_answers()
            except Exception as e:
                logger.exception(f"Error during flush_answers: {e}")

            try:
                await self.flush_users()
            except Exception as e:
                logger.exception(f"Error during flush_users: {e}")

            try:
                self.write_summary()
            except Exception as e:
                logger.exception(f"Error writing the run summary: {e}")

    async def flush_answers(self):
        """Write the answers waiting in memory to the answers CSV (see _flush_answers)."""
        async with self.lock:
            await self._flush_answers()

    async def flush_users(self):
        """Rewrite the users CSV (see _flush_users)."""
        async with self.lock:
            await self._flush_users()

    async def _flush_answers(self):
        """Flush in-memory responses to CSV file (the caller holds the lock).

        Writes accumulated responses to CSV, creating file with headers if needed.
        The written responses leave memory only after the write succeeded: when it fails
        (disk full, the file locked by Excel), the next flush tries them again.

        When the run has the answers_with_users CSV, the same rows are also
        appended to a third CSV that prepends user info (user_id, username,
        registration fields) to each per-answer row.
        """
        if not self.pending or not self.csv_file:
            return

        # Answers that arrive while the file is written stay for the next flush
        pending = list(self.pending)
        participants = self._get_data().run.participants

        # Check if CSV file exists, if not create it with headers
        file_exists = os.path.exists(self.csv_file)

        # Use StringIO buffer to write CSV data
        csv_buffer = StringIO()
        csv_writer = csv.writer(csv_buffer, lineterminator="\n")

        # Write headers if file doesn't exist
        if not file_exists:
            columns = ("answered_at", "name", "question", "answer", "correct_answer", "result", "time_taken")
            csv_writer.writerow([self.csv_texts[column] for column in columns])

        # Write all responses to buffer
        for response in pending:
            participant = participants.get(response["user_id"])
            username = participant.username if participant else response.get("username", "")
            result = self.csv_texts["correct" if response["is_correct"] == True else "incorrect"]
            total_time_formatted = format_seconds_to_hms(int(response["time_taken_seconds"]))
            answered_at = datetime.fromisoformat(response["timestamp"]).strftime("%d.%m.%Y %H:%M:%S")
            csv_writer.writerow(
                [
                    answered_at,
                    username,
                    response["question"],
                    response["selected_answer"],
                    response["correct_answer"],
                    result,
                    total_time_formatted,
                ]
            )

        # Write buffer content to file
        csv_content = csv_buffer.getvalue()
        csv_buffer.close()

        mode = "w" if not file_exists else "a"
        # newline="" keeps the csv writer's line endings (no \r\n translation on Windows)
        async with aiofiles.open(self.csv_file, mode, encoding="utf-8", newline="") as f:
            await f.write(csv_content)
            await f.flush()
            os.fsync(f.fileno())

        # Written: only now these answers leave memory (new ones were appended after them)
        del self.pending[: len(pending)]

        action = "Created" if not file_exists else "Updated"
        logger.info(f"{action} CSV file with {len(pending)} responses: {self.csv_file}")

        # Also write the answers_with_users CSV (per-answer rows enriched with user info).
        # Its rows wait separately, so a failure there neither loses them nor repeats answers.csv rows.
        if self.answers_with_users_csv_file:
            self.answers_with_users_pending.extend(pending)
            rows = list(self.answers_with_users_pending)
            await self._append_answers_with_users_csv(rows)
            del self.answers_with_users_pending[: len(rows)]

    async def _append_answers_with_users_csv(self, responses):
        """Append per-answer rows enriched with user info to the answers_with_users CSV.

        Headers (written once when the file is first created):
            user_id, username, [registration_fields...], question,
            selected_answer, correct_answer, is_correct, time_taken_seconds

        Args:
            responses: List of response dicts (see add)
        """
        if not responses:
            return

        data = self._get_data()
        registration_fields = data.registration_fields

        file_exists = os.path.exists(self.answers_with_users_csv_file)

        csv_buffer = StringIO()
        csv_writer = csv.writer(csv_buffer)

        if not file_exists:
            headers = ["user_id", "username"]
            for field_label in registration_fields:
                headers.append(field_label.lower().replace(" ", "_"))
            headers.extend(["question", "selected_answer", "correct_answer", "is_correct", "time_taken_seconds"])
            csv_writer.writerow(headers)

        for response in responses:
            user_id = response["user_id"]
            participant = data.run.participants.get(user_id)
            row = [user_id, participant.username if participant else response.get("username", "")]
            for field_label in registration_fields:
                field_name = field_label.lower().replace(" ", "_")
                row.append(participant.fields.get(field_name, "") if participant else "")
            row.extend(
                [
                    response["question"],
                    response["selected_answer"],
                    response["correct_answer"],
                    response["is_correct"],
                    response["time_taken_seconds"],
                ]
            )
            csv_writer.writerow(row)

        csv_content = csv_buffer.getvalue()
        csv_buffer.close()

        mode = "w" if not file_exists else "a"
        async with aiofiles.open(self.answers_with_users_csv_file, mode, encoding="utf-8", newline="") as f:
            await f.write(csv_content)
            await f.flush()
            os.fsync(f.fileno())

        action = "Created" if not file_exists else "Updated"
        logger.info(
            f"{action} answers_with_users CSV file with {len(responses)} rows: " f"{self.answers_with_users_csv_file}"
        )

    async def _flush_users(self):
        """Flush user registration data to separate CSV file (the caller holds the lock).

        Writes all user data including statistics to CSV, always overwriting
        the file with current data.
        """
        data = self._get_data()
        quiz = data.run.quiz
        if not data.run.participants or not self.user_csv_file:
            return

        # Use StringIO buffer to write CSV data
        csv_buffer = StringIO()
        csv_writer = csv.writer(csv_buffer, lineterminator="\n")

        # Determine headers based on registration fields
        headers = [self.csv_texts["number"], self.csv_texts["name"]]
        for field_label in data.registration_fields:
            field_name = field_label.replace(" ", "_")
            headers.append(field_name)

        columns = (
            "grade",
            "time_taken",
            "answers_given",
            "correct_answers",
            "total_questions",
            "started_at",
            "finished_at",
        )
        headers.extend(self.csv_texts[column] for column in columns)

        # Always write headers (we always overwrite the file)
        csv_writer.writerow(headers)

        # Write all user data to buffer
        for i, participant in enumerate(data.run.participants.values(), start=1):
            row = [i, participant.username]

            # Add additional registration fields in order
            for field_label in data.registration_fields:
                field_name = field_label.lower().replace(" ", "_")
                row.append(participant.fields.get(field_name, ""))

            # Calculate and add user statistics
            user_answer_list = participant.answers
            # time_taken == -1 indicates a placeholder answer generated after the quiz timeout
            answers_given = len([a for a in user_answer_list if a["time_taken"] != -1])
            correct_answers = sum(answer["is_correct"] for answer in user_answer_list)
            total_points = sum_points(q.get("points", 1) for q in quiz.questions)
            earned_points = sum_points(
                answer.get("earned_points", 1 if answer["is_correct"] else 0) for answer in user_answer_list
            )
            percentage = round((earned_points / total_points) * 100) if total_points > 0 else 0
            mark = get_mark(percentage, quiz.marks, quiz.default_mark)
            start_dt = participant.started_at
            end_dt = participant.finished_at

            if start_dt and end_dt:
                total_time_seconds = int((end_dt - start_dt).total_seconds())
            else:
                total_time_seconds = 0
            time_start = start_dt.strftime("%d.%m.%Y %H:%M:%S") if start_dt else ""
            time_end = end_dt.strftime("%d.%m.%Y %H:%M:%S") if end_dt else ""
            # Format total_time as HH:MM:SS
            total_time_formatted = format_seconds_to_hms(total_time_seconds)
            row.extend(
                [mark, total_time_formatted, answers_given, correct_answers, len(quiz.questions), time_start, time_end]
            )

            csv_writer.writerow(row)

        # Write buffer content to file
        csv_content = csv_buffer.getvalue()
        csv_buffer.close()

        # Always overwrite the file (users don't accumulate like responses do)
        async with aiofiles.open(self.user_csv_file, "w", encoding="utf-8", newline="") as f:
            await f.write(csv_content)
            await f.flush()
            os.fsync(f.fileno())

    def summary(self) -> dict:
        """Numbers of the current run for the Archive section (written to summary.json)."""
        data = self._get_data()
        answers = [a for p in data.run.participants.values() for a in p.answers]
        # time_taken == -1 marks a placeholder for a question left unanswered when the test was finished
        given = [a for a in answers if a.get("time_taken") != -1]
        return {
            "quiz": data.quiz,
            "title": data.run.quiz.title,
            "started_at": self.started_at.isoformat(timespec="seconds") if self.started_at else None,
            "total_questions": len(data.run.quiz.questions),
            "users": len(data.run.participants),
            "answers": len(given),
            "correct_percent": (
                round(sum(1 for a in given if a.get("is_correct")) * 100 / len(given)) if given else None
            ),
            "avg_time_per_question": (
                round(sum(a.get("time_taken") or 0 for a in given) / len(given), 1) if given else None
            ),
        }

    def write_summary(self):
        """Update summary.json of the current run when its numbers changed."""
        if not self.run_dir:
            return
        summary = self.summary()
        if summary != self._written_summary:
            archive.write_summary(self.run_dir, summary)
            self._written_summary = summary
