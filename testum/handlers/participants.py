"""API of the quiz page: registration, questions, answers and results.

The rules are in ``server.run`` (testum/session.py); this module reads the requests, builds the responses
and tells the admin pages about every change.
"""

import asyncio
import json
import logging
from datetime import datetime
from functools import partial
from typing import Optional

from aiohttp import web

from ..checker_runner import CheckerTimeout
from ..grading import execute_checker, validate_answer
from ..session import AlreadyAnswered, NotApproved, Participant, QuestionNotFound, SessionError, TimeIsUp

logger = logging.getLogger(__name__)

#: Student API paths that check the quiz version sent by the quiz page
STUDENT_API_PATHS = (
    "/api/register",
    "/api/update-registration",
    "/api/submit-answer",
    "/api/skip-question",
    "/api/question-start",
    "/api/verify-user/",
    "/api/finish-test",
)

#: Status and translation key of the response to an action the test does not allow
SESSION_ERRORS = {
    NotApproved: (403, "server_user_not_approved"),
    QuestionNotFound: (404, "server_question_not_found"),
    AlreadyAnswered: (409, "server_already_answered"),
    TimeIsUp: (409, "time_is_up"),
}


def is_index(value) -> bool:
    """True for an integer (JSON true/false are not integers here, although bool is an int in Python)."""
    return isinstance(value, int) and not isinstance(value, bool)


def register(app: web.Application, server):
    """Add the routes of this module."""
    app.router.add_post("/api/register", partial(register_user, server))
    app.router.add_put("/api/update-registration", partial(update_registration, server))
    app.router.add_post("/api/submit-answer", partial(submit_answer, server))
    app.router.add_post("/api/skip-question", partial(skip_question, server))
    app.router.add_post("/api/question-start", partial(question_start, server))
    app.router.add_get("/api/verify-user/{user_id}", partial(verify_user_id, server))
    app.router.add_post("/api/finish-test", partial(finish_test, server))
    app.router.add_get("/api/quiz-version", partial(get_quiz_version, server))


def stale_quiz_response(server, request):
    """Return a 409 response when a student request comes from a page of another quiz, else None.

    The quiz page sends ``quiz_version`` with every API request. After a quiz switch or a
    restart the page still shows the old questions; answering them would store answers for
    the new quiz's questions, so the request is refused and the page reloads.
    """
    client_version = request.query.get("quiz_version")
    if client_version is None or not request.path.startswith(STUDENT_API_PATHS):
        return None
    if client_version == server.run.version:
        return None
    logger.info(f"Request {request.path} from a page of another quiz version ({client_version}), asking to reload")
    return web.json_response(
        {"error": server.translations["quiz_changed"], "quiz_changed": True, "quiz_version": server.run.version},
        status=409,
    )


def bad_request(server, field: Optional[str] = None) -> web.HTTPBadRequest:
    """400 response (to raise) for a malformed request body of the student API."""
    if field is None:
        error = server.translations["server_invalid_json"]
    else:
        error = server.translations["server_invalid_field"].format(field=field)
    return web.HTTPBadRequest(text=json.dumps({"error": error}), content_type="application/json")


async def read_json_object(server, request) -> dict:
    """Request body as a dictionary; raises 400 for anything else."""
    try:
        data = await request.json()
    except ValueError:  # Not JSON or not UTF-8
        raise bad_request(server)
    if not isinstance(data, dict):
        raise bad_request(server)
    return data


async def read_question_request(server, request) -> dict:
    """Request body with a valid ``user_id`` and ``question_id``; raises 400 otherwise."""
    data = await read_json_object(server, request)
    if not isinstance(data.get("user_id"), str):
        raise bad_request(server, "user_id")
    if not is_index(data.get("question_id")):
        raise bad_request(server, "question_id")
    return data


def user_not_found(server) -> web.Response:
    return web.json_response({"error": server.translations["server_user_not_found"]}, status=404)


async def session_error_response(server, participant: Participant, error: SessionError) -> web.Response:
    """Response to an action the test does not allow."""
    status, key = SESSION_ERRORS[type(error)]
    body = {"error": server.translations[key]}
    if isinstance(error, TimeIsUp):
        body["time_is_up"] = True
        await server.notify_admin_user_updated(participant)  # The test has just been finished
    return web.json_response(body, status=status)


