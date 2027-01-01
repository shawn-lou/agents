"""Serve the Orbit dashboard and coordination tools, or export a private dashboard snapshot."""

import argparse
import base64
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
import threading
import time

sys.dont_write_bytecode = True


def codex_home():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


if __name__ == "__main__" and "--stdio" in sys.argv[1:]:
    from orbit_runtime import select_runtime

    select_runtime(codex_home())


import delegation_api
import sessions
import teamwork
from avatars import avatar_images, avatar_slot
from collector import Collector, project_root, read_only, thread_id
from projection import project_workers

HERE = Path(__file__).resolve().parent
VERSION = json.loads((HERE / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
URI = "ui://orbit/dashboard.html"
MIME = "text/html;profile=mcp-app"
TOOL = {
    "name": "orbit_get_dashboard", "title": "Show Orbit team dashboard",
    "description": "Inspect the requested local Codex project. Pass the current workspace's absolute path. "
                   "A matching thread selects the team. Never choose a session by recency.",
    "inputSchema": {
        "type": "object", "required": ["project"], "additionalProperties": False,
        "properties": {
            "project": {"type": "string", "minLength": 1, "description": "Absolute project directory."},
            "thread": {"type": "string", "format": "uuid", "description": "Requested Codex thread ID."},
        },
    },
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    "_meta": {"ui": {"resourceUri": URI}, "openai/outputTemplate": URI},
}

PANEL = {
    "name": "orbit_open_panel", "title": "Orbit",
    "description": "Open the team dashboard for the conversation containing this panel.",
    "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    "annotations": {**TOOL["annotations"], "title": "Orbit"},
    "icons": [{"src": "data:image/svg+xml;base64," +
               base64.b64encode((HERE / "ui/orbit.svg").read_bytes()).decode("ascii"),
               "mimeType": "image/svg+xml"}],
    "_meta": {
        "ui": {"resourceUri": URI, "visibility": ["app"]},
        "openai/ui": {"entrypoints": [{"type": "thread"}]},
    },
}


AGENT_CONTEXT = {
    "name": "orbit_agent_context", "title": "View subagent activity",
    "description": "Read a selected subagent's visible updates and results inside Orbit.",
    "inputSchema": {
        "type": "object", "additionalProperties": False, "required": ["session", "agent"],
        "properties": {
            "session": {"type": "string", "format": "uuid"},
            "agent": {"type": "string", "format": "uuid"},
            "before": {"type": "integer", "minimum": 1},
        },
    },
    "annotations": TOOL["annotations"],
    "_meta": {"ui": {"visibility": ["app"]}},
}


def agent_context(args):
    """Read only public agent updates after checking membership in the selected session."""
    if not isinstance(args, dict) or set(args) - {"session", "agent", "before"}:
        raise ValueError("Expected a session and subagent")
    before = args.get("before", 2**63 - 1)
    if type(before) is not int or not 0 < before < 2**63:
        raise ValueError("Invalid message cursor")
    session, agent = thread_id(args.get("session")), thread_id(args.get("agent"))
    if not session or not agent or session == agent:
        raise ValueError("Invalid thread selection")
    try:
        with closing(read_only(codex_home() / "state_5.sqlite")) as db:
            found = db.execute("""
                WITH RECURSIVE tree(id) AS (
                    SELECT id FROM threads WHERE id=? AND thread_source='user' AND archived=0
                    UNION
                    SELECT t.id FROM tree
                    JOIN thread_spawn_edges e ON e.parent_thread_id=tree.id
                    JOIN threads t ON t.id=e.child_thread_id WHERE t.thread_source='subagent'
                )
                SELECT 1 FROM tree WHERE id=?
            """, (session, agent)).fetchone()
        if not found:
            return {"isError": True, "content": [{"type": "text", "text": "Subagent unavailable in this session."}]}
        with closing(read_only(codex_home() / "thread_history_1.sqlite")) as history:
            rows = history.execute("""
                SELECT rowid, created_at_ms, json_extract(item_json, '$.phase') AS phase,
                       json_extract(item_json, '$.text') AS body
                FROM thread_items
                WHERE thread_id=? AND rowid < ? AND item_type='agentMessage'
                  AND json_valid(item_json) AND json_type(item_json, '$.text')='text'
                  AND json_extract(item_json, '$.phase') IN ('commentary', 'final_answer')
                ORDER BY rowid DESC LIMIT 41
            """, (agent, before)).fetchall()
    except (OSError, sqlite3.Error):
        return {"isError": True, "content": [{"type": "text", "text": "Agent history unavailable."}]}
    page = rows[:40]
    messages = [{"at": row["created_at_ms"], "phase": row["phase"], "text": row["body"]}
                for row in reversed(page)]
    return {"content": [{"type": "text", "text": "Subagent view loaded."}],
            "_meta": {"agentContext": {"session": session, "agent": agent, "messages": messages,
                                       "before": page[-1]["rowid"] if len(rows) > len(page) else None}}}


def panel_scope(params):
    """Resolve the invoking thread only. The MCP process runs in its plugin cache."""
    meta = params.get("_meta", {})
    if not isinstance(meta, dict):
        return None
    source = meta.get("threadId", os.environ.get("CODEX_THREAD_ID"))
    key = thread_id(source) if isinstance(source, str) else None
    if key:
        with closing(read_only(codex_home() / "state_5.sqlite")) as db:
            row = db.execute("SELECT cwd FROM threads WHERE id=? AND archived=0 AND thread_source='user'",
                             (key,)).fetchone()
        if row and row["cwd"] and Path(row["cwd"]).is_dir():
            return {"project": row["cwd"], "thread": key}
    return None


def coordinator_root(params):
    """Only a host-supplied, unambiguous user thread may access its settings."""
    env = os.environ.get("CODEX_THREAD_ID")
    try:
        scope = panel_scope(params)
    except (ValueError, OSError, sqlite3.Error):
        return None
    if scope and (not env or scope["thread"] == thread_id(env)):
        return scope["thread"]
    return None


def collect(project, thread=None, include_text=False):
    if not isinstance(project, str) or not Path(project).is_absolute():
        raise ValueError("Use an absolute project path.")
    if thread is not None and (not isinstance(thread, str) or not thread_id(thread)):
        raise ValueError("Specify a valid thread UUID.")
    root = project_root(project)
    if not Path(project).is_dir() or root in (root.parent, Path.home().resolve()):
        raise ValueError("Select a specific project.")
    home = codex_home()
    selected = thread or os.environ.get("CODEX_THREAD_ID")
    data = Collector(home, [project], selected).collect()
    data["historyUnavailable"] = data["partial"]
    data["tasksUnavailable"] = False
    for session in data["sessions"]:
        for agent in session["agents"]:
            if agent["parentId"] is not None:
                agent["avatarSlot"] = avatar_slot(agent["id"])
    data["observed"] = int(time.time() * 1000)
    try:
        from library import profiles
        data["library"] = profiles(os.environ.get("ORBIT_LIBRARY") or root, include_text)
    except ModuleNotFoundError:
        data["library"] = {"records": [], "unexpected": [], "note": "Profile preview requires Python 3.11+."}
    except (OSError, UnicodeError):
        data["library"] = {"records": [], "unexpected": [], "note": "Profile files unavailable."}
    return data


def document(data=None):
    """Inline assets and escape all embedded data, including user-controlled titles."""
    def asset(name):
        return (HERE / "ui" / name).read_text(encoding="utf-8")

    mode = "snapshot" if data is not None else "mcp"
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    scripts = "\n".join(asset(name + ".js") for name in ("icons", "activity", "charts", "team", "delegation", "app"))
    return f"""<!doctype html>
<html lang="en" data-source="{mode}" data-version="{VERSION}">
<head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Orbit · Codex agents</title>
<style>{asset("codex.css")}</style></head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header id="shell"></header><main id="main" tabindex="-1"></main>
<dialog id="agent-view" aria-label="Subagent activity"></dialog>
<aside id="popover" hidden></aside><dialog id="dialog"></dialog><div role="status" id="notice"></div>
<script type="application/json" id="orbit-data">{payload}</script>
<script type="application/json" id="orbit-avatars">{json.dumps(avatar_images(data))}</script>
<script>{scripts}</script></body></html>"""


def attach_tasks(data):
    """Attach private team activity only to the live dashboard, never snapshots."""
    home = codex_home()
    conversations = data["sessions"]
    try:
        teams = teamwork.dashboard_teams(home, [s["id"] for s in conversations])
    except (OSError, ValueError, sqlite3.Error):
        data["partial"] = True
        data["tasksUnavailable"] = True
        for session in conversations:
            session["tasksUnavailable"] = True
        teams = {}
    for session in conversations:
        team, session["tasks"] = teams.get(session["id"], (None, []))
        try:
            receipts = sessions.dashboard(home, team) if team else []
        except (OSError, ValueError, sqlite3.Error, sessions.SessionError):
            data["partial"] = data["sessionsUnavailable"] = session["sessionsUnavailable"] = True
            receipts = []
        project_workers(session, receipts)
    conversations.sort(key=lambda session: session["log"][0][0], reverse=True)


def call_tool(params):
    args = params.get("arguments", {})
    panel = params.get("name") == PANEL["name"]
    if not isinstance(args, dict) or (panel and args) or (not panel and params.get("name") != TOOL["name"]) or set(args) - {"project", "thread"}:
        raise ValueError("Unknown tool or parameters")
    try:
        if panel:
            args = panel_scope(params)
            if not args:
                return {"content": [{"type": "text", "text": "Choose a local project to open Orbit."}],
                        "_meta": {"chooseProject": True}}
        data = collect(args.get("project"), args.get("thread"))
    except (OSError, ValueError, sqlite3.Error):
        return {"isError": True, "_meta": {"scope": args or None, "panel": panel},
                "content": [{"type": "text", "text":
            "Cannot read Codex activity. Check the absolute workspace path, thread UUID, local Codex index and CODEX_HOME."}]}
    attach_tasks(data)
    # Settings belong only to the invoking conversation, never to a browsed project.
    try:
        root = coordinator_root(params)
        if root and ("thread" not in args or thread_id(args["thread"]) == root):
            current = next((s for s in data["sessions"] if s["id"] == root), None)
            if current is not None and (settings := delegation_api.panel(codex_home(), root)):
                current["delegation"] = settings
    except (ValueError, OSError, sqlite3.Error):
        pass  # Keep unrelated dashboard views working when the editor is unavailable.
    target = next((s for s in data["sessions"] if s["id"] == data["focus"]), None)
    summary = {"sessionCount": len(data["sessions"]), "partial": data["partial"], "observed": data["observed"],
               "focus": data["focus"], "agents": target["agents"] if target else [],
               "messages": target["messages"] if target else [],
               "undirectedInteractions": target["undirectedInteractions"] if target else 0}
    text = (f"Orbit found {len(target['agents'])} agent(s) and {len(target['messages'])} directed event(s). "
            "Coordinator is the default main thread label. Context is an estimate." if target else
            f"Orbit found {len(data['sessions'])} session(s). Select a session to view the team.")
    return {"content": [{"type": "text", "text": text}], "structuredContent": summary,
            "_meta": {"orbit": data, "scope": args, "panel": panel}}


def dispatch(method, params):
    if method == "initialize":
        versions = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
        version = params.get("protocolVersion")
        return {"protocolVersion": version if version in versions else versions[0],
                "serverInfo": {"name": "orbit", "version": VERSION}, "capabilities": {"tools": {}, "resources": {}}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [TOOL, PANEL, AGENT_CONTEXT, *teamwork.TOOLS, *sessions.tools(), *delegation_api.TOOLS]}
    if method == "tools/call":
        if params.get("name") == AGENT_CONTEXT["name"]:
            return agent_context(params.get("arguments"))
        if any(tool["name"] == params.get("name") for tool in delegation_api.TOOLS):
            return delegation_api.call(params, codex_home(), coordinator_root(params))
        if any(tool["name"] == params.get("name") for tool in teamwork.TOOLS):
            args = params.get("arguments")
            if (params["name"] == "orbit_team_start" and isinstance(args, dict)
                    and "activation" in args and not coordinator_root(params)):
                return {"isError": True, "content": [{"type": "text", "text":
                        "A verified current conversation is required to bind a Coordinator."}]}
            result = teamwork.call(params, codex_home())
            if params["name"] == "orbit_task_set" and not result.get("isError"):
                sessions.task_changed(**result["structuredContent"])
            return result
        if any(tool["name"] == params.get("name") for tool in sessions.tools()):
            return sessions.call(params, codex_home())
        return call_tool(params)
    if method == "resources/list":
        return {"resources": [{"uri": URI, "name": "Orbit", "mimeType": MIME}]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        if params.get("uri") != URI:
            raise ValueError("Unknown resource")
        return {"contents": [{"uri": URI, "mimeType": MIME, "text": document(),
                              "_meta": {"ui": {"csp": {"connectDomains": [], "resourceDomains": []}}}}]}
    raise LookupError(method)


def stdio():
    from approval_bridge import Forms

    lock = threading.Lock()

    def send(message):
        with lock:
            print(json.dumps(message, separators=(",", ":")), flush=True)

    forms = Forms(send)
    try:
        _serve(forms, send)
    finally:
        forms.cancel()


def _serve(forms, send):
    for line in sys.stdin.buffer:
        result = {"jsonrpc": "2.0", "id": None}
        try:
            request = json.loads(line)
            if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
                raise ValueError()
            if "method" not in request and ("result" in request or "error" in request):
                forms.reply(request)
                continue
            if "id" not in request:
                if request.get("method") == "notifications/cancelled":
                    params = request.get("params")
                    if isinstance(params, dict) and params.get("requestId") is not None:
                        forms.cancel(params["requestId"])
                continue
            result["id"] = request["id"]
            params = request.get("params", {})
            if not isinstance(params, dict):
                raise ValueError()
            method = request.get("method")
            result["result"] = dispatch(method, params)
            if method == "initialize":
                forms.initialize(params)
            if (method == "tools/call" and params.get("name") == "orbit_session_read"
                    and not result["result"].get("isError")
                    and forms.offer(result, lambda p=params: sessions.active_approvals(p, codex_home()))):
                continue
        except json.JSONDecodeError:
            result["error"] = {"code": -32700, "message": "Invalid JSON"}
        except LookupError:
            result["error"] = {"code": -32601, "message": "Method not found"}
        except (ValueError, TypeError):
            result["error"] = {"code": -32602, "message": "Invalid parameters"}
        except Exception:
            result["error"] = {"code": -32603, "message": "Orbit could not complete the request"}
        send(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--stdio", action="store_true")
    modes.add_argument("--snapshot", type=Path, help="Create a new standalone HTML snapshot")
    parser.add_argument("--project", default=str(Path.cwd()))
    parser.add_argument("--thread")
    parser.add_argument("--include-profiles", action="store_true", help="Embed complete profile files in a private snapshot")
    args = parser.parse_args()
    if args.stdio:
        try:
            return stdio()
        finally:
            sessions.close()
    try:
        data = collect(args.project, args.thread, args.include_profiles)
        page = document(data)
        with open(args.snapshot, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as file:
            file.write(page)
        print(args.snapshot.resolve())
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(f"Cannot create snapshot ({type(exc).__name__}). Check your project, local Codex index and new output path.")


if __name__ == "__main__":
    main()
