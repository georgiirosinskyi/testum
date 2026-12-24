"""Admin API of the file transfer between servers, and the routes that other servers call.

The work itself is in ``server.transfer`` (webquiz/transfer.py).
"""

from functools import partial

from aiohttp import web

from ..transfer import TransferError
from ..utils import admin_auth_required


def register(app: web.Application, server):
    """Add the routes of this module."""
    app.router.add_get("/api/admin/transfer", partial(get_state, server))
    app.router.add_post("/api/admin/transfer/send", partial(send_offer, server))
    app.router.add_post("/api/admin/transfer/{request_id}/accept", partial(accept_request, server))
    app.router.add_post("/api/admin/transfer/{request_id}/reject", partial(reject_request, server))
    # Called by other servers through the tunnel (protected by the offer token, not by IP)
    app.router.add_post("/api/transfer/offer", server.transfer.handle_offer)
    app.router.add_get("/api/transfer/download/{token}/{type}/{filename}", server.transfer.handle_download)
    app.router.add_post("/api/transfer/result", server.transfer.handle_result)


@admin_auth_required
async def get_state(server, request):
    """Get file transfer state: own server name, sent offers, incoming requests."""
    return web.json_response(server.transfer.get_state())


@admin_auth_required
async def send_offer(server, request):
    """Offer files to another server on the same tunnel server.

    Body: {"to": "socket-name", "files": [{"type": "quizzes|archive", "name": "..."}]}
    """
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": server._t("invalid_json")}, status=400)
    if not isinstance(data, dict):
        return web.json_response({"error": server._t("invalid_request")}, status=400)
    try:
        offer = await server.transfer.send_offer(data.get("to"), data.get("files"))
    except TransferError as e:
        return web.json_response({"error": e.message}, status=e.status)
    return web.json_response({"success": True, "offer": offer})


@admin_auth_required
async def accept_request(server, request):
    """Accept an incoming transfer request and download its files.

    Optional body: {"files": [{"type", "name", "action": "save|replace|rename|skip", "new_name"}]}
    Files without a choice get their default action. On invalid choices
    nothing is downloaded and the request stays open (400).
    """
    choices = None
    if request.can_read_body:
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"error": server._t("invalid_json")}, status=400)
        choices = data.get("files") if isinstance(data, dict) else None
    try:
        result = await server.transfer.accept(request.match_info["request_id"], choices)
    except TransferError as e:
        return web.json_response({"error": e.message}, status=e.status)
    return web.json_response({"success": True, **result})


@admin_auth_required
async def reject_request(server, request):
    """Reject an incoming transfer request."""
    try:
        await server.transfer.reject(request.match_info["request_id"])
    except TransferError as e:
        return web.json_response({"error": e.message}, status=e.status)
    return web.json_response({"success": True})
