"""Admin API of the archive: the list of runs, their files and downloads (testum/archive.py reads the folders)."""

import os
from functools import partial
from urllib.parse import quote

import aiofiles
from aiohttp import web

from .. import archive
from ..translations import CSV_TEXTS
from ..utils import admin_auth_required


def register(app: web.Application, server):
    """Add the routes of this module."""
    app.router.add_get("/api/admin/archive", partial(list_runs, server))
    app.router.add_get("/api/admin/archive/{run}/{filename}", partial(get_file, server))
    app.router.add_get("/api/admin/archive-zip/{run}", partial(download_zip, server))


@admin_auth_required
async def list_runs(server, request):
    """Runs in the archive, newest first; the current run gets its live numbers."""
    current = server.run_writer.run_name
    if current:
        # The current run: its CSV files are listed before the periodic flush writes them
        await server.run_writer.flush_answers()
        await server.run_writer.flush_users()
    runs = archive.list_runs(server.archive_dir)
    for run in runs:
        run["current"] = run["name"] == current
        if run["current"]:
            run.update(server.run_writer.summary())
    return web.json_response({"runs": runs, "current": current, "left_columns": sorted(left_aligned_headers(server))})


def left_aligned_headers(server) -> set:
    """CSV headers of free text: the user's name, registration fields and the question and answer texts.

    They stay left-aligned in the table view and in XLSX; every other column (dates, results, times,
    counts) is centered.
    """
    # answers_with_users.csv, then the other files in every language (old runs keep theirs)
    headers = {"username", "question", "selected_answer", "correct_answer"}
    for texts in CSV_TEXTS.values():
        headers.update(texts[key] for key in ("name", "question", "answer", "correct_answer"))
    registration = getattr(server.config, "registration", None)
    labels = list(getattr(registration, "fields", None) or []) + list(
        getattr(registration, "disabled_fields", None) or []
    )
    for label in labels:
        headers.update({label, label.replace(" ", "_"), label.lower().replace(" ", "_")})
    return headers


@admin_auth_required
async def download_zip(server, request):
    """All files of a run in one zip, named after the run."""
    run = request.match_info["run"]
    if not archive.is_valid_run_name(run):
        return web.json_response({"error": server._t("invalid_filename")}, status=400)
    run_dir = os.path.join(server.archive_dir, run)
    if not os.path.isdir(run_dir):
        return web.json_response({"error": server._t("file_not_found")}, status=404)
    if run == server.run_writer.run_name:
        # The current run: include what is still in memory
        await server.run_writer.flush_answers()
        await server.run_writer.flush_users()
        server.run_writer.write_summary()
    return web.Response(
        body=archive.zip_run(run_dir),
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(run + '.zip')}",
            "Content-Type": "application/zip",
        },
    )


@admin_auth_required
async def get_file(server, request):
    """One file of a run: as text to view (10 MB at most), or as a download with ?download=1."""
    run = request.match_info["run"]
    filename = request.match_info["filename"]
    if not archive.is_valid_run_name(run) or not archive.is_valid_file_name(filename):
        return web.json_response({"error": server._t("invalid_filename")}, status=400)
    file_path = os.path.join(server.archive_dir, run, filename)
    if run == server.run_writer.run_name:
        # The current run: show what is still in memory too (the file may not be written yet)
        await server.run_writer.flush_answers()
        await server.run_writer.flush_users()
    if not os.path.isfile(file_path):
        return web.json_response({"error": server._t("file_not_found")}, status=404)

    if request.query.get("download") and request.query.get("format") == "xlsx" and filename.endswith(".csv"):
        xlsx_name = f"{run}-{filename[: -len('.csv')]}.xlsx"
        return web.Response(
            body=archive.csv_to_xlsx(file_path, left_aligned_headers(server)),
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{quote(xlsx_name)}",
                "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            },
        )

    if request.query.get("download"):
        content_type = "text/csv" if filename.endswith(".csv") else "text/plain"
        return web.FileResponse(
            file_path,
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f'{run}-{filename}')}",
                "Content-Type": content_type,
            },
        )

    max_view_size = 1024 * 1024 * 10
    file_size = os.path.getsize(file_path)
    if file_size > max_view_size:
        return web.json_response({"error": server._t("file_too_large", size=file_size), "size": file_size}, status=400)
    try:
        async with aiofiles.open(file_path, "r", encoding="utf-8") as f:
            content = await f.read()
    except UnicodeDecodeError:
        return web.json_response({"error": server._t("file_not_utf8")}, status=400)
    return web.Response(text=content, content_type="text/plain")
