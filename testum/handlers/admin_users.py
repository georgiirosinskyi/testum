"""Admin API: approve a waiting user, open the answers for everybody."""

import logging
from functools import partial

from aiohttp import web

from ..utils import admin_auth_required

logger = logging.getLogger(__name__)


def register(app: web.Application, server):
    """Add the routes of this module."""
    app.router.add_put("/api/admin/approve-user", partial(approve_user, server))
    app.router.add_post("/api/admin/force-show-answers", partial(force_show_answers, server))


@admin_auth_required
async def approve_user(server, request):
    """Approve a user for testing.

    Marks user as approved and starts the test with its timing.

    Args:
        request: aiohttp request with user_id

    Returns:
        JSON response with approval confirmation
    """
    data = await request.json()
    user_id = data.get("user_id")

    if not user_id:
        return web.json_response({"error": server._t("user_id_required")}, status=400)

    participant = server.run.participants.get(user_id)
    if participant is None:
        return web.json_response({"error": server._t("user_not_found")}, status=404)
    if participant.approved:
        return web.json_response({"success": True, "message": server._t("user_already_approved")})

    server.run.approve(participant)

    # Broadcast approval to admin WebSocket
    await server.broadcast_to_admin_websockets({"type": "user_approved", "user_id": user_id})
    await server.notify_admin_user_updated(participant)

    logger.info(f"Approved user: {user_id}")
    return web.json_response({"success": True, "message": server._t("user_approved"), "user_id": user_id})


@admin_auth_required
async def force_show_answers(server, request):
    """Force showing answers to all students by marking quiz as completed.

    Sets the force_all_completed flag of the run, which makes QuizRun.all_completed()
    return True, triggering the existing answer visibility logic.

    This is a one-way toggle - once set, answers remain visible until
    quiz is switched or server is restarted.

    Args:
        request: aiohttp request

    Returns:
        JSON response with success status
    """
    # Set the flag
    server.run.force_all_completed = True

    logger.info(
        f"Admin force-enabled answer visibility. "
        f"Completed students: {server.run.completed_count}, "
        f"Total students: {len(server.run.participants)}"
    )

    # Broadcast to admin WebSocket clients
    await server.broadcast_to_admin_websockets(
        {"type": "answers_forced", "forced": True, "message": server._t("answers_opened")}
    )

    return web.json_response(
        {
            "success": True,
            "forced": True,
            "message": server._t("answers_opened"),
            "completed_count": server.run.completed_count,
            "total_count": len(server.run.participants),
        }
    )
