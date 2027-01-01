"""MCP boundary for conversation-scoped Coordinator settings."""

import json
import sqlite3

import coordinators
from orbit_runtime import SESSIONS_DISABLED, sessions_enabled
import sessions
import teamwork


EDIT = {
    "activation": teamwork.string(32, pattern="^[a-f0-9]{32}$"),
    "revision": {"type": "integer", "minimum": 1},
    "settings": {
        "type": "object",
        "description": "Complete editable settings from read, with the requested changes. Keep limits.session_turns unchanged.",
    },
}
SAVE = {"thread": {"type": "string", "format": "uuid"}, **EDIT}
ACTIONS = ("init", "read", "switch", "confirm", "turn", "save", "reset")
WRITE = {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}
TOOLS = [
    {
        "name": "orbit_coordinator",
        "description": "Only for explicit Orbit coordination in the calling chat. "
                       "init requires a unique request_id per activation (reuse for retry) and accepts a label. "
                       "read defaults to the current activation. All other actions require activation. "
                       "switch selects it. confirm requires explicit user confirmation. "
                       "turn applies saved settings at the start of a user turn. "
                       "save stages a complete settings object and reset stages personal defaults. "
                       "Supply revision for confirm, turn, save and reset.",
        "inputSchema": {
            "type": "object", "additionalProperties": False, "required": ["action"],
            "properties": {
                "action": {"type": "string", "enum": list(ACTIONS)},
                "request_id": teamwork.KEY, "label": teamwork.string(80), **EDIT,
            },
        },
        "annotations": WRITE,
    },
    {
        "name": "orbit_settings_save", "title": "Save Coordinator preferences",
        "description": "Stage settings for one Coordinator in the current conversation for the next user turn.",
        "inputSchema": {"type": "object", "additionalProperties": False,
                        "required": list(SAVE), "properties": SAVE},
        "annotations": WRITE,
        "_meta": {"ui": {"visibility": ["app"]}},
    },
]


def panel(home, root):
    """Keep team handles and command results out of the embedded app."""
    view = coordinators.panel(home, root)
    if not view:
        return None
    items = []
    for row in view["items"]:
        item = {key: row[key] for key in ("activation", "label", "revision", "applied_revision",
                                           "confirmed", "settings", "applied")}
        try:
            team = coordinators.team_for(home, root, item["activation"])
            item["preview"] = sessions.preview(home, team)
        except (ValueError, OSError, sqlite3.Error, sessions.SessionError):
            item["preview"] = None
        items.append(item)
    return {"thread": root, "editable": True, "current": view["current"], "items": items,
            "defaults": view["defaults"], "sessions_enabled": sessions_enabled()}


def runtime(home):
    """Report shared capacity before team creation without starting a client."""
    capacity = sessions.preview(home, None)
    enabled = sessions_enabled()
    if not enabled:
        issue = SESSIONS_DISABLED
    elif capacity["limit"] == 0:
        issue = sessions.LIMIT_ERROR
    else:
        from session_sdk import runtime_issue

        issue = runtime_issue()
    return {"sessions_enabled": enabled, "runtime_issue": issue, "limit": capacity["limit"],
            "process_active": capacity["process_active"]}


def call(params, home, root):
    """Use the same revision checks for chat edits and the app's narrower save."""
    app = params["name"] == "orbit_settings_save"
    try:
        if not root:
            raise ValueError("Orbit needs a verified current conversation. Use chat-only settings for now.")
        args = params.get("arguments")
        if not isinstance(args, dict):
            raise ValueError("Expected Coordinator settings arguments.")
        if app:
            if args.keys() != SAVE.keys() or args["thread"] != root:
                raise ValueError("Reload settings in the original conversation before saving.")
            args = {"action": "save", **{key: args[key] for key in EDIT}}
        result = coordinators.command(home, root, args)
        if not app:
            if result:
                result["runtime"] = runtime(home)
            return {"structuredContent": result, "content": [{"type": "text", "text": json.dumps(result)}]}
    except ValueError as exc:
        return {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
    except (OSError, sqlite3.Error):
        return {"isError": True, "content": [{"type": "text", "text": "Cannot access local Coordinator settings."}]}
    # A failed refresh after a committed write must not imply the save failed.
    try:
        view = panel(home, root)
    except (OSError, sqlite3.Error, ValueError):
        view = None
    text = "Settings saved for the next user turn." if view else "Settings saved. Reload to see changes."
    return {"content": [{"type": "text", "text": text}], "_meta": {"delegation": view}}
