"""Admin API: quizzes and folders of quizzes/ (list, switch, view, create, update, delete, unite, download).

A handler takes the server and the request; ``register`` binds them to the routes.
"""

import logging
import os
import shutil
import tempfile
import zipfile
from functools import partial
from pathlib import Path
from urllib.parse import quote

import aiofiles
import httpx
import yaml
from aiohttp import web

from ..quiz_library import unite_quizzes as unite_quiz_data
from ..quiz_library import with_quiz_extension, write_quiz_file
from ..utils import admin_auth_required

logger = logging.getLogger(__name__)


def register(app: web.Application, server):
    """Add the routes of this module."""
    app.router.add_get("/api/admin/list-quizzes", partial(list_quizzes, server))
    app.router.add_post("/api/admin/switch-quiz", partial(switch_quiz, server))
    app.router.add_get("/api/admin/quiz/{filename}", partial(get_quiz, server))
    app.router.add_post("/api/admin/create-quiz", partial(create_quiz, server))
    app.router.add_post("/api/admin/create-folder", partial(create_folder, server))
    app.router.add_post("/api/admin/rename-folder", partial(rename_folder, server))
    app.router.add_post("/api/admin/delete-folder", partial(delete_folder, server))
    app.router.add_put("/api/admin/quiz/{filename}", partial(update_quiz, server))
    app.router.add_delete("/api/admin/quiz/{filename}", partial(delete_quiz, server))
    app.router.add_post("/api/admin/unite-quizzes", partial(unite_quizzes, server))
    app.router.add_post("/api/admin/validate-quiz", partial(validate_quiz, server))
    app.router.add_post("/api/admin/download-quiz", partial(download_quiz, server))
    app.router.add_get("/api/admin/quiz-file/{filename}", partial(download_quiz_file, server))


@admin_auth_required
async def list_quizzes(server, request):
    """List available quiz files.

    Returns:
        JSON response with list of quiz files and current quiz
    """
    quizzes = server.library.list_quizzes()
    return web.json_response(
        {
            "quizzes": quizzes,
            "folders": server.library.list_folders(),
            "current_quiz": server._current_quiz_name(),
            "force_all_completed": server.run.force_all_completed,
            "show_answers_on_completion": server.run.quiz.show_answers_on_completion,
        }
    )


@admin_auth_required
async def switch_quiz(server, request):
    """Switch to a different quiz.

    Args:
        request: aiohttp request with quiz_filename

    Returns:
        JSON response with success status and new quiz info
    """
    data = await request.json()
    quiz_filename = data["quiz_filename"]

    await server.switch_quiz(quiz_filename)

    return web.json_response(
        {
            "success": True,
            "message": server._t("quiz_switched", name=quiz_filename),
            "current_quiz": server._current_quiz_name(),
            "csv_file": os.path.basename(server.run_writer.csv_file),
            "run": server.run_writer.run_name,
        }
    )


@admin_auth_required
async def get_quiz(server, request):
    """Get quiz content for editing.

    Args:
        request: aiohttp request with filename in path

    Returns:
        JSON response with quiz content (raw YAML and parsed)
    """
    filename = request.match_info["filename"]
    quiz_path = server.library.resolve(filename)
    if not quiz_path:
        return web.json_response({"error": server._t("invalid_quiz_filename")}, status=400)

    if not os.path.exists(quiz_path):
        return web.json_response({"error": server._t("quiz_not_found")}, status=404)

    with open(quiz_path, "r", encoding="utf-8") as f:
        quiz_content = f.read()

    # Also return parsed YAML for wizard mode
    try:
        parsed_quiz = yaml.safe_load(quiz_content)
        return web.json_response({"filename": filename, "content": quiz_content, "parsed": parsed_quiz})
    except yaml.YAMLError as e:
        return web.json_response(
            {"filename": filename, "content": quiz_content, "parsed": None, "yaml_error": str(e)}
        )


@admin_auth_required
async def create_folder(server, request):
    """Create a folder (subfolders too) in quizzes/ for new quizzes: {folder: "grade5/algebra"}."""
    data = await request.json()
    resolved = server.library.resolve_folder(data.get("folder"))
    if not resolved:
        return web.json_response({"error": server._t("invalid_folder_name")}, status=400)
    path, folder = resolved
    if os.path.exists(path):
        return web.json_response({"error": server._t("folder_exists", name=folder)}, status=409)
    os.makedirs(path)
    logger.info(f"Created quiz folder: {folder}")
    return web.json_response({"success": True, "folder": folder, "message": server._t("folder_created", name=folder)})


