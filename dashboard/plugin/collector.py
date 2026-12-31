"""Read selected Codex workspace metadata into memory."""

import hashlib
import json
import os
from pathlib import Path
import sqlite3
from contextlib import closing
from uuid import UUID

TOOLS = ("commandExecution", "mcpToolCall", "webSearch", "imageView", "fileChange",
         "dynamicToolCall", "imageGeneration")
INTERACTIONS = {"spawnAgent": "Assignment", "sendMessage": "Message",
                "sendInput": "Input", "followupTask": "Follow-up"}
LIFECYCLE = {"interacted": "interact", "completed": "finished", "interrupted": "cancel"}
TURN_STATES = {"inProgress": "working", "completed": "completed",
               "interrupted": "interrupted", "failed": "failed"}


def read_only(path):
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    connection.execute("BEGIN")
    return connection


def workspace_path(value):
    """Use one spelling for Win32 drive and UNC paths, leaving device paths intact."""
    path = Path(value)
    if os.name == "nt":
        prefix = "\\\\?\\"
        drive = path.drive
        if drive.upper().startswith(prefix + "UNC\\"):
            return Path("\\\\" + str(path)[8:])
        if drive.startswith(prefix) and len(drive) == 6 and drive.endswith(":"):
            return Path(str(path)[4:])
    return path


def workspace_filter(root, alias):
    """Match exact directories and descendants before applying the session limit."""
    paths = {str(root), str(alias)}
    if os.name == "nt":
        for path in tuple(paths):
            if path.startswith(("\\\\?\\", "\\\\.\\")):
                continue
            if path.startswith("\\\\"):
                paths.add("\\\\?\\UNC\\" + path[2:])
            else:
                paths.add("\\\\?\\" + path)
    collation = " COLLATE NOCASE" if os.name == "nt" else ""
    clause = f"cwd=?{collation} OR substr(cwd,1,?)=?{collation}"
    params = []
    for path in paths:
        prefix = path + os.sep
        params.extend((path, len(prefix), prefix))
    return " OR ".join([clause] * len(paths)), params


def project_root(path):
    folder = workspace_path(Path(path).expanduser().resolve())
    return next((p for p in (folder, *folder.parents) if (p / ".git").exists()), folder)


def project_key(root):
    return "p-" + hashlib.sha256(os.path.normcase(str(root)).encode()).hexdigest()[:16]


def thread_id(value):
    try:
        return str(UUID(str(value)))
    except ValueError:
        return None


def count(value):
    return value if type(value) is int and 0 <= value <= 2**53 - 1 else None


def usage_from_record(info):
    """Input includes cached tokens and output includes reasoning. Count each once."""
    total = info.get("total_token_usage") or {}
    last = info.get("last_token_usage") or {}
    if not isinstance(last, dict) or not isinstance(total, dict):
        return None, None
    usage = {"input": count(total.get("input_tokens")), "output": count(total.get("output_tokens")),
             "cached": count(total.get("cached_input_tokens")), "reasoning": count(total.get("reasoning_output_tokens"))}
    used = count(last.get("total_tokens"))
    limit = count(info.get("model_context_window"))
    context = {"used": used, "limit": limit, "estimate": True} if used is not None and limit else None
    return usage, context


def latest_usage(path):
    """Find the last complete count without decoding message bodies or tool payloads."""
    with path.open("rb") as file:
        end = file.seek(0, os.SEEK_END)
        tail = b""
        # Bound I/O on unsupported formats and very large attachments.
        floor = max(0, end - 8 * 1024 * 1024)
        while end > floor:
            start = max(floor, end - 65536)
            file.seek(start)
            parts = (file.read(end - start) + tail).split(b"\n")
            tail = parts.pop(0) if start else b""
            if len(tail) > 65536:
                tail = b""
            for line in reversed(parts):
                if len(line) > 65536 or b'"token_count"' not in line[:256]:
                    continue
                try:
                    record = json.loads(line)
                except (UnicodeError, ValueError):
                    continue
                if not isinstance(record, dict) or record.get("type") != "event_msg":
                    continue
                payload = record.get("payload")
                if isinstance(payload, dict) and payload.get("type") == "token_count":
                    info = payload.get("info")
                    if isinstance(info, dict) and info.get("total_token_usage"):
                        return usage_from_record(info)
            end = start
    return None, None


