"""Exercise the live dashboard dispatcher offline. Direct invocation with --live spends model usage."""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from test_sessions import FakeWorker, fixture_policy
import orbit
import parent_policy
import session_sdk
import sessions

LIVE = False


class MeasuredWorker(FakeWorker):
    def run(self, message):
        self.release.set()
        reply = super().run(message)
        turns = len(self.messages)
        self.readings = (dict(input=100 * turns, output=10 * turns, cached=20, reasoning=2),
                         dict(used=110, limit=1000, estimate=True))
        return reply


class SessionDashboardTests(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = str(uuid4())
        self.native = str(uuid4())
        self.project = home / "project"
        (self.project / ".git").mkdir(parents=True)
        rollout = home / "sessions" / (self.native + ".jsonl")
        rollout.parent.mkdir()
        usage = dict(input_tokens=70, output_tokens=12, cached_input_tokens=20, reasoning_output_tokens=4)
        rollout.write_text(json.dumps(dict(type="event_msg", payload=dict(type="token_count",
                           info=dict(total_token_usage=usage)))) + "\n", encoding="utf-8")
        with closing(sqlite3.connect(home / "state_5.sqlite")) as db, db:
            db.execute("""CREATE TABLE threads(id, cwd, name, agent_role, agent_nickname, model,
                        reasoning_effort, created_at_ms, updated_at_ms, rollout_path, thread_source, archived)""")
            db.execute("CREATE TABLE thread_spawn_edges(parent_thread_id, child_thread_id)")
            db.execute("""INSERT INTO threads VALUES (?, ?, 'Smoke', NULL, NULL, NULL, NULL,
                        1, 1, NULL, 'user', 0)""", (self.root, str(self.project)))
            db.execute("""INSERT INTO threads VALUES (?, ?, NULL, 'Worker', NULL, 'fixture-model', 'low',
                        2, 2, ?, 'subagent', 0)""", (self.native, str(self.project), str(rollout)))
            db.execute("INSERT INTO thread_spawn_edges VALUES (?, ?)", (self.root, self.native))

        # Redirect the Orbit store only. The optional ephemeral SDK uses the normal CLI login.
        self.enterContext(patch.object(orbit, "codex_home", return_value=home))
        # Both variants use the same synthetic parent in a temporary read-only sandbox.
        self.enterContext(patch.object(parent_policy, "resolve", return_value=fixture_policy(self.project)))
        self.enterContext(patch.dict(os.environ, ORBIT_LIBRARY=str(self.project)))
        os.environ.pop("CODEX_THREAD_ID", None)
        if not LIVE:
            os.environ["ORBIT_SESSIONS"] = "1"
            os.environ.pop("ORBIT_SESSION_LIMIT", None)
            self.enterContext(patch.object(session_sdk, "Worker", MeasuredWorker))
            self.enterContext(patch.object(session_sdk, "runtime_issue", return_value=None))
        self.enterContext(patch.object(sessions, "records", {}))
        self.addCleanup(sessions.close)
        init = self.call("coordinator", action="init", request_id="smoke")
        self.call("coordinator", action="confirm", activation=init["activation"], revision=init["revision"])
        self.team = self.call("team_start", activation=init["activation"])["team"]
        self.private = ["SMOKE_BRIEF", "SMOKE_REPLY", "SMOKE_RELAY"]

    def call(self, name, **args):
        result = orbit.dispatch("tools/call", {"name": "orbit_" + name, "arguments": args,
                                               "_meta": {"threadId": self.root}})
        if result.get("isError"):
            self.fail(f"{name} failed: {result['content'][0]['text']}")
        return result if name == "get_dashboard" else result["structuredContent"]

    def completed(self, start):
        deadline = time.monotonic() + (180 if LIVE else 5)
        while time.monotonic() < deadline:
            row = self.call("session_read", team=self.team, session=start["session"])
            if row["status"] != "running":
                self.assertEqual(row["status"], "completed", row.get("error"))
                self.assertTrue(row["answer"])
                self.private.extend(row[key] for key in ("session", "turn", "thread", "answer"))
                return row
            time.sleep(0.1 if LIVE else 0.01)
        self.fail("Session turn timed out")

    def start(self, task):
        self.call("task_set", team=self.team, id=task, title=task, owner="/root/" + task, status="running")
        return self.completed(self.call("session_start", team=self.team, task=task, revision=1,
                                        message=f"SMOKE_BRIEF. Reply with only SMOKE_REPLY_{task}."))

    def test_session_dashboard(self):
        source = self.start("source")
        target = self.start("target")
        first = sessions.records[target["session"]].worker.readings[0]
        final = self.completed(self.call("session_relay", team=self.team, session=target["session"],
                                         source=source["session"], source_turn=source["turn"],
                                         target_turn=target["turn"], message="Reply only SMOKE_RELAY."))
        self.assertNotEqual(final["turn"], target["turn"])
        expected = {row["task"]: sessions.records[row["session"]].worker.readings for row in (source, final)}
        self.assertIsNotNone(first)
        self.assertGreater(expected["target"][0]["input"], first["input"])
        counts = self.check_dashboard(expected, available=True)
        sessions.close()
        self.assertEqual(counts, self.check_dashboard(expected, available=False))
        if LIVE:
            print(json.dumps(counts))

    def check_dashboard(self, expected, available):
        response = self.call("get_dashboard", project=str(self.project), thread=self.root)
        serialized = json.dumps(response)
        self.assertFalse(any(value in serialized for value in self.private), "Private Session data in dashboard")
        summary = response["structuredContent"]
        panel, = response["_meta"]["orbit"]["sessions"]
        self.assertEqual(summary["agents"], panel["agents"])
        self.assertEqual(summary["messages"], panel["messages"])
        self.assertEqual(len(panel["agents"]), 4)
        native, = [a for a in panel["agents"] if a["id"] == self.native]
        self.assertEqual((native["runtime"], native["model"]), ("native", "fixture-model"))
        self.assertEqual(native["usage"], dict(input=70, output=12, cached=20, reasoning=4))
        self.assertEqual(sum(a["usage"]["input"] + a["usage"]["output"]
                             for a in panel["agents"] if a["usage"]),
                         82 + sum(u["input"] + u["output"] for u, _ in expected.values()))
        agents = {a["taskId"]: a for a in panel["agents"] if a["runtime"] == "session"}
        self.assertEqual(agents.keys(), expected.keys())
        for task, agent in agents.items():
            self.assertEqual(agent["available"], available)
            self.assertEqual(agent["status"], "completed")
            self.assertEqual(agent["parentId"], self.root)
            self.assertEqual((agent["usage"], agent["context"]), expected[task])
            self.assertGreater(agent["usage"]["input"], 0)
            self.assertGreater(agent["usage"]["output"], 0)
        a, b = agents["source"]["id"], agents["target"]["id"]
        self.assertCountEqual([(m["from"], m["to"], m["kind"]) for m in panel["messages"]],
                              [(self.root, a, "Assignment"), (self.root, b, "Assignment"),
                               (a, self.root, "Result"), (b, self.root, "Result"),
                               (a, b, "Relay"), (b, self.root, "Result")])
        self.assertEqual({t["id"]: t["agentId"] for t in panel["tasks"]}, {"source": a, "target": b})
        return {"session_tokens": {task: agent["usage"] for task, agent in agents.items()},
                "synthetic_native_tokens": native["usage"]["input"] + native["usage"]["output"],
                "directed_messages": len(panel["messages"])}


if __name__ == "__main__":
    if "--live" in sys.argv:
        sys.argv.remove("--live")
        LIVE = True
    unittest.main()