def existing_folder(server, folder):
    """(path, "a/b/") of an existing quiz folder, or a json error response (quizzes/ itself is not allowed)."""
    resolved = server.library.resolve_folder(folder)
    if not resolved:
        return web.json_response({"error": server._t("invalid_folder_name")}, status=400)
    if not os.path.isdir(resolved[0]):
        return web.json_response({"error": server._t("folder_not_found", name=resolved[1])}, status=404)
    # The active quiz would lose its file
    current = server._current_quiz_name()
    if current and current.startswith(resolved[1]):
        return web.json_response({"error": server._t("folder_in_use", name=resolved[1])}, status=409)
    return resolved


@admin_auth_required
async def rename_folder(server, request):
    """Rename a quiz folder in place: {folder: "a/b/", new_name: "c"} -> "a/c/"."""
    data = await request.json()
    existing = existing_folder(server, data.get("folder"))
    if isinstance(existing, web.Response):
        return existing
    path, folder = existing
    new_name = data.get("new_name")
    parent = folder[: folder.rstrip("/").rfind("/") + 1]
    if not isinstance(new_name, str) or not new_name.strip() or "/" in new_name or "\\" in new_name:
        return web.json_response({"error": server._t("invalid_folder_name")}, status=400)
    resolved = server.library.resolve_folder(parent + new_name.strip())
    if not resolved:
        return web.json_response({"error": server._t("invalid_folder_name")}, status=400)
    new_path, new_folder = resolved
    if os.path.exists(new_path):
        return web.json_response({"error": server._t("folder_exists", name=new_folder)}, status=409)
    os.rename(path, new_path)
    logger.info(f"Renamed quiz folder: {folder} -> {new_folder}")
    return web.json_response(
        {"success": True, "folder": new_folder, "message": server._t("folder_renamed", name=folder, new_name=new_folder)}
    )


@admin_auth_required
async def delete_folder(server, request):
    """Delete a quiz folder with everything in it: {folder: "a/b/"}."""
    data = await request.json()
    existing = existing_folder(server, data.get("folder"))
    if isinstance(existing, web.Response):
        return existing
    path, folder = existing
    quizzes = sum(1 for pattern in ("*.yaml", "*.yml") for _ in Path(path).rglob(pattern))
    shutil.rmtree(path)
    logger.info(f"Deleted quiz folder: {folder} ({quizzes} quizzes)")
    return web.json_response(
        {
            "success": True,
            "deleted_quizzes": quizzes,
            "message": server._t("folder_deleted", name=folder, count=quizzes),
        }
    )


@admin_auth_required
async def create_quiz(server, request):
    """Create new quiz from wizard or text input.

    Args:
        request: aiohttp request with filename, mode, and quiz data/content

    Returns:
        JSON response with success status
    """
    data = await request.json()
    filename = data.get("filename", "").strip()
    mode = data.get("mode", "wizard")  # 'wizard' or 'text'

    if not filename:
        return web.json_response({"error": server._t("filename_required")}, status=400)

    filename = with_quiz_extension(filename).replace("\\", "/")
    quiz_path = server.library.resolve(filename)
    if not quiz_path:
        return web.json_response({"error": server._t("invalid_quiz_filename")}, status=400)

    # Check if file already exists
    if os.path.exists(quiz_path):
        return web.json_response({"error": server._t("quiz_exists")}, status=409)

    # Validate and create quiz content
    if mode == "wizard":
        quiz_data = data.get("quiz_data", {})
        if not server._validate_quiz_data(quiz_data):
            return web.json_response({"error": server._t("invalid_quiz_structure")}, status=400)

        quiz_content = yaml.dump(quiz_data, default_flow_style=False, allow_unicode=True)
    else:  # text mode
        quiz_content = data.get("content", "").strip()
        if not quiz_content:
            return web.json_response({"error": server._t("quiz_content_required")}, status=400)

        # Validate YAML
        try:
            parsed = yaml.safe_load(quiz_content)
            if not server._validate_quiz_data(parsed):
                return web.json_response({"error": server._t("invalid_quiz_structure")}, status=400)
        except yaml.YAMLError as e:
            return web.json_response({"error": server._t("invalid_yaml", error=str(e))}, status=400)

    await write_quiz_file(quiz_path, quiz_content)

    logger.info(f"Created new quiz: {filename}")
    return web.json_response(
        {"success": True, "message": server._t("quiz_created", name=filename), "filename": filename}
    )


