"""Admin API: login with the master key, the session check and the version check."""

import json
import logging
import math
import secrets
import time
from datetime import datetime
from functools import partial

from aiohttp import web

from ..utils import get_client_ip, get_file_version, get_package_version, local_network_only

logger = logging.getLogger(__name__)

#: Wrong master keys accepted from one IP address within LOGIN_WINDOW_SECONDS before it has to wait
LOGIN_MAX_FAILURES = 10
LOGIN_WINDOW_SECONDS = 60


def register(app: web.Application, server):
    """Add the routes of this module."""
    app.router.add_post("/api/admin/auth", partial(login, server))
    app.router.add_get("/api/admin/check-session", partial(check_session, server))
    app.router.add_get("/api/admin/version-check", partial(version_check, server))


def is_master_key(server, provided_key) -> bool:
    """Compare with the master key in constant time (str() because YAML may hold a number)."""
    if not isinstance(provided_key, str):
        return False
    # surrogatepass: JSON may carry lone surrogates, which plain UTF-8 refuses to encode
    return secrets.compare_digest(
        provided_key.encode("utf-8", "surrogatepass"), str(server.master_key).encode("utf-8", "surrogatepass")
    )


def login_wait_seconds(server, client_ip: str) -> int:
    """Seconds this address has to wait before the next login attempt, 0 when it may try now."""
    now = time.monotonic()
    # Forget old failures of every address, so the dictionary does not grow
    server.login_failures = {
        ip: recent
        for ip, failures in server.login_failures.items()
        if (recent := [moment for moment in failures if now - moment < LOGIN_WINDOW_SECONDS])
    }
    failures = server.login_failures.get(client_ip, [])
    if len(failures) < LOGIN_MAX_FAILURES:
        return 0
    return max(1, math.ceil(failures[-LOGIN_MAX_FAILURES] + LOGIN_WINDOW_SECONDS - now))


@local_network_only
async def login(server, request):
    """Authenticate admin with master key and create session.

    Validates master key from request body,
    creates a new session token, and sets it as a cookie.
    Trusted IPs bypass master key validation. After LOGIN_MAX_FAILURES wrong keys
    an address gets 429 (even with the right key) until LOGIN_WINDOW_SECONDS pass.

    Returns:
        JSON response confirming authentication succeeded with session cookie
    """
    # Check if it's in trusted list (bypass master key validation)
    client_ip = get_client_ip(request)
    is_trusted = hasattr(server, "admin_config") and client_ip in server.admin_config.trusted_ips

    if not is_trusted:
        # Check if master key is configured
        if not server.master_key:
            return web.json_response({"error": server._t("admin_disabled")}, status=403)

        # Get master key from request body only (read before the limit check, so that
        # parallel requests cannot all pass the check while their bodies arrive)
        provided_key = None
        try:
            data = await request.json()
            provided_key = data.get("master_key")
        except (json.JSONDecodeError, UnicodeDecodeError):
            pass
        except Exception as e:
            logger.exception(f"Unexpected error reading admin auth request body: {e}")

        wait_seconds = login_wait_seconds(server, client_ip)
        if wait_seconds:
            logger.warning(f"Too many wrong master keys from {client_ip}, login refused for {wait_seconds} s")
            return web.json_response(
                {"error": server._t("login_too_many_attempts", seconds=wait_seconds)},
                status=429,
                headers={"Retry-After": str(wait_seconds)},
            )

        if not is_master_key(server, provided_key):
            server.login_failures.setdefault(client_ip, []).append(time.monotonic())
            return web.json_response({"error": server.translations["server_invalid_master_key"]}, status=401)

        server.login_failures.pop(client_ip, None)

    # Generate a new session token
    session_token = secrets.token_urlsafe(32)
    server.admin_sessions[session_token] = datetime.now()

    # Create response with session cookie
    response = web.json_response({"authenticated": True, "message": server._t("auth_success")})
    response.set_cookie(
        "admin_session",
        session_token,
        httponly=True,
        samesite="Strict",
        path="/",
    )
    return response


@local_network_only
async def check_session(server, request):
    """Check if admin session cookie is valid.

    Used for auto-authentication on page load without requiring master key.

    Returns:
        JSON response with session validity status
    """
    session_token = request.cookies.get("admin_session")

    if not session_token:
        return web.json_response({"valid": False, "reason": "No session cookie"}, status=401)

    if session_token not in server.admin_sessions:
        return web.json_response({"valid": False, "reason": "Invalid session"}, status=401)

    return web.json_response({"valid": True, "message": server._t("session_valid")})


@local_network_only
async def version_check(server, request):
    """Check if a newer package version is available on disk.

    Compares the in-memory package version with the version from the
    __init__.py file to detect if the package was updated while running.

    Returns:
        JSON response with version info and restart_required flag
    """
    running_version = get_package_version()
    file_version = get_file_version()

    restart_required = (
        running_version != "unknown" and file_version != "unknown" and running_version != file_version
    )

    return web.json_response(
        {"running_version": running_version, "file_version": file_version, "restart_required": restart_required}
    )