def registration_field_error(server, label: str, value: str) -> Optional[web.Response]:
    """400 response for an empty value or one that is not in the list of the field, else None."""
    if not value:
        key = "server_field_empty"
    elif not server._is_field_option(label, value):
        key = "server_field_not_in_list"
    else:
        return None
    return web.json_response({"error": server.translations[key].format(field=label)}, status=400)


def registration_response(server, participant: Participant) -> dict:
    """Build the register response for a registered user."""
    response_data = {
        "username": participant.username,
        "user_id": participant.user_id,
        "message": "User registered successfully",
        "requires_approval": server._requires_approval(),
        "approved": participant.approved,
        "time_limit": participant.time_limit,
        "allow_skip_questions": participant.allow_skip_questions,
        "quiz_start_time": datetime.now().isoformat(),
    }
    if participant.question_order is not None:
        response_data["question_order"] = participant.question_order
    return response_data


async def check_text_answer(server, user_answer, question):
    """Check a text answer like grading.execute_checker, but run the checker in the checker processes.

    Returns (is_correct, error message or None); raises CheckerTimeout when the checker
    runs too long and another exception when the checker processes could not run it.
    """
    if not isinstance(user_answer, str):
        user_answer = "" if user_answer is None else str(user_answer)
    checker_code = question.get("checker", "")
    if not checker_code:
        return execute_checker(user_answer, question)
    return await server.checker_pool.run(checker_code, user_answer, server.config.language)


async def register_user(server, request):
    """Register a new user.

    Creates user account with unique ID, validates username uniqueness,
    handles approval workflow, and generates random question order if enabled.

    Args:
        request: aiohttp request with username and registration fields

    Returns:
        JSON response with user_id and registration status
    """
    data = await read_json_object(server, request)
    username = data.get("username", "")
    if not isinstance(username, str):
        raise bad_request(server, "username")
    username = username.strip()

    # The quiz page sends a random token with each registration and repeats the request
    # when the connection drops. If the first attempt got through, return that user.
    registration_token = data.get("registration_token")
    if not isinstance(registration_token, str) or not registration_token:
        registration_token = None
    existing_user = server.run.find_by_token(registration_token)
    if existing_user:
        logger.info(f"Repeated registration for user {existing_user.user_id}, returning the existing user")
        return web.json_response(registration_response(server, existing_user))

    if not username:
        return web.json_response({"error": server.translations["server_username_empty"]}, status=400)
    if server.run.username_taken(username):
        return web.json_response({"error": server.translations["server_username_exists"]}, status=400)

    fields = {}
    for label, name in server._registration_field_names().items():
        value = str(data.get(name) or "").strip()
        error = registration_field_error(server, label, value)
        if error:
            return error
        fields[name] = value

    requires_approval = server._requires_approval()
    participant = server.run.register(username, fields, approved=not requires_approval, token=registration_token)

    if requires_approval:
        # Broadcast to admin WebSocket for approval
        await server.broadcast_to_admin_websockets(
            {
                "type": "new_registration",
                "user_id": participant.user_id,
                "username": participant.username,
                "registration_fields": participant.fields,
            }
        )
    await server.notify_admin_user_updated(participant)

    logger.info(f"Registered user: {username} with ID: {participant.user_id}, requires_approval: {requires_approval}")

    return web.json_response(registration_response(server, participant))


async def update_registration(server, request):
    """Update registration data for a user (only if not approved yet).

    Args:
        request: aiohttp request with user_id and fields to update

    Returns:
        JSON response with success status and updated user data
    """
    data = await read_json_object(server, request)
    user_id = data.get("user_id")

    if not user_id:
        return web.json_response({"error": server._t("user_id_required")}, status=400)
    if not isinstance(user_id, str):
        raise bad_request(server, "user_id")

    participant = server.run.participants.get(user_id)
    if participant is None:
        return web.json_response({"error": server.translations["server_update_not_found"]}, status=404)
    if participant.approved:
        return web.json_response({"error": server.translations["server_update_after_approval"]}, status=400)

    # A missing key keeps the value, an empty one is an error; everything is checked before any change
    username = participant.username
    if "username" in data:
        username = str(data["username"] or "").strip()
        if not username:
            return web.json_response({"error": server.translations["server_username_empty"]}, status=400)
        if server.run.username_taken(username, except_for=participant):
            return web.json_response({"error": server.translations["server_username_exists"]}, status=400)

    fields = {}
    for label, name in server._registration_field_names().items():
        if name not in data:
            continue
        value = str(data[name] or "").strip()
        error = registration_field_error(server, label, value)
        if error:
            return error
        fields[name] = value

    participant.username = username
    participant.fields.update(fields)

    # Broadcast update to admin WebSocket
    await server.broadcast_to_admin_websockets(
        {
            "type": "registration_updated",
            "user_id": user_id,
            "username": participant.username,
            "registration_fields": participant.fields,
        }
    )
    await server.notify_admin_user_updated(participant)

    logger.info(f"Updated registration data for user: {user_id}")
    return web.json_response(
        {
            "success": True,
            "message": "Registration data updated successfully",
            "user_data": participant.public_data(),
        }
    )