@admin_auth_required
async def update_quiz(server, request):
    """Update existing quiz.

    Creates backup before updating. Reloads quiz if it's currently active.
    Supports renaming by providing different filename in request body.

    Args:
        request: aiohttp request with filename in path and quiz data

    Returns:
        JSON response with success status and backup filename
    """
    old_filename = request.match_info["filename"]
    data = await request.json()
    mode = data.get("mode", "wizard")

    # Get and validate new filename from request body
    new_filename = data.get("filename", "").strip()
    if not new_filename:
        new_filename = old_filename.replace(".yaml", "").replace(".yml", "")
    if not (new_filename.endswith(".yaml") or new_filename.endswith(".yml")):
        new_filename += ".yaml"

    old_path = server.library.resolve(old_filename)
    new_path = server.library.resolve(new_filename)
    if not old_path or not new_path:
        return web.json_response({"error": server._t("invalid_quiz_filename")}, status=400)

    if not os.path.exists(old_path):
        return web.json_response({"error": server._t("quiz_not_found")}, status=404)

    # Check if filename is being changed
    filename_changed = old_filename != new_filename
    if filename_changed:
        # Prevent renaming of currently active quiz
        if server._is_current_quiz(old_filename):
            return web.json_response(
                {"error": server._t("cannot_rename_active")}, status=409
            )

        # Check for filename conflicts
        if os.path.exists(new_path):
            return web.json_response({"error": server._t("quiz_exists_named", name=new_filename)}, status=409)

    # Use old_path for all operations until rename
    quiz_path = old_path

    # Create backup
    backup_path = quiz_path + ".backup"

    shutil.copy2(quiz_path, backup_path)

    # Prepare new content
    if mode == "wizard":
        quiz_data = data.get("quiz_data", {})
        if not server._validate_quiz_data(quiz_data):
            return web.json_response({"error": server._t("invalid_quiz_structure")}, status=400)

        quiz_content = yaml.dump(quiz_data, default_flow_style=False, allow_unicode=True)
    else:  # text mode
        quiz_content = data.get("content", "").strip()
        if not quiz_content:
            return web.json_response({"error": server._t("quiz_content_required")}, status=400)

        # Validate YAML; the errors are shown in the YAML editor
        try:
            parsed = yaml.safe_load(quiz_content)
            errors = []
            if not server._validate_quiz_data(parsed, errors):
                return web.json_response(
                    {"error": server._t("invalid_quiz_structure"), "errors": errors}, status=400
                )
        except yaml.YAMLError as e:
            return web.json_response({"error": server._t("invalid_yaml", error=str(e))}, status=400)

    await write_quiz_file(quiz_path, quiz_content)

    # Rename file if filename changed (only for inactive quizzes)
    if filename_changed:
        os.makedirs(os.path.dirname(new_path), exist_ok=True)
        os.rename(old_path, new_path)
        logger.info(f"Renamed quiz: {old_filename} -> {new_filename}")

    # Determine final filename for reload check
    final_filename = new_filename if filename_changed else old_filename

    # If this is the current quiz, reload it
    if server._is_current_quiz(final_filename):
        await server.switch_quiz(final_filename)

    logger.info(f"Updated quiz: {final_filename}")
    return web.json_response(
        {
            "success": True,
            "message": server._t("quiz_updated", name=final_filename),
            "backup_created": os.path.basename(backup_path),
            "filename": final_filename,
            "renamed": filename_changed,
        }
    )


