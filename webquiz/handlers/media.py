"""What questions refer to: images, attachments and checker templates for the quiz editor, /attach/ for the users."""

import os
from functools import partial

from aiohttp import web

from ..quiz_library import is_safe_filename
from ..utils import admin_auth_required


def register(app: web.Application, server):
    """Add the routes of this module."""
    app.router.add_get("/api/admin/list-images", partial(list_images, server))
    app.router.add_get("/api/admin/list-files", partial(list_files, server))
    app.router.add_get("/api/admin/list-checker-templates", partial(list_checker_templates, server))
    app.router.add_get("/attach/{filename}", partial(download_attachment, server))


@admin_auth_required
async def list_images(server, request):
    """List all images in quizzes/imgs directory.

    Returns:
        JSON response with list of image files and their paths
    """
    # The real folder, shown when there are no images so the admin knows where to put them
    directory = os.path.abspath(os.path.join(server.quizzes_dir, "imgs"))
    return web.json_response({"images": server.library.list_images(), "directory": directory})


@admin_auth_required
async def list_files(server, request):
    """List all files in quizzes/attach directory.

    Returns:
        JSON response with list of files (filename, path, size)
    """
    directory = os.path.abspath(os.path.join(server.quizzes_dir, "attach"))
    return web.json_response({"files": server.library.list_attachments(), "directory": directory})


@admin_auth_required
async def list_checker_templates(server, request):
    """List all checker templates from configuration.

    Returns:
        JSON response with list of templates (name, code)
    """
    templates = []
    if hasattr(server.config, "checker_templates") and server.config.checker_templates.templates:
        for template in server.config.checker_templates.templates:
            templates.append({"name": template.name, "code": template.code})

    return web.json_response({"templates": templates})


async def download_attachment(server, request):
    """Serve quiz file for download.

    Serves files from quizzes/attach directory with Content-Disposition: attachment
    to force browser download.

    Args:
        request: aiohttp request with filename in path

    Returns:
        File response with attachment disposition header
    """
    filename = request.match_info["filename"]

    # Validate filename (prevent path traversal)
    if not is_safe_filename(filename):
        return web.json_response({"error": server._t("invalid_filename")}, status=400)

    files_dir = os.path.join(server.quizzes_dir, "attach")
    file_path = os.path.join(files_dir, filename)

    # Check if file exists
    if not os.path.exists(file_path):
        return web.json_response({"error": server._t("file_not_found")}, status=404)

    # Check if it's actually a file (not directory)
    if not os.path.isfile(file_path):
        return web.json_response({"error": server._t("not_a_file")}, status=400)

    # Return file response with attachment disposition to force download
    return web.FileResponse(
        file_path,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