async def question_start(server, request):
    """Handle notification that a user started viewing a question.

    Starts timing for the question and updates live stats to "think" state.

    Args:
        request: aiohttp request with user_id and question_id

    Returns:
        JSON response with success status
    """
    data = await read_question_request(server, request)
    participant = server.run.participants.get(data["user_id"])
    if participant is None:
        return user_not_found(server)

    server.run.start_question(participant, data["question_id"])
    await server.notify_admin_user_updated(participant)

    return web.json_response({"status": "success"})


async def submit_answer(server, request):
    """Submit test answer.

    Checks the answer, stores it for the CSV and tells the admin pages; the last answer finishes the test.

    Args:
        request: aiohttp request with user_id, question_id, and selected_answer

    Returns:
        JSON response with feedback (conditionally includes correctness)
    """
    data = await read_question_request(server, request)
    question_id = data["question_id"]
    if "selected_answer" not in data:
        raise bad_request(server, "selected_answer")
    selected_answer = data["selected_answer"]

    run = server.run
    participant = run.participants.get(data["user_id"])
    if participant is None:
        return user_not_found(server)

    try:
        run.check_approved(participant)

        # A retry that arrives while the checker of the first attempt still runs waits for it
        in_progress = participant.in_progress.get(question_id)
        if in_progress is not None:
            await asyncio.shield(in_progress)
            if server.run is not run:  # The quiz has switched meanwhile
                return user_not_found(server)

        # The quiz page repeats the request when the connection drops. If the first attempt
        # got through and only the response was lost, return the stored result.
        stored_response = run.stored_response(participant, question_id, selected_answer)
        if stored_response is not None:
            logger.info(
                f"Repeated answer from user {participant.user_id} for question {question_id}, "
                "returning stored result"
            )
            return web.json_response(stored_response)

        question = run.question_to_answer(participant, question_id)
        checker_error = None

        if "checker" in question:
            done = asyncio.get_running_loop().create_future()
            participant.in_progress[question_id] = done
            try:
                is_correct, checker_error = await check_text_answer(server, selected_answer, question)
            except CheckerTimeout:
                is_correct, checker_error = False, server.translations["server_checker_timeout"]
            except Exception as e:
                # The checker processes failed (not the checker itself): the page repeats the request
                logger.exception(f"Could not run the checker of question {question_id}: {e}")
                return web.json_response({"error": server.translations["server_checker_failed"]}, status=503)
            finally:
                participant.in_progress.pop(question_id, None)
                done.set_result(None)

            if server.run is not run:  # The quiz has switched while the checker ran
                return user_not_found(server)
            if not isinstance(selected_answer, str):
                selected_answer = "" if selected_answer is None else str(selected_answer)
        else:
            # A choice question takes an option index or a list of them
            indices = selected_answer if isinstance(selected_answer, list) else [selected_answer]
            if not all(is_index(index) for index in indices):
                raise bad_request(server, "selected_answer")
            is_correct = validate_answer(selected_answer, question)

        record = run.answer(participant, question, selected_answer, is_correct, checker_error)
    except SessionError as e:
        return await session_error_response(server, participant, e)

    # No await since run.answer(), so the quiz cannot switch before the answer is in the queue of the CSV
    server.run_writer.add(
        {
            "user_id": participant.user_id,
            "username": participant.username,
            "question_id": question_id,
            "question": record["question"],
            "selected_answer": record["selected_answer"],
            "correct_answer": record["correct_answer"],
            "is_correct": is_correct,
            "time_taken_seconds": record["time_taken"],
            "timestamp": datetime.now().isoformat(),
        }
    )
    response_data = participant.results[question_id]["response"]

    await server.notify_admin_user_updated(participant)

    logger.info(
        f"Answer submitted by {participant.username} (ID: {participant.user_id}) for question {question_id}: "
        f"{'Correct' if is_correct else 'Incorrect'} (took {record['time_taken']}s)"
    )
    return web.json_response(response_data)