@admin_auth_required
async def delete_quiz(server, request):
    """Delete quiz file.

    Creates backup before deletion. Prevents deleting currently active quiz.

    Args:
        request: aiohttp request with filename in path

    Returns:
        JSON response with success status and backup filename
    """
    filename = request.match_info["filename"]
    quiz_path = server.library.resolve(filename)
    if not quiz_path:
        return web.json_response({"error": server._t("invalid_quiz_filename")}, status=400)

    if not os.path.exists(quiz_path):
        return web.json_response({"error": server._t("quiz_not_found")}, status=404)

    # Don't allow deleting the current quiz
    if server._is_current_quiz(filename):
        return web.json_response({"error": server._t("cannot_delete_active")}, status=400)

    # Create backup before deletion
    backup_path = quiz_path + ".deleted_backup"
    shutil.copy2(quiz_path, backup_path)

    # Delete the file
    os.remove(quiz_path)

    logger.info(f"Deleted quiz: {filename} (backup: {backup_path})")
    return web.json_response(
        {
            "success": True,
            "message": server._t("quiz_deleted", name=filename),
            "backup_created": os.path.basename(backup_path),
        }
    )


@admin_auth_required
async def unite_quizzes(server, request):
    """Unite multiple quizzes into a single new quiz file.

    Takes config from first quiz, combines questions from all in order.

    Args:
        request: aiohttp request with:
            - quiz_filenames: List of quiz filenames to unite
            - new_name: Name for the united quiz file

    Returns:
        JSON response with success status, filename, and total question count
    """
    data = await request.json()
    quiz_filenames = data.get("quiz_filenames", [])
    new_name = data.get("new_name", "").strip()

    # Validation
    if not quiz_filenames or len(quiz_filenames) < 2:
        return web.json_response(
            {"error": server._t("unite_two_needed")},
            status=400,
        )

    if not new_name:
        return web.json_response(
            {"error": server._t("unite_name_required")},
            status=400,
        )

    # Add .yaml extension if not present
    new_name = with_quiz_extension(new_name).replace("\\", "/")
    new_quiz_path = server.library.resolve(new_name)
    if not new_quiz_path:
        return web.json_response({"error": server._t("invalid_quiz_filename")}, status=400)

    # Check new filename doesn't exist
    if os.path.exists(new_quiz_path):
        return web.json_response(
            {"error": server._t("unite_exists", name=new_name)},
            status=409,
        )

    # Load and validate all quizzes
    quizzes_data = []
    for filename in quiz_filenames:
        quiz_path = server.library.resolve(filename)
        if not quiz_path or not os.path.exists(quiz_path):
            return web.json_response(
                {"error": server._t("unite_not_found", name=filename)},
                status=404,
            )

        try:
            with open(quiz_path, "r", encoding="utf-8") as f:
                quiz_content = yaml.safe_load(f)
                errors = []
                if not server._validate_quiz_data(quiz_content, errors):
                    return web.json_response(
                        {
                            "error": server._t(
                                "unite_invalid",
                                name=filename,
                                error=errors[0] if errors else server._t("unite_unknown_error"),
                            )
                        },
                        status=400,
                    )
                quizzes_data.append(quiz_content)
        except yaml.YAMLError as e:
            return web.json_response(
                {"error": server._t("unite_read_error", name=filename, error=str(e))},
                status=400,
            )

    united_quiz, duplicate_count = unite_quiz_data(quizzes_data)

    await write_quiz_file(new_quiz_path, yaml.dump(united_quiz, default_flow_style=False, allow_unicode=True))

    logger.info(
        f"United {len(quiz_filenames)} quizzes into '{new_name}': " f"{len(united_quiz['questions'])} questions"
    )

    response_data = {
        "success": True,
        "message": server._t("united"),
        "filename": new_name,
        "total_questions": len(united_quiz["questions"]),
        "source_quizzes": quiz_filenames,
    }

    if duplicate_count > 0:
        response_data["warning"] = server._t("unite_duplicates", count=duplicate_count)

    return web.json_response(response_data)


@admin_auth_required
async def validate_quiz(server, request):
    """Validate quiz YAML structure.

    Args:
        request: aiohttp request with quiz content

    Returns:
        JSON response with validation result and errors if any
    """
    data = await request.json()
    content = data.get("content", "").strip()

    if not content:
        return web.json_response({"valid": False, "errors": ["Content is empty"]})

    try:
        parsed = yaml.safe_load(content)

        # Validate structure
        errors = []
        if not server._validate_quiz_data(parsed, errors):
            return web.json_response({"valid": False, "errors": errors})

        return web.json_response(
            {"valid": True, "parsed": parsed, "question_count": len(parsed.get("questions", []))}
        )
    except yaml.YAMLError as e:
        return web.json_response({"valid": False, "errors": [f"YAML syntax error: {str(e)}"]})


