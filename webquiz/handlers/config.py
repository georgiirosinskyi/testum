"""Admin API: save the config file, export and import the settings of the form."""

from functools import partial

import yaml
from aiohttp import web

from ..config_service import (
    FORM_CONFIG_KEYS,
    ConfigApplyError,
    config_form_data,
    form_settings,
    merge_config,
    read_config_file,
    restart_reasons,
    save_config,
)
from ..utils import admin_auth_required


def register(app: web.Application, server):
    """Add the routes of this module."""
    app.router.add_put("/api/admin/config", partial(update_config, server))
    app.router.add_post("/api/admin/config/export", partial(export_config, server))
    app.router.add_post("/api/admin/config/import", partial(import_config, server))


@admin_auth_required
async def export_config(server, request):
    """The settings of the form as a YAML file: {data: {...}} -> {content, filename}."""
    data = (await request.json()).get("data")
    if not isinstance(data, dict):
        return web.json_response({"error": server._t("data_not_dict")}, status=400)
    settings = form_settings(data)
    errors = []
    if not server._validate_config_data(settings, errors):
        return web.json_response({"error": server._t("config_invalid"), "errors": errors}, status=400)
    content = yaml.safe_dump(settings, allow_unicode=True, sort_keys=False, default_flow_style=False)
    return web.json_response({"content": content, "filename": "webquiz-settings.yaml"})


@admin_auth_required
async def import_config(server, request):
    """Read a settings file (or a whole webquiz.yaml) for the form without saving it.

    {content: yaml} -> {data: the form sections found in it, ignored: other top-level keys}
    """
    content = (await request.json()).get("content")
    try:
        parsed = yaml.safe_load(content) if isinstance(content, str) else None
    except yaml.YAMLError as e:
        return web.json_response({"error": server._t("invalid_yaml_syntax", error=str(e))}, status=400)
    settings = form_settings(parsed)
    if not settings:
        return web.json_response({"error": server._t("settings_file_invalid")}, status=400)
    errors = []
    if not server._validate_config_data(settings, errors):
        return web.json_response({"error": server._t("config_invalid"), "errors": errors}, status=400)
    ignored = sorted(str(key) for key in parsed if key not in FORM_CONFIG_KEYS)
    return web.json_response({"data": settings, "ignored": ignored})


@admin_auth_required
async def update_config(server, request):
    """Update server configuration file and apply changes.

    Validates YAML syntax and structure, writes to file, then hot-reloads
    configuration and restarts current quiz if one is active.

    Accepts two formats:
    - {"content": "yaml string"} — direct YAML content (existing flow)
    - {"data": {section: {...}}} — JSON partial update (merges into existing config)

    Args:
        request: aiohttp request with config content

    Returns:
        JSON response with success status, config_content and config_data
    """
    request_data = await request.json()

    # Get config file path (use the actual path that was loaded)
    config_path = server.config.config_path
    if not config_path:
        return web.json_response(
            {"error": server._t("no_config_file")}, status=400
        )

    # Determine format: JSON data merge or direct YAML content
    if "data" in request_data:
        # JSON partial update: merge into existing config
        merge_data = request_data["data"]
        if not isinstance(merge_data, dict):
            return web.json_response({"error": server._t("data_not_dict")}, status=400)

        content = merge_config(await read_config_file(config_path), merge_data)
    else:
        content = request_data.get("content", "").strip()

    # Validate YAML syntax
    try:
        parsed_config = yaml.safe_load(content) if content else {}
    except yaml.YAMLError as e:
        return web.json_response({"error": server._t("invalid_yaml_syntax", error=str(e))}, status=400)

    # Validate config structure
    errors = []
    if not server._validate_config_data(parsed_config, errors):
        return web.json_response({"error": server._t("config_invalid"), "errors": errors}, status=400)

    reasons = []

    async def apply(new_config):
        reasons.extend(restart_reasons(server.config, new_config, parsed_config))
        await server.apply_config_changes(new_config)
        await server.restart_current_quiz()

    try:
        await save_config(config_path, content, apply)
    except ConfigApplyError as e:
        return web.json_response(
            {
                "success": False,
                "error": server._t("config_apply_failed", error=str(e)),
                "config_path": config_path,
            },
            status=500,
        )

    # Build response message based on restart requirements
    if reasons:
        message = server._t("config_saved_restart", reasons=", ".join(reasons))
    elif server.current_quiz_file:
        message = server._t("config_saved_restarted")
    else:
        message = server._t("config_saved")

    # Read back saved content and parse for response
    saved_content = ""
    saved_data = config_form_data({"language": server.config.language})
    try:
        saved_content = await read_config_file(config_path)
        saved_data = config_form_data(yaml.safe_load(saved_content) if saved_content.strip() else {})
    except Exception:
        pass

    return web.json_response(
        {
            "success": True,
            "message": message,
            "config_path": config_path,
            "restart_required": reasons,
            "config_content": saved_content,
            "config_data": saved_data,
        }
    )
