"""Admin API: connect and disconnect the SSH tunnel (webquiz/tunnel.py)."""

import logging
from functools import partial

from aiohttp import web

from ..utils import admin_auth_required

logger = logging.getLogger(__name__)


def register(app: web.Application, server):
    """Add the routes of this module."""
    app.router.add_post("/api/admin/tunnel/connect", partial(connect, server))
    app.router.add_post("/api/admin/tunnel/disconnect", partial(disconnect, server))


@admin_auth_required
async def connect(server, request):
    """Connect SSH tunnel.

    Args:
        request: aiohttp request

    Returns:
        JSON response with success status and URL or error
    """
    if not server.tunnel_manager:
        return web.json_response({"error": server._t("tunnel_not_configured")}, status=400)

    success, result = await server.tunnel_manager.connect()

    if success:
        logger.info(f"Tunnel connected: {result}")
        return web.json_response({"success": True, "url": result})
    else:
        logger.error(f"Tunnel connection failed: {result}")
        return web.json_response({"error": result}, status=500)


@admin_auth_required
async def disconnect(server, request):
    """Disconnect SSH tunnel.

    Args:
        request: aiohttp request

    Returns:
        JSON response with success status
    """
    if not server.tunnel_manager:
        return web.json_response({"error": server._t("tunnel_not_configured")}, status=400)

    await server.tunnel_manager.disconnect()
    logger.info("Tunnel disconnected")
    return web.json_response({"success": True})
