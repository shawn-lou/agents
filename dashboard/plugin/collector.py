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


def read_only(path):
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    connection.execute("BEGIN")
    return connection


def project_root(path):
    folder = Path(path).expanduser().resolve()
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


def read_events(history, agent, members, events, messages):
    """Read only typed events. Never select command, prompt, result or transcript columns."""
    key = agent["id"]
    for row in history.execute(
            "SELECT started_at, completed_at, status FROM thread_turns WHERE thread_id=?", (key,)):
        if row["started_at"]:
            events.append((row["started_at"] * 1000, key, "turn"))
        if row["completed_at"]:
            events.append((row["completed_at"] * 1000, key,
                           "stop" if row["status"] == "completed" else "cancel"))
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


FIELDS = """id, cwd, name, agent_role, agent_nickname, model, reasoning_effort,
            created_at_ms, updated_at_ms, rollout_path"""


class Collector:
    def __init__(self, home, roots, requested=None):
        self.home = Path(home).expanduser().resolve()
        self.aliases = {}
        for directory in roots:
            root = project_root(directory)
            # macOS can record /var while the same workspace resolves into /private/var.
            original = Path(directory).absolute()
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

    def session(self, state, history, row, project):
        queue = [(row, None)]
        members = {}
        events, messages = [], []
        for item, parent in queue:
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
                            "model": item["model"], "effort": item["reasoning_effort"],
                            "usage": usage, "context": context}
            events.append((item["created_at_ms"], key, "open" if parent is None else "join"))
            children = state.execute(f"""
                SELECT {FIELDS} FROM threads WHERE thread_source='subagent' AND id IN
                  (SELECT child_thread_id FROM thread_spawn_edges WHERE parent_thread_id=?)
                ORDER BY created_at_ms, id
                """, (key,))
            queue.extend((child, key) for child in children)
        if history is not None:
            for agent in members.values():
                read_events(history, agent, members, events, messages)
        events.sort(key=lambda e: e[0], reverse=True)
        return {"id": row["id"], "project": project, "title": row["name"] or "Session " + row["id"][-8:],
                "agents": list(members.values()), "log": events, "messages": messages}

    def collect(self):
        projects, sessions = [], []
        try:
            history = read_only(self.home / "thread_history_1.sqlite")
        except sqlite3.Error:
            history = None
        try:
            with closing(read_only(self.home / "state_5.sqlite")) as state:
                seen = set()
                for root in self.roots:
                    key = project_key(root)
                    projects.append({"name": root.name, "key": key, "path": str(root)})
                    prefix = str(root) + os.sep
                    alias = str(self.aliases[root])
                    alternate = alias + os.sep
                    rows = state.execute(f"""
                        SELECT {FIELDS} FROM threads
                        WHERE archived=0 AND thread_source='user'
                          AND (cwd=? OR substr(cwd,1,?)=? OR cwd=? OR substr(cwd,1,?)=?)
                        ORDER BY (id=?) DESC, updated_at_ms DESC LIMIT 100
                        """, (str(root), len(prefix), prefix, alias, len(alternate), alternate, self.requested))
                    for row in rows:
                        raw = row["id"]
                        if thread_id(raw) != raw or raw in seen:
                            continue
                        cwd = Path(row["cwd"]).resolve()
                        if not cwd.is_relative_to(root):
                            continue
                        nearest = project_root(cwd)
                        if nearest != root and (nearest / ".git").exists():
                            continue
                        seen.add(raw)
                        sessions.append(self.session(state, history, row, key))
        finally:
            if history is not None:
                history.close()
        sessions.sort(key=lambda s: s["log"][0][0], reverse=True)
        return {"projects": projects, "sessions": sessions, "focus": self.requested if self.requested in seen else None,
                "partial": history is None}
