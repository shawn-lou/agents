"""Exercise live Dashboard joins without an SDK or a real Codex home."""

import json
from contextlib import redirect_stdout
import io
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
import orbit
import sessions
import teamwork
from projection import project_workers

ROOT, LEAD, OTHER = [str(UUID(int=i)) for i in range(1, 4)]


def conversation(root):
    return dict(id=root, agents=[dict(id=root, parentId=None)], log=[(1, root, "open")],
                messages=[], undirectedInteractions=0, tasks=[])


def receipt(task, **fields):
    return sessions.dashboard_item("a" * 32, task, dict(
        revision=1, model="requested", effort="high", followups=0, status="running", **fields), True)


class ProjectionTests(unittest.TestCase):
    def test_activity_and_relay_are_counted_once(self):
        session = conversation(ROOT)
        session["agents"].append(dict(id=LEAD, parentId=ROOT, agentPath="/root/lead"))
        owner = "/root/lead/review"
        session["tasks"] = [dict(id="review", owner=owner, revision=2, status="done")]
        source = receipt("review", owner=owner, observed_model="actual", observed_effort="medium",
                         usage=dict(input=20, output=6, cached=9, reasoning=3),
                         context=dict(used=10, limit=200), events=[
                             dict(at=3, kind="assignment"), dict(at=4, kind="result")])
        source["status"] = "completed"
        target = receipt("combine", owner="/root/combine", events=[
            dict(at=2, kind="assignment"), dict(at=5, kind="relay", source=source["id"]),
            dict(at=6, kind="followup"), dict(at=7, kind="stop"), dict(at=8, kind="interrupted")])
        target["status"] = "interrupted"
        for _ in range(2):
            project_workers(session, [target, source, source])
        _, _, combine, review = session["agents"]
        self.assertEqual((review["parentId"], review["agentPath"]), (LEAD, owner))
        self.assertEqual(session["tasks"][0]["agentId"], review["id"])
        self.assertEqual((review["model"], review["effort"]), ("actual", "medium"))
        self.assertEqual((review["requestedModel"], review["requestedEffort"]), ("requested", "high"))
        self.assertEqual(review["usage"], source["usage"])
        self.assertEqual(review["context"]["used"], 10)
        self.assertEqual([e[2] for e in session["log"]],
                         ["cancel", "stopRequest", "turn", "turn", "finished", "join", "join", "open"])
        edges = sorted(session["messages"], key=lambda m: m["at"])
        self.assertEqual([(e["from"], e["to"], e["kind"]) for e in edges], [
            (ROOT, combine["id"], "Assignment"), (LEAD, review["id"], "Assignment"),
            (review["id"], LEAD, "Result"), (review["id"], combine["id"], "Relay"),
            (ROOT, combine["id"], "Follow-up")])

    def test_no_invented_owners_or_cross_team_relay(self):
        session = conversation(ROOT)
        session["tasks"] = [dict(id="old", owner="/root/reused", revision=2, status="running")]
        old = receipt("old", owner="/root/original", events=[
            dict(kind="relay", at=2, source="session-" + "f" * 32)])
        project_workers(session, [old, receipt("legacy")])
        self.assertNotIn("agentId", session["tasks"][0])
        self.assertEqual(session["agents"][1]["agentPath"], "/root/original")
        self.assertEqual(session["agents"][1]["status"], "working")
        self.assertNotIn("agentPath", session["agents"][2])
        self.assertEqual(session["messages"], [])

    def test_latest_team_per_root_and_legacy_receipt(self):
        data = dict(sessions=[conversation(ROOT), conversation(OTHER)], focus=ROOT, partial=False, observed=10)
        with tempfile.TemporaryDirectory() as directory, patch.object(orbit, "codex_home", return_value=Path(directory)):
            with teamwork.writer(directory) as db:
                db.execute("CREATE TABLE session_receipts(team,task,session,summary,charged)")
                for root, team, task in [(ROOT, "a"*32, "retired"), (OTHER, "b"*32, "peer"), (ROOT, "c"*32, "latest")]:
                    db.execute("INSERT INTO teams VALUES (?,?)", (team, root))
                    teamwork.set_task(db, team, dict(id=task, owner="/root/review", title="Review", status="running"))
                    legacy = dict(revision=1, status="running", model="requested", effort="low", answer="PRIVATE")
                    db.execute("INSERT INTO session_receipts VALUES (?,?,?,?,1)",
                               (team, task, "PRIVATE-HANDLE", json.dumps(legacy)))
            with patch.object(orbit, "collect", return_value=data), patch.object(orbit, "coordinator_root", return_value=None):
                result = orbit.call_tool(dict(name="orbit_get_dashboard", arguments=dict(project=directory)))
            self.assertNotIn("PRIVATE", json.dumps(result))
            self.assertNotIn("c"*32, json.dumps(result))
            self.assertNotIn("retired", json.dumps(result))
            self.assertNotIn("peer", json.dumps(result["structuredContent"]))
            for session, task in zip(data["sessions"], ["latest", "peer"]):
                native, worker = session["agents"]
                self.assertEqual((native["runtime"], worker["runtime"]), ("native", "session"))
                self.assertEqual((worker["taskId"], worker["agentPath"]), (task, "/root/review"))
                self.assertEqual(worker["status"], "unknown")
                self.assertFalse(worker["available"])
                self.assertIsNone(worker["usage"])
                self.assertEqual(session["messages"], [])
                self.assertEqual(len(session["log"]), 1)

    def test_receipt_error_keeps_native_activity_and_tasks(self):
        session = conversation(ROOT)
        data = dict(sessions=[session], partial=False)
        tasks = [dict(id="review")]
        with patch.object(teamwork, "dashboard_teams", return_value={ROOT: ("team", tasks)}), \
                patch.object(sessions, "dashboard", side_effect=sqlite3.OperationalError):
            orbit.attach_tasks(data)
        self.assertTrue(data["partial"] and data["sessionsUnavailable"])
        self.assertEqual(session["tasks"], tasks)
        self.assertEqual(session["agents"][0]["id"], ROOT)

    def test_snapshot_does_not_read_private_team_data(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "private.html"
            data = dict(sessions=[conversation(ROOT)], projects=[], partial=False)
            with patch.object(sys, "argv", ["orbit", "--snapshot", str(snapshot)]), \
                    patch.object(orbit, "collect", return_value=data), redirect_stdout(io.StringIO()), \
                    patch.object(teamwork, "dashboard_teams") as teams, patch.object(sessions, "dashboard") as workers:
                orbit.main()
            teams.assert_not_called()
            workers.assert_not_called()
            self.assertTrue(snapshot.is_file())