@admin_auth_required
async def download_quiz(server, request):
    """Download and extract quiz from ZIP file.

    Downloads ZIP from HTTPS URL, extracts specified folder to quizzes directory.

    Args:
        request: aiohttp request with name, download_path, and folder

    Returns:
        JSON response with extraction results and updated quiz list
    """
    data = await request.json()
    name = data.get("name")
    download_path = data.get("download_path")
    folder = data.get("folder")

    if not name or not download_path:
        return web.json_response({"error": server._t("download_fields_required")}, status=400)

    # Check for absolute paths (Unix-style or Windows-style). Rooted paths are
    # checked explicitly: on Windows, Python 3.13+ isabs("/etc") is False (no drive)
    if os.path.isabs(folder) or folder.startswith(("/", "\\")) or (len(folder) >= 2 and folder[1] == ":"):
        return web.json_response({"error": server._t("folder_absolute")}, status=400)

    # Check for path traversal attempts before normalization
    if ".." in folder:
        return web.json_response({"error": server._t("folder_parent")}, status=400)

    # Normalize the path to handle different separators
    normalized_folder = os.path.normpath(folder)

    # Double-check after normalization
    if ".." in normalized_folder:
        return web.json_response({"error": server._t("folder_parent")}, status=400)

    # Ensure the normalized path doesn't escape the quizzes directory
    test_path = os.path.normpath(os.path.join(server.quizzes_dir, normalized_folder))
    quizzes_dir_normalized = os.path.normpath(server.quizzes_dir) + os.sep
    test_path_normalized = test_path + os.sep

    if not test_path_normalized.startswith(quizzes_dir_normalized):
        return web.json_response({"error": server._t("folder_traversal")}, status=400)

    folder = normalized_folder

    # Download and extract the ZIP file using temporary directory
    try:
        # Download the ZIP file
        logger.info(f"Downloading quiz from {download_path}")
        async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
            response = await client.get(download_path)
            response.raise_for_status()

            # Use temporary directory for extraction (auto-cleanup)
            with tempfile.TemporaryDirectory() as temp_dir:
                # Save ZIP file
                zip_path = os.path.join(temp_dir, f"{name.replace(' ', '_')}.zip")
                async with aiofiles.open(zip_path, "wb") as zip_file:
                    await zip_file.write(response.content)

                # Extract ZIP
                logger.info(f"Extracting ZIP to {temp_dir}")
                with zipfile.ZipFile(zip_path, "r") as zip_ref:
                    file_list = zip_ref.namelist()
                    logger.info(f"ZIP contains {len(file_list)} files")
                    zip_ref.extractall(temp_dir)

                source_path = os.path.join(temp_dir, folder)

                # Verify source path exists
                if not os.path.exists(source_path):
                    raise ValueError(
                        f"Folder '{folder}' not found in ZIP archive. Available paths: {os.listdir(temp_dir)}"
                    )

                # Move everything from source to quizzes directory
                logger.info(f"Moving contents from {source_path} to {server.quizzes_dir}")
                shutil.copytree(source_path, server.quizzes_dir, dirs_exist_ok=True)

                return web.json_response({"success": True, "message": server._t("quiz_downloaded", name=name)})

    except httpx.HTTPStatusError as e:
        logger.error(f"HTTP error downloading quiz: {e.response.status_code} - {e}")
        return web.json_response({"error": server._t("download_http", status=e.response.status_code)}, status=500)

    except httpx.RequestError as e:
        logger.error(f"Network error downloading quiz: {e}")
        return web.json_response({"error": server._t("network_error", error=str(e))}, status=500)

    except zipfile.BadZipFile as e:
        logger.error(f"Invalid ZIP file: {e}")
        return web.json_response({"error": server._t("not_zip")}, status=500)

    except ValueError as e:
        logger.error(f"Validation error: {e}")
        return web.json_response({"error": str(e)}, status=400)


@admin_auth_required
async def download_quiz_file(server, request):
    """Download a quiz YAML file (the name may include subfolders, URL-encoded)."""
    quiz_path = server.library.resolve(request.match_info["filename"])
    if not quiz_path or not os.path.isfile(quiz_path):
        return web.json_response({"error": server._t("quiz_not_found")}, status=404)
    filename = os.path.basename(quiz_path)
    return web.FileResponse(
        quiz_path,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
            "Content-Type": "text/yaml; charset=utf-8",
        },
    )
