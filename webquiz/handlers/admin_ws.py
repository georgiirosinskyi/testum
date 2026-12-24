"""WebSocket of the admin pages: the whole state first, then the updates that the server broadcasts."""

import json
import logging
from functools import partial
from typing import List

from aiohttp import WSMsgType, web

from ..utils import local_network_only

logger = logging.getLogger(__name__)


def register(app: web.Application, server):
    """Add the routes of this module."""
    app.router.add_get("/ws/admin", partial(websocket_admin, server))


async def handle_connection(
    server, request, client_list: List[web.WebSocketResponse], initial_state_data: dict, client_type: str
):
    """Generic WebSocket connection handler.

    Manages connection lifecycle: adds to list, sends initial state,
    handles messages, removes on disconnect.

    Args:
        request: aiohttp request object
        client_list: List to manage connected clients
        initial_state_data: Initial data to send on connection
        client_type: Description for logging

    Returns:
        WebSocket response object
    """
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    # Add to connected clients
    client_list.append(ws)
    logger.info(f"New {client_type} client connected. Total clients: {len(client_list)}")

    # Send initial state
    try:
        await ws.send_str(json.dumps(initial_state_data))
    except Exception as e:
        logger.error(f"Error sending initial state to {client_type} client: {e}")

    # Listen for messages (mainly for connection keep-alive)
    async for msg in ws:
        if msg.type == WSMsgType.TEXT:
            try:
                data = json.loads(msg.data)
                if data.get("type") == "ping":
                    await ws.send_str(json.dumps({"type": "pong"}))
            except Exception as e:
                logger.warning(f"Error processing {client_type} message: {e}")
        elif msg.type == WSMsgType.ERROR:
            logger.error(f"{client_type} error: {ws.exception()}")
            break

    # Remove from connected clients when connection closes
    if ws in client_list:
        client_list.remove(ws)
    logger.info(f"{client_type} client disconnected. Total clients: {len(client_list)}")

    return ws


@local_network_only
async def websocket_admin(server, request):
    """WebSocket endpoint for admin real-time notifications.

    Sends notifications for user registrations awaiting approval.

    Returns:
        WebSocket connection with admin notifications
    """
    # Filter users waiting for approval and extract only registration fields
    pending_users = {}
    for participant in server.run.participants.values():
        if not participant.approved:
            pending_users[participant.user_id] = {
                "username": participant.username,
                "registration_fields": participant.fields,
            }

    # Get tunnel status if configured
    tunnel_info = None
    if server.tunnel_manager:
        tunnel_status = server.tunnel_manager.get_status()
        tunnel_info = {
            "configured": True,
            "server": server.config.tunnel.server,
            "socket_name": server.config.tunnel.socket_name,
            **tunnel_status,
        }

    initial_data = {
        "type": "initial_state",
        "pending_users": pending_users,
        "requires_approval": server._requires_approval(),
        "tunnel": tunnel_info,
        "transfer_requests": server.transfer.list_incoming(),
        "quiz": server._admin_quiz_info(),
        "users": [server._admin_user_record(p) for p in server.run.participants.values()],
    }
    return await handle_connection(server, 
        request, server.admin_websocket_clients, initial_data, "admin WebSocket"
    )
