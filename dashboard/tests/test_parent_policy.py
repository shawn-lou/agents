"""Local thread metadata fixtures for Session permission inheritance."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
from parent_policy import resolve


def special(kind, access):
    return {"path": {"type": "special", "value": {"kind": kind}}, "access": access}


def literal(path, access):
    return {"path": {"type": "path", "path": str(path)}, "access": access}


class ParentPolicyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.cwd = self.home / "workspace"
        self.cwd.mkdir()
        self.thread, self.turn = str(uuid4()), str(uuid4())
        self.path = self.home / "sessions" / f"rollout-test-{self.thread}.jsonl"
        self.path.parent.mkdir()
        self.entries = [special("root", "read"), literal(self.cwd, "write"),
                        special("tmpdir", "write"), special("slash_tmp", "write")]
        for name in (".git", ".agents", ".codex", ".aws"):
            self.entries.append(dict(literal(self.cwd / name, "read"), missing_path_behavior="skip"))
        self.profile = {"type": "managed", "network": "restricted",
                        "file_system": {"type": "restricted", "entries": self.entries}}
        self.context = dict(turn_id=self.turn, root_turn_id=self.turn, cwd=str(self.cwd),
                            permission_profile=self.profile, approval_policy="on-request",
                            approvals_reviewer="auto_review", sandbox_policy={"type": "workspace-write"})

    def persist(self, *, child=False, status="inProgress", approval=None):
        prefix = b"{}\n"
        events = [
            {"type": "event_msg", "payload": {"type": "task_started", "turn_id": self.turn}},
            {"type": "world_state", "payload": {}},
            {"type": "turn_context", "payload": self.context},
        ]
        self.path.write_bytes(prefix + b"".join(json.dumps(r).encode() + b"\n" for r in events))
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db, db:
            db.execute("CREATE TABLE threads(id, rollout_path, cwd, archived, agent_path, sandbox_policy, approval_mode)")
            db.execute("CREATE TABLE thread_spawn_edges(child_thread_id)")
            db.execute("INSERT INTO threads VALUES(?,?,?,0,NULL,?,?)",
                       (self.thread, str(self.path), str(self.cwd), json.dumps(self.context["permission_profile"]),
                        approval or self.context["approval_policy"]))
            if child:
                db.execute("INSERT INTO thread_spawn_edges VALUES(?)", (self.thread,))
        with closing(sqlite3.connect(self.home / "thread_history_1.sqlite")) as db, db:
            db.execute("CREATE TABLE thread_turns(thread_id, turn_id, status, completed_at, rollout_byte_offset, rollout_ordinal)")
            db.execute("INSERT INTO thread_turns VALUES(?,?,?,NULL,?,1)", (self.thread, self.turn, status, len(prefix)))

    def test_workspace_auto_review_is_inherited(self):
        self.persist()
        self.assertEqual(resolve(self.home, self.thread), {
            "cwd": str(self.cwd), "sandbox": "workspace-write",
            "sandboxPolicy": {"type": "workspaceWrite", "networkAccess": False, "writableRoots": [],
                              "excludeTmpdirEnvVar": False, "excludeSlashTmp": False},
            "approvalPolicy": "on-request", "approvalsReviewer": "auto_review"})

    def test_manual_reviewer_and_untrusted_policy(self):
        self.context.update(approvals_reviewer="user", approval_policy="untrusted")
        self.persist()
        policy = resolve(self.home, self.thread)
        self.assertEqual(policy["approvalsReviewer"], "user")
        self.assertEqual(policy["approvalPolicy"], "untrusted")

    def test_legacy_reviewer_is_normalized(self):
        self.context["approvals_reviewer"] = "guardian_subagent"
        self.persist()
        self.assertEqual(resolve(self.home, self.thread)["approvalsReviewer"], "auto_review")

    def test_granular_policy(self):
        flags = dict(sandbox_approval=True, rules=False, mcp_elicitations=True, request_permissions=True)
        self.context["approval_policy"] = {"granular": flags}
        self.persist(approval=json.dumps(self.context["approval_policy"]))
        self.assertEqual(resolve(self.home, self.thread)["approvalPolicy"],
                         {"granular": dict(flags, skill_approval=False)})

    def test_invalid_granular_policy(self):
        self.context["approval_policy"] = {"granular": dict(sandbox_approval=True, rules=1, mcp_elicitations=False)}
        self.rejected(approval=json.dumps(self.context["approval_policy"]))

    def test_unknown_reviewer(self):
        self.context["approvals_reviewer"] = "unsupported"
        self.rejected()

    def test_extra_root_network_and_temp_flags(self):
        extra = self.home / "extra"
        self.entries.remove(special("slash_tmp", "write"))
        self.entries.extend([literal(extra, "write"), literal(extra / ".git", "read")])
        self.profile["network"] = "enabled"
        self.context["sandbox_policy"].update(network_access=True, writable_roots=[str(extra)], exclude_slash_tmp=True)
        self.persist()
        self.assertEqual(resolve(self.home, self.thread)["sandboxPolicy"], {
            "type": "workspaceWrite", "networkAccess": True, "writableRoots": [str(extra)],
            "excludeTmpdirEnvVar": False, "excludeSlashTmp": True})

    def test_disabled_sandbox_preserves_never(self):
        self.context.update(permission_profile={"type": "disabled"}, approval_policy="never",
                            sandbox_policy={"type": "danger-full-access"})
        self.persist()
        policy = resolve(self.home, self.thread)
        self.assertEqual(policy["approvalPolicy"], "never")
        self.assertEqual(policy["sandboxPolicy"], {"type": "dangerFullAccess"})

    def test_read_only(self):
        self.entries[:] = [special("root", "read")]
        self.context["sandbox_policy"] = {"type": "read-only"}
        self.persist()
        self.assertEqual(resolve(self.home, self.thread)["sandboxPolicy"], {"type": "readOnly", "networkAccess": False})

    def rejected(self, **kwargs):
        self.persist(**kwargs)
        with self.assertRaisesRegex(ValueError, "Cannot verify"):
            resolve(self.home, self.thread)

    def test_child_is_not_root(self):
        self.rejected(child=True)

    def test_completed_turn_is_stale(self):
        self.rejected(status="completed")

    def test_wrong_turn(self):
        self.context["turn_id"] = str(uuid4())
        self.rejected()

    def test_approval_conflict(self):
        self.rejected(approval="never")

    def test_nonstandard_carveout(self):
        self.entries.append(literal(self.cwd / "sensitive", "read"))
        self.rejected()

    def test_deny_rule(self):
        self.entries.append(literal(self.cwd / "private", "deny"))
        self.rejected()

    def test_unverified_full_access(self):
        self.context["sandbox_policy"] = {"type": "danger-full-access"}
        self.rejected()
