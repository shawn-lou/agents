"""Project the active local Coordinator turn onto App Server's sandbox API."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3

from collector import read_only, thread_id, workspace_path


def _require(condition):
    if not condition:
        raise ValueError


def _active_context(home, thread):
    """Look up the exact active root turn. Never reuse a previous turn or config defaults."""
    _require(thread and thread_id(thread) == thread)
    with closing(read_only(home / "state_5.sqlite")) as state:
        row = state.execute("""
            SELECT rollout_path, cwd, sandbox_policy, approval_mode FROM threads
            WHERE id=? AND archived=0 AND agent_path IS NULL AND NOT EXISTS
            (SELECT 1 FROM thread_spawn_edges WHERE child_thread_id=threads.id)
        """, (thread,)).fetchone()
        _require(row)
    with closing(read_only(home / "thread_history_1.sqlite")) as history:
        turn = history.execute("""
            SELECT turn_id, status, completed_at, rollout_byte_offset FROM thread_turns
            WHERE thread_id=? ORDER BY rollout_ordinal DESC LIMIT 1
        """, (thread,)).fetchone()
        _require(turn and turn["status"] == "inProgress" and turn["completed_at"] is None)
    path = workspace_path(row["rollout_path"]).resolve(strict=True)
    _require(path.is_relative_to((home / "sessions").resolve()) and path.name.endswith(f"-{thread}.jsonl"))
    # Read only the start marker and its context at the recorded offset.
    with path.open("rb") as stream:
        stream.seek(turn["rollout_byte_offset"])
        start = json.loads(stream.readline(65536))
        _require(start["type"] == "event_msg" and start["payload"]["type"] == "task_started")
        _require(start["payload"]["turn_id"] == turn["turn_id"])
        # Fresh chats can have initial instructions and world state before the
        # context. Skip their bodies without decoding them, and bound the scan.
        limit = stream.tell() + 4 * 1024 * 1024
        while stream.tell() < limit:
            line = stream.readline(limit - stream.tell())
            _require(line.endswith(b"\n"))
            if b'"turn_context"' in line[:128]:
                record = json.loads(line)
                break
        else:
            raise ValueError
    context = record["payload"]
    _require(record["type"] == "turn_context" and context["turn_id"] == turn["turn_id"])
    _require(context.get("root_turn_id", turn["turn_id"]) == turn["turn_id"])
    _require(workspace_path(context["cwd"]) == workspace_path(row["cwd"]))
    # Codex stores scalar approval policies as plain strings and granular
    # settings as serialized JSON. Cross-check both against the active turn.
    stored = row["approval_mode"]
    if isinstance(context["approval_policy"], dict):
        stored = json.loads(stored)
    _require(context["approval_policy"] == stored)
    _require(context["permission_profile"] == json.loads(row["sandbox_policy"]))
    return context


def _approval(policy):
    """Normalize only the defaults specified by the pinned SDK."""
    if isinstance(policy, str):
        _require(policy in ("never", "on-request", "untrusted"))
        return policy
    _require(policy.keys() == {"granular"})
    flags = policy["granular"]
    required = {"sandbox_approval", "rules", "mcp_elicitations"}
    optional = {"request_permissions", "skill_approval"}
    _require(required <= flags.keys() <= required | optional)
    _require(all(type(flag) is bool for flag in flags.values()))
    return {"granular": dict.fromkeys(optional, False) | flags}


def _sandbox(policy):
    mode = policy["type"]
    if mode == "danger-full-access":
        _require(len(policy) == 1)
        return {"type": "dangerFullAccess"}
    fields = {"type", "network_access"}
    network = policy.get("network_access", False)
    _require(type(network) is bool)
    if mode == "read-only":
        _require(policy.keys() <= fields)
        return {"type": "readOnly", "networkAccess": network}
    _require(mode == "workspace-write" and
             policy.keys() <= fields | {"writable_roots", "exclude_slash_tmp", "exclude_tmpdir_env_var"})
    roots = policy.get("writable_roots", [])
    _require(isinstance(roots, list) and all(workspace_path(p).is_absolute() for p in roots))
    tmpdir = policy.get("exclude_tmpdir_env_var", False)
    slash = policy.get("exclude_slash_tmp", False)
    _require(type(tmpdir) is bool and type(slash) is bool)
    return {"type": "workspaceWrite", "networkAccess": network,
            "writableRoots": [str(workspace_path(p)) for p in roots],
            "excludeSlashTmp": slash, "excludeTmpdirEnvVar": tmpdir}


def _check_profile(profile, sandbox, cwd):
    """Reject finer-grained restrictions that the legacy sandbox projection would lose."""
    if sandbox["type"] == "dangerFullAccess":
        _require(profile == {"type": "disabled"})
        return
    fs = profile["file_system"]
    network = "enabled" if sandbox["networkAccess"] else "restricted"
    _require(profile == {"type": "managed", "file_system": fs, "network": network})
    _require(fs.keys() == {"type", "entries"} and fs["type"] == "restricted")
    writes = set()
    reads = set()
    for entry in fs["entries"]:
        path = entry["path"]
        _require(entry.keys() <= {"path", "access", "missing_path_behavior"})
        if "missing_path_behavior" in entry:
            _require(entry["access"] == "read" and entry["missing_path_behavior"] == "skip")
        if path["type"] == "special":
            _require(path.keys() == {"type", "value"})
            value = path["value"]
            _require(value.keys() <= {"kind", "subpath"})
            key = (value["kind"], value.get("subpath"))
        else:
            _require(path.keys() == {"type", "path"} and path["type"] == "path")
            value = path["path"]
            _require(workspace_path(value).is_absolute())
            key = ("path", workspace_path(value))
        _require(entry["access"] in ("read", "write"))
        (reads if entry["access"] == "read" else writes).add(key)
    _require(("root", None) in reads)
    if sandbox["type"] == "readOnly":
        _require(not writes)
        return
    # Built-in workspace protections are materialized for each writable root.
    metadata = (".git", ".agents", ".codex", ".aws")
    roots = {cwd, *(workspace_path(p) for p in sandbox["writableRoots"])}
    allowed = {("root", None)} | {("path", root / name) for root in roots for name in metadata}
    _require(reads <= allowed)
    expected = {("path", root) for root in roots}
    if not sandbox["excludeSlashTmp"]:
        expected.add(("slash_tmp", None))
    if not sandbox["excludeTmpdirEnvVar"]:
        expected.add(("tmpdir", None))
    _require(writes == expected)


def resolve(home: Path, thread: str) -> dict:
    """Caller supplies the verified team root from the host and registry, never tool arguments."""
    try:
        context = _active_context(Path(home), thread)
        cwd = workspace_path(context["cwd"])
        _require(cwd.is_absolute() and cwd.is_dir())
        approval = _approval(context["approval_policy"])
        reviewer = context["approvals_reviewer"]
        # App Server accepts the old name but reports the canonical one.
        if reviewer == "guardian_subagent":
            reviewer = "auto_review"
        _require(reviewer in ("user", "auto_review"))
        sandbox = _sandbox(context["sandbox_policy"])
        _check_profile(context["permission_profile"], sandbox, cwd)
        return {"cwd": str(cwd), "sandbox": context["sandbox_policy"]["type"],
                "sandboxPolicy": sandbox, "approvalPolicy": approval, "approvalsReviewer": reviewer}
    except (ValueError, KeyError, AttributeError, TypeError, OSError, RuntimeError,
            OverflowError, sqlite3.Error) as exc:
        raise ValueError("Cannot verify this Coordinator's active sandbox and approval policy. "
                         "Use a Native Worker.") from exc