def resolve_status(turn, lifecycle):
    """Reconcile the child's latest turn with its parent's latest lifecycle marker."""
    if turn is None:
        return lifecycle[1] if lifecycle and lifecycle[1] in ("completed", "interrupted") else "unknown"
    status = TURN_STATES.get(turn["status"], "unknown")
    end = turn["completed_at"]
    if status == "working" and end is not None:
        status = "unknown"
    if not lifecycle:
        return status
    # Turn times have only second precision. A fractional timestamp on a
    # matching parent event doesn't make it a newer turn.
    at, kind = lifecycle
    turn_time = end if end is not None else turn["started_at"]
    if turn_time is not None and at // 1000 < turn_time:
        return status
    if kind == "started":
        # A start without a corresponding turn cannot prove active work.
        return "working" if status == "working" else "unknown"
    if kind == status:
        return status
    if turn_time is None or at // 1000 == turn_time:
        return "unknown"
    return kind


def read_events(history, agent, members, events, messages, lifecycle, turn_order):
    """Read only typed events. Never select command, prompt, result or transcript columns."""
    key = agent["id"]
    # A finished subagent can remain open for follow-ups. Use the last recorded
    # turn, including a newly started one, instead of the age of its last tool call.
    turns = history.execute(f"""
        SELECT started_at, completed_at, status FROM thread_turns
        WHERE thread_id=? ORDER BY {turn_order}
        """, (key,))
    latest = None
    undirected = 0
    for index, row in enumerate(turns):
        if index == 0:
            latest = row
        if row["started_at"]:
            events.append((row["started_at"] * 1000, key, "turn"))
        if row["completed_at"]:
            kind = {"failed": "failure", "interrupted": "cancel"}.get(row["status"], "stop")
            events.append((row["completed_at"] * 1000, key, kind))
    for row in history.execute("""
        SELECT item_type, COALESCE(completed_at_ms,created_at_ms) AS at
        FROM thread_items WHERE thread_id=? AND item_type IN (%s)
        """ % ",".join("?" for _ in (*TOOLS, "contextCompaction")), (key, *TOOLS, "contextCompaction")):
        if row["at"]:
            events.append((row["at"], key, "compact" if row["item_type"] == "contextCompaction" else "tool"))
    for row in history.execute("""
        SELECT item_type, COALESCE(completed_at_ms,created_at_ms) AS at,
               json_extract(item_json,'$.agentThreadId') AS participant,
               json_extract(item_json,'$.kind') AS kind,
               json_extract(item_json,'$.tool') AS tool,
               json_extract(item_json,'$.status') AS status,
               json_extract(item_json,'$.senderThreadId') AS sender,
               json_extract(item_json,'$.receiverThreadIds') AS recipients
        FROM thread_items WHERE thread_id=? AND item_type IN ('collabAgentToolCall','subAgentActivity')
          AND json_valid(item_json)
        """, (key,)):
        at = row["at"]
        if not at:
            continue
        if row["item_type"] == "subAgentActivity":
            # This event identifies a participant, but does not establish the sender.
            target = row["participant"]
            if target in members and row["kind"] in LIFECYCLE:
                events.append((at, target, LIFECYCLE[row["kind"]]))
                if row["kind"] == "interacted" and not (row["sender"] and row["recipients"]):
                    undirected += 1
            kind = row["kind"]
            if (target in members and members[target]["parentId"] == key
                    and kind in ("started", "completed", "interrupted")):
                previous = lifecycle.get(target)
                if not previous or at > previous[0]:
                    lifecycle[target] = (at, kind)
                elif at == previous[0] and kind != previous[1]:
                    lifecycle[target] = (at, "unknown")
            continue
        sender = row["sender"]
        if row["status"] != "completed" or sender != key or row["tool"] not in INTERACTIONS:
            continue
        try:
            recipients = json.loads(row["recipients"] or "[]")
        except (TypeError, ValueError):
            continue
        if not isinstance(recipients, list):
            continue
        for target in recipients:
            if isinstance(target, str) and target in members and target != sender:
                messages.append({"at": at, "from": sender, "to": target, "kind": INTERACTIONS[row["tool"]]})
                events.append((at, sender, "message"))
    return latest, undirected


FIELDS = """id, cwd, name, agent_role, agent_nickname, model, reasoning_effort,
            created_at_ms, updated_at_ms, rollout_path"""