async def skip_question(server, request):
    """Skip a question; the user may still answer it later.

    Args:
        request: aiohttp request with user_id and question_id

    Returns:
        JSON response with the time spent on the question
    """
    if not server.run.quiz.allow_skip_questions:
        return web.json_response({"error": server.translations["server_skip_forbidden"]}, status=403)

    data = await read_question_request(server, request)
    question_id = data["question_id"]
    participant = server.run.participants.get(data["user_id"])
    if participant is None:
        return user_not_found(server)

    try:
        time_taken = server.run.skip(participant, question_id)
    except SessionError as e:
        return await session_error_response(server, participant, e)

    await server.notify_admin_user_updated(participant)
    logger.info(
        f"Question {question_id} skipped by {participant.username} (ID: {participant.user_id}, took {time_taken}s)"
    )
    return web.json_response({"time_taken": time_taken, "message": "Answer skipped successfully"})


async def finish_test(server, request):
    """Finish test attempt.

    Finalizes the test session for a user: unanswered questions get wrong placeholder
    answers, final stats are calculated and the completion is broadcast to live stats.
    A test that is already completed is left unchanged, so a late or repeated request
    does not move the finish time.

    Args:
        request: aiohttp request with user_id and optional finish reason
                 (e.g. "timeout", "manual", "forced")

    Returns:
        JSON response with success status
    """
    data = await read_json_object(server, request)
    user_id = data.get("user_id")
    if not isinstance(user_id, str):
        raise bad_request(server, "user_id")
    reason = data.get("reason", "manual")
    if not isinstance(reason, str):
        raise bad_request(server, "reason")

    logger.info(f"Test is finished for user_id {user_id}, reason: {reason}")

    participant = server.run.participants.get(user_id)
    if participant is None:
        return user_not_found(server)

    if not participant.started_at:
        return web.json_response({"error": server.translations["server_test_not_started"]}, status=400)

    if server.run.finish(participant, reason):
        await server.notify_admin_user_updated(participant)
    return web.json_response({"status": "success"})


async def verify_user_id(server, request):
    """Verify if user_id exists and return user data.

    Returns user approval status, test progress, and final results if completed.

    Args:
        request: aiohttp request with user_id in path

    Returns:
        JSON response with user validation data and test state
    """
    user_id = request.match_info["user_id"]

    run = server.run
    participant = run.participants.get(user_id)
    if participant is None:
        return web.json_response({"valid": False, "message": "User ID not found"})

    if not participant.approved:
        response_data = {
            "valid": True,
            "user_id": user_id,
            "username": participant.username,
            "approved": False,
            "requires_approval": True,
            "user_data": participant.public_data(),
            "message": "User waiting for approval",
        }
        if participant.question_order is not None:
            response_data["question_order"] = participant.question_order
        return web.json_response(response_data)

    # A test whose time ran out while the page was closed is finished now
    if not run.is_completed(participant) and participant.time_is_up:
        run.finish(participant, "timeout")
        await server.notify_admin_user_updated(participant)

    test_completed = run.is_completed(participant)
    response_data = {
        "valid": True,
        "user_id": user_id,
        "username": participant.username,
        "approved": True,
        "next_question_index": run.next_question_index(participant),
        "total_questions": len(run.quiz.questions),
        "last_answered_question_id": participant.last_question_id,
        "test_completed": test_completed,
        "quiz_start_time": participant.started_at.isoformat(),
        # State for restoring the quiz page after a reload
        "time_limit": participant.time_limit,
        "remaining_seconds": participant.remaining_seconds,
        "allow_skip_questions": participant.allow_skip_questions,
        "answered_questions": {
            str(question_id): result["selected_answer"] for question_id, result in participant.results.items()
        },
        "skipped_questions": participant.skipped_questions,
    }
    if participant.question_order is not None:
        response_data["question_order"] = participant.question_order
    if test_completed:
        response_data["final_results"] = run.final_results(participant)

    logger.info(
        f"User {user_id} verification: test_completed={test_completed}, "
        f"last_answered={participant.last_question_id}"
    )
    return web.json_response(response_data)


async def get_quiz_version(server, request):
    """Return the current quiz version; open quiz pages poll it to reload after a quiz switch."""
    return web.json_response({"quiz_version": server.run.version}, headers={"Cache-Control": "no-store"})
