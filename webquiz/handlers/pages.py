"""The HTML pages: the quiz page and the admin app."""

import logging
import os
from functools import partial

from aiohttp import web

from ..config_service import config_page_data
from ..utils import (
    get_client_ip,
    get_network_interfaces,
    get_route_ip,
    local_network_only,
    normalize_url,
    pick_projector_ip,
    render_ui_page,
)
from .archive import left_aligned_headers

logger = logging.getLogger(__name__)


def register(app: web.Application, server):
    """Add the routes of this module."""
    app.router.add_get("/admin/", partial(serve_admin_page, server))
    app.router.add_get("/admin/{section:.+}", partial(serve_admin_page, server))
    app.router.add_get("/files/", partial(serve_admin_page, server))
    app.router.add_get("/", partial(serve_quiz_page, server))


async def serve_quiz_page(server, request):
    """Serve the index.html page from static directory.

    Returns:
        HTML file response
    """
    index_path = f"{server.static_dir}/index.html"
    # The page embeds the quiz, so the browser must check for a newer one instead of using its cache
    return web.FileResponse(
        index_path, headers={"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache"}
    )


def projector_url(server, interfaces):
    """The URL of the address picked for the projector page, or None without network interfaces."""
    ip = pick_projector_ip(interfaces, get_route_ip())
    if ip is None:
        return None
    port = str(server.config.server.port)
    return normalize_url(server.config.server.url_format.replace("{IP}", ip).replace("{PORT}", port))


@local_network_only
async def serve_admin_page(server, request):
    """Serve the admin app (one page for /admin/, its sections /admin/{section} and /files/).

    Injects trusted IP status, network info, downloadable quizzes, config content and version.

    Returns:
        HTML response with admin interface
    """
    # Check if client IP is trusted (its requests pass without a session)
    client_ip = get_client_ip(request)
    is_trusted_ip = client_ip in server.admin_config.trusted_ips if hasattr(server, "admin_config") else False

    # Get network information (external interfaces only)
    interfaces = get_network_interfaces(include_ipv6=server.config.server.include_ipv6)
    port = server.config.server.port
    url_format = server.config.server.url_format

    # URLs for external network interfaces only
    urls = [normalize_url(url_format.replace("{IP}", ip).replace("{PORT}", str(port))) for ip in interfaces]

    # Get downloadable quizzes configuration
    downloadable_quizzes = []
    if hasattr(server.config, "quizzes") and server.config.quizzes and server.config.quizzes.quizzes:
        for quiz in server.config.quizzes.quizzes:
            downloadable_quizzes.append(
                {"name": quiz.name, "download_path": quiz.download_path, "folder": quiz.folder}
            )

    # Read SSH public key if tunnel is configured
    tunnel_public_key = ""
    if server.tunnel_manager and server.tunnel_manager.config and server.tunnel_manager.config.public_key:
        try:
            public_key_path = server.tunnel_manager.config.public_key

            # Resolve path relative to binary directory if needed
            if not os.path.isabs(public_key_path):
                binary_dir = os.environ.get("WEBQUIZ_BINARY_DIR")
                if binary_dir:
                    public_key_path = os.path.join(binary_dir, public_key_path)

            if os.path.exists(public_key_path):
                with open(public_key_path, "r") as f:
                    tunnel_public_key = f.read().strip()
        except Exception as e:
            logger.error(f"Error reading tunnel public key: {e}")

    page = {
        "isTrustedIp": is_trusted_ip,
        "networkUrls": urls,
        "downloadableQuizzes": downloadable_quizzes,
        "tunnelPublicKey": tunnel_public_key,
        # For the projector page (a static page: it shows what was true when it was opened):
        # one local address, the current quiz title
        "projectorUrl": projector_url(server, interfaces),
        "currentQuizTitle": server.run.quiz.title if server.current_quiz_file else None,
        # For the page of one archive CSV (/admin/csv/{run}/{file})
        "csvLeftColumns": sorted(left_aligned_headers(server)),
        **config_page_data(server.config.config_path),  # Config file for the settings form
    }
    return render_ui_page(server.templates.get("ui/admin.html"), server._ui_page_data(page))