class Collector:
    def __init__(self, home, roots, requested=None):
        self.home = Path(home).expanduser().resolve()
        self.aliases = {}
        for directory in roots:
            root = project_root(directory)
            # macOS can record /var while the same workspace resolves into /private/var.
            original = workspace_path(directory).absolute()
            alias = next((p for p in (original, *original.parents) if p.resolve() == root), root)
            self.aliases[root] = alias
        self.roots = sorted(self.aliases, key=lambda p: -len(p.parts))
        if not self.roots or any(not p.is_dir() or p == p.parent for p in self.roots):
            raise ValueError("Specify an existing project directory")
        self.requested = thread_id(requested)

    def readings(self, row):
        if not row["rollout_path"]:
            return None, None
        path = Path(row["rollout_path"]).resolve()
        if row["id"] not in path.name or path.suffix != ".jsonl" or not any(
                path.is_relative_to(self.home / part) for part in ("sessions", "archived_sessions")):
            return None, None
        try:
            return latest_usage(path) if path.is_file() else (None, None)
        except OSError:
            return None, None

    def session(self, state, history, row, project, fields, edge_status, turn_order):
        queue = [(row, None, False)]
        members = {}
        events, messages = [], []
        for item, parent, closed in queue:
            key = thread_id(item["id"])
            if not key or key in members:
                continue
            role = item["agent_role"] or ("Coordinator" if parent is None else "Agent")
            nickname = item["agent_nickname"] or ""
            label = role
            if nickname:
                label = nickname if parent and not item["agent_role"] else f"{role} · {nickname}"
            if parent and not nickname:
                label += " · " + key[-6:]
            usage, context = self.readings(item)
            members[key] = {"id": key, "parentId": parent, "name": label,
                            "status": "closed" if closed else "unknown",
                            "model": item["model"], "effort": item["reasoning_effort"],
                            "usage": usage, "context": context}
            if item["agent_path"]:
                members[key]["agentPath"] = item["agent_path"]
            events.append((item["created_at_ms"], key, "open" if parent is None else "join"))
            children = state.execute(f"""
                SELECT {fields}, {edge_status} AS edge_status FROM threads
                JOIN thread_spawn_edges AS edge ON edge.child_thread_id=threads.id
                WHERE thread_source='subagent' AND edge.parent_thread_id=?
                ORDER BY created_at_ms, id
                """, (key,))
            queue.extend((child, key, child["edge_status"] == "closed") for child in children)
        undirected = 0
        if history is not None:
            lifecycle, turns = {}, {}
            for key, agent in members.items():
                turns[key], count = read_events(history, agent, members, events, messages, lifecycle, turn_order)
                undirected += count
            for key, agent in members.items():
                if agent["status"] != "closed":
                    agent["status"] = resolve_status(turns[key], lifecycle.get(key))
        events.sort(key=lambda e: e[0], reverse=True)
        return {"id": row["id"], "project": project, "title": row["name"] or "Session " + row["id"][-8:],
                "agents": list(members.values()), "log": events, "messages": messages,
                "undirectedInteractions": undirected}

    def collect(self):
        projects, sessions = [], []
        try:
            history = read_only(self.home / "thread_history_1.sqlite")
        except sqlite3.Error:
            history = None
        try:
            with closing(read_only(self.home / "state_5.sqlite")) as state:
                # Some earlier indexes omit native paths, edge status or rollout ordering.
                thread_cols = {r["name"] for r in state.execute("PRAGMA table_info(threads)")}
                fields = FIELDS + (", threads.agent_path" if "agent_path" in thread_cols else ", NULL AS agent_path")
                edge_cols = {r["name"] for r in state.execute("PRAGMA table_info(thread_spawn_edges)")}
                edge_status = "edge.status" if "status" in edge_cols else "NULL"
                turn_cols = {r["name"] for r in history.execute("PRAGMA table_info(thread_turns)")} if history else set()
                turn_order = "rollout_ordinal DESC" if "rollout_ordinal" in turn_cols else "started_at DESC, rowid DESC"
                seen = set()
                for root in self.roots:
                    key = project_key(root)
                    projects.append({"name": root.name, "key": key, "path": str(root)})
                    condition, params = workspace_filter(root, self.aliases[root])
                    rows = state.execute(f"""
                        SELECT {fields} FROM threads
                        WHERE archived=0 AND thread_source='user'
                          AND ({condition})
                        ORDER BY (id=?) DESC, updated_at_ms DESC LIMIT 100
                        """, (*params, self.requested))
                    for row in rows:
                        raw = row["id"]
                        if thread_id(raw) != raw or raw in seen:
                            continue
                        cwd = workspace_path(Path(row["cwd"]).resolve())
                        if not cwd.is_relative_to(root):
                            continue
                        nearest = project_root(cwd)
                        if nearest != root and (nearest / ".git").exists():
                            continue
                        seen.add(raw)
                        sessions.append(self.session(state, history, row, key, fields, edge_status, turn_order))
        finally:
            if history is not None:
                history.close()
        sessions.sort(key=lambda s: s["log"][0][0], reverse=True)
        return {"projects": projects, "sessions": sessions, "focus": self.requested if self.requested in seen else None,
                "partial": history is None}
