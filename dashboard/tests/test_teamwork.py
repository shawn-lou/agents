"""Exercise isolated local team transactions with separate connections."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
import coordinators
import teamwork


class TeamworkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.thread = str(uuid4())
        env = patch.dict(os.environ, CODEX_THREAD_ID=self.thread)
        env.start()
        self.addCleanup(env.stop)

    def call(self, name, **args):
        return teamwork.call({"name": "orbit_" + name, "arguments": args}, self.home)

    def ok(self, name, **args):
        result = self.call(name, **args)
        self.assertNotIn("isError", result)
        return result["structuredContent"]

    def reject(self, name, **args):
        self.assertTrue(self.call(name, **args)["isError"])

    def start(self):
        return self.ok("team_start")["team"]

    def test_team_binding_requires_current_confirmation_and_recovers_exact_team(self):
        def command(action, **args):
            return coordinators.command(self.home, self.thread, dict(action=action, **args))

        target = dict(activation=command("init", request_id="a")["activation"])
        self.reject("team_start")
        self.reject("team_start", **target)
        command("confirm", **target, revision=1)
        team = self.ok("team_start", **target)["team"]
        self.assertEqual(command("read")["team"], team)
        self.assertEqual(self.ok("team_read", team=team)["coordinator"]["activation"], target["activation"])
        self.assertNotIn(team, str(coordinators.panel(self.home, self.thread)))
        command("init", request_id="b")
        self.reject("team_start", **target)
        self.assertNotIn("team", command("read"))
        command("switch", **target)
        self.assertEqual(self.ok("team_start", **target)["team"], team)
        with patch.dict(os.environ, CODEX_THREAD_ID=str(uuid4())):
            self.reject("team_start", **target)

    def test_no_creation_before_explicit_start(self):
        self.reject("team_read", team=uuid4().hex)
        self.reject("team_start", thread=str(uuid4()))
        self.reject("team_start", thread="not-a-uuid")
        self.assertEqual(teamwork.preview(self.home, self.thread), [])
        self.assertFalse((self.home / "orbit").exists())
        del os.environ["CODEX_THREAD_ID"]
        self.assertIsNone(self.ok("team_start")["thread"])
        self.assertEqual(self.ok("team_start", thread=self.thread)["thread"], self.thread)
        if os.name == "posix":
            self.assertEqual(teamwork.database(self.home).stat().st_mode & 0o077, 0)

    def test_team_isolation_and_preview(self):
        team = self.start()
        task = self.ok("task_set", team=team, id="ui", title="Layout", status="running", owner="/root/ui")
        self.ok("decision_add", team=team, author="/root", text="Use compact rows.")
        self.ok("reserve", team=team, owner="/root/ui", path="ui")
        self.assertEqual(teamwork.preview(self.home, self.thread), [task["task"]])
        self.assertEqual(teamwork.preview(self.home, str(uuid4())), [])
        other = self.start()
        self.assertNotEqual(team, other)
        self.assertEqual(teamwork.preview(self.home, self.thread), [])
        self.assertEqual(self.ok("team_read", team=other),
                         dict(team=other, tasks=[], decisions=[], reservations=[]))
        self.ok("reserve", team=other, owner="/root/new", path="ui")
        self.assertEqual(len(self.ok("team_read", team=team)["decisions"]), 1)

    def test_preview_preserves_registration_order_after_an_update(self):
        team = self.start()
        task = dict(team=team, title="Check output", status="running", owner="/root")
        for key in ("z", "a", "m"):
            self.ok("task_set", id=key, **task)
        self.ok("task_set", id="z", revision=1, **dict(task, status="done"))
        preview = teamwork.preview(self.home, self.thread)
        self.assertEqual([entry["id"] for entry in preview], ["z", "a", "m"])
        self.assertEqual(preview[0]["status"], "done")

    def test_validation_and_dependency_graph(self):
        team = self.start()
        task = dict(team=team, id="api", title="Specify contract", status="pending", owner="/root/a")
        for invalid in (dict(owner="a"), dict(status="unknown"), dict(dependencies=["missing"]),
                        dict(dependencies=[{}]), dict(revision=True), dict(title=""), dict(message="omit")):
            self.reject("task_set", **{**task, **invalid})
        self.ok("task_set", **task)
        self.reject("task_set", **task)
        ui = dict(task, id="ui", title="Display results", dependencies=["api"], owner="/root/ui")
        self.ok("task_set", **ui)
        self.reject("task_set", **task, revision=1, dependencies=["ui"])
        self.reject("task_set", **dict(ui, status="running", revision=1))
        previous = self.ok("team_read", team=team)["tasks"][0]
        self.ok("task_set", team=team, **dict(previous, status="done"))
        del ui["dependencies"]
        result = self.ok("task_set", **dict(ui, status="running", revision=1))
        self.assertEqual(result["task"]["dependencies"], ["api"])
        self.reject("task_set", **task, revision=2)

    def test_consumed_prerequisite_cannot_change_until_consumer_reopens(self):
        for status in ("running", "done"):
            for change in (dict(title="Import API"), dict(scope="v2"), dict(dependencies=["spec"])):
                with self.subTest(status=status, change=change):
                    self.check_consumed_prerequisite(status, change)

    def check_consumed_prerequisite(self, status, change):
        team = self.start()

        def save(**fields):
            return self.ok("task_set", team=team, **fields)["task"]

        save(id="spec", owner="/root", title="Requirements", status="done")
        api = save(id="api", owner="/root/api", title="Export API", scope="v1", status="done")
        app = save(id="app", owner="/root/app", title="Export page", status=status, dependencies=["api"])
        rejected = self.call("task_set", team=team, **dict(api, **change))
        self.assertTrue(rejected.get("isError"), rejected)
        self.assertIn(api, self.ok("team_read", team=team)["tasks"])
        save(**dict(app, status="pending"))
        revised = save(**dict(api, **change, status="pending"))
        self.assertEqual(revised, dict(api, **change, status="pending", revision=2))

    def test_revision_and_reservation_races(self):
        team = self.start()
        task = dict(team=team, id="tests", status="pending", title="Run tests")
        self.ok("task_set", **task, owner="/root")
        owners = [f"/root/w{i}" for i in range(8)]
        with ThreadPoolExecutor(max_workers=8) as pool:
            updates = list(pool.map(lambda a: self.call("task_set", **task, owner=a, revision=1), owners))
            leases = list(pool.map(lambda a: self.call("reserve", team=team, owner=a, path="api"), owners))
        for replies in (updates, leases):
            self.assertEqual(sum("structuredContent" in r for r in replies), 1)
        self.assertEqual(self.ok("team_read", team=team)["tasks"][0]["revision"], 2)

    def test_reservation_boundaries_expiry_and_renewal(self):
        team = self.start()
        a = dict(team=team, owner="/root/a")
        b = dict(team=team, owner="/root/b")
        for path in ("../api", "a//b", "a/./b", "/tmp", "C:/tmp", "api/*", "a\\..\\b"):
            self.reject("reserve", **a, path=path)
        with patch.object(teamwork.time, "time", return_value=100):
            self.ok("reserve", **a, path="api/users", ttl=2)
            self.ok("reserve", **a, path="API/users/", ttl=4)
            self.reject("reserve", **b, path="api")
            self.reject("reserve", **b, path="api/users/test")
            self.reject("release", **b, path="api/users")
            self.ok("reserve", **b, path="api/users2")
            self.ok("release", **b, path="api/users2")
        with patch.object(teamwork.time, "time", return_value=103):
            self.reject("reserve", **b, path="api")
        with patch.object(teamwork.time, "time", return_value=104):
            self.assertEqual(self.ok("team_read", team=team)["reservations"], [])
            self.ok("reserve", **b, path="api")
