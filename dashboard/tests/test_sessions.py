"""Exercise MCP session tools with a local registry and no SDK process."""

import os
from pathlib import Path
import sys
import tempfile
from threading import Event
import time
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
import orbit
import parent_policy
import session_sdk
import sessions
from session_sdk import Worker


def fixture_policy(cwd):
    return dict(cwd=str(cwd), sandbox="read-only", sandboxPolicy=dict(type="readOnly", networkAccess=False),
                approvalPolicy="on-request", approvalsReviewer="user")


class FakeWorker:
    def __init__(self, model=None, effort=None, allowed_efforts=None, policy=None):
        self.policy = policy or fixture_policy(os.environ["CODEX_HOME"])
        self.approvals = Mock(pending=False)
        self.observed_model = model or "host-default"
        self.observed_provider = "local-provider"
        self.observed_effort = effort
        self.allowed_efforts = allowed_efforts
        self.thread_id = None
        self.messages = []
        self.started = Event()
        self.release = Event()
        self.interrupted = False
        self.closed = Event()

    def prepare(self):
        self.interrupted = False

    def run(self, message):
        self.thread_id = self.thread_id or str(uuid4())
        self.messages.append(message)
        self.started.set()
        if not self.release.wait(5):
            raise TimeoutError("Fake worker was never released")
        status = "interrupted" if self.interrupted else "completed"
        return dict(status=status, turn=str(uuid4()), answer="" if self.interrupted else "Reply " + message)

    def interrupt(self):
        self.interrupted = True
        self.release.set()
        return True

    def close(self):
        self.closed.set()


class SessionCase(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.home = Path(home)
        self.enterContext(patch.dict(os.environ, CODEX_HOME=home))
        os.environ["ORBIT_SESSIONS"] = "1"
        os.environ.pop("ORBIT_SESSION_LIMIT", None)
        os.environ.pop("CODEX_THREAD_ID", None)
        self.enterContext(patch("shutil.which", return_value="codex"))
        self.enterContext(patch("session_sdk.sdk_installed", return_value=True))
        self.resolve = self.enterContext(patch.object(parent_policy, "resolve", return_value=fixture_policy(home)))
        self.worker = FakeWorker()
        self.factory = self.enterContext(patch("session_sdk.Worker", return_value=self.worker))
        self.addCleanup(sessions.close)
        self.addCleanup(self.worker.release.set)
        self.thread = str(uuid4())
        self.team = self.create_team()
        self.task = dict(team=self.team, id="audit", owner="/root/audit", title="Review", status="running")
        self.ok("task_set", **self.task)
        self.start = dict(team=self.team, task="audit", revision=1, message="first brief")

    def create_team(self):
        return self.ok("team_start")["team"]

    def call(self, name, **args):
        return orbit.dispatch("tools/call", {"name": "orbit_" + name, "arguments": args,
                                             "_meta": {"threadId": self.thread}})

    def ok(self, name, **args):
        result = self.call(name, **args)
        self.assertNotIn("isError", result)
        return result["structuredContent"]

    def reject(self, name, **args):
        self.assertTrue(self.call(name, **args)["isError"])

    def launch(self, task="audit", worker=None, team=None):
        team = team or self.team
        if task != "audit":
            self.ok("task_set", **dict(self.task, team=team, id=task, owner="/root/" + task))
        brief = self.start["message"] if task == "audit" else f"Review {task}"
        record = self.ok("session_start", **dict(self.start, team=team, task=task, message=brief))
        self.assertTrue((worker or self.worker).started.wait(3))
        return dict(team=team, session=record["session"])

    def wait_for(self, target, status):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            record = self.ok("session_read", **target)
            if record["status"] == status:
                return record
            time.sleep(0.01)
        self.fail(f"Expected {status}, got {record}")


class SessionTests(SessionCase):
    def test_session_tools_disclose_side_effects(self):
        for tool in sessions.tools():
            with self.subTest(name=tool["name"]):
                reading = tool["name"] == "orbit_session_list"
                self.assertEqual(tool["annotations"], dict(readOnlyHint=reading, openWorldHint=not reading,
                                                           destructiveHint=not reading))

    def test_missing_parent_policy_warns_on_list_but_permits_monitoring_and_stop(self):
        target = self.launch()
        self.resolve.side_effect = ValueError("No active turn")
        listing = self.ok("session_list", team=self.team)
        self.assertIn("Coordinator permissions", listing["runtime_issue"])
        self.assertEqual(listing["sessions"][0]["session"], target["session"])
        self.assertEqual(self.ok("session_read", **target)["status"], "running")
        self.assertTrue(self.ok("session_stop", **target)["requested"])
        self.wait_for(target, "interrupted")

    def test_approval_requires_live_assignment_correct_team_and_unchanged_permissions(self):
        target = self.launch()
        params = dict(name="orbit_session_read", arguments=target, _meta=dict(threadId=self.thread))
        approvals = self.worker.approvals
        self.assertIsNone(sessions.active_approvals(params, self.home))
        approvals.pending = True
        self.assertIs(sessions.active_approvals(params, self.home), approvals)
        for change in (dict(_meta=dict(threadId=str(uuid4()))), dict(name="orbit_session_stop"),
                       dict(arguments=dict(target, team=self.ok("team_start")["team"])),
                       dict(arguments=dict(target, approved=True))):
            self.assertIsNone(sessions.active_approvals(dict(params, **change), self.home))
        approvals.cancel.assert_not_called()
        self.resolve.side_effect = ValueError("Unverifiable permissions")
        self.assertIsNone(sessions.active_approvals(params, self.home))
        approvals.cancel.assert_called_once()
        self.resolve.side_effect = None
        self.ok("task_set", **dict(self.task, revision=1, status="done"))
        self.assertIsNone(sessions.active_approvals(params, self.home))
        self.assertEqual(approvals.cancel.call_count, 2)

    def test_parent_policy_resolution_fails_closed_before_dispatch(self):
        self.resolve.side_effect = ValueError("PRIVATE-DIAGNOSTIC")
        result = self.call("session_start", **self.start)
        self.assertIn("Coordinator permissions", result["content"][0]["text"])
        self.assertNotIn("PRIVATE-DIAGNOSTIC", str(result))
        self.resolve.assert_called_once_with(self.home, self.thread)
        self.factory.assert_not_called()
        self.assertEqual(self.ok("session_list", team=self.team)["workers"], 0)

    def test_session_tools_require_explicit_opt_in(self):
        def tools():
            return {t["name"] for t in orbit.dispatch("tools/list", {})["tools"]}

        enabled = tools()
        self.assertEqual(len(enabled), 17)
        os.environ.pop("ORBIT_SESSIONS")
        self.assertEqual(len(tools()), 11)
        self.assertEqual(enabled - tools(), {"orbit_session_" + op for op in
                                           ("start", "read", "list", "send", "stop", "relay")})
        for value in ("0", "true", "2", ""):
            os.environ["ORBIT_SESSIONS"] = value
            with self.assertRaises(ValueError):
                self.call("session_start", **self.start)
        self.factory.assert_not_called()

    def test_busy_retry_continuation_and_task_independence(self):
        target = self.launch()
        self.assertEqual(self.ok("session_read", **target)["status"], "running")
        self.assertEqual(self.ok("session_start", **self.start)["session"], target["session"])
        self.reject("session_start", **dict(self.start, message="changed brief"))
        self.worker.release.set()
        first = self.wait_for(target, "completed")
        self.assertEqual(first["answer"], "Reply first brief")
        self.ok("session_send", **target, message="follow-up")
        second = self.wait_for(target, "completed")
        self.assertEqual(second["answer"], "Reply follow-up")
        self.assertEqual(second["thread"], first["thread"])
        self.assertNotEqual(second["turn"], first["turn"])
        self.assertEqual(self.worker.messages, ["first brief", "follow-up"])
        self.factory.assert_called_once()
        listed = self.ok("session_list", team=self.team)["sessions"]
        self.assertEqual([r["session"] for r in listed], [target["session"]])
        self.assertNotIn("follow-up", str(listed))
        task = self.ok("team_read", team=self.team)["tasks"][0]
        self.assertEqual((task["status"], task["revision"]), ("running", 1))
        self.assertNotIn("first brief", str(task))
        self.assertFalse(self.worker.closed.is_set())
        sessions.close()
        self.assertTrue(self.worker.closed.wait(3))
        self.assertEqual(self.ok("session_list", team=self.team)["sessions"], [])

    def test_missing_sdk_is_reported_without_launching_a_turn(self):
        worker = Worker()
        self.factory.return_value = worker
        with patch("session_sdk.sdk_installed", return_value=False), patch.object(worker, "run") as run:
            issue = self.ok("session_list", team=self.team)["runtime_issue"]
            self.assertIn("openai-codex==", issue)
            result = self.call("session_start", **self.start)
            self.assertTrue(result["isError"])
            self.assertIn(issue, result["content"][0]["text"])
            run.assert_not_called()
            self.assertEqual(self.ok("session_list", team=self.team)["sessions"], [])

    def test_invalid_limit_blocks_launch(self):
        with patch.dict(os.environ, ORBIT_SESSION_LIMIT="-1"):
            self.assertIn("ORBIT_SESSION_LIMIT", self.ok("session_list", team=self.team)["runtime_issue"])
            self.reject("session_start", **self.start)
            self.factory.assert_not_called()

    def test_parallel_limit_is_shared_across_teams_and_stop_frees_one_slot(self):
        os.environ["ORBIT_SESSION_LIMIT"] = "3"
        second, third, fourth = FakeWorker(), FakeWorker(), FakeWorker()
        self.factory.side_effect = [self.worker, second, third, fourth]
        first = self.launch()
        peer = self.launch("peer", second)
        other = self.ok("team_start")["team"]
        self.launch("third", third, other)
        listing = self.ok("session_list", team=self.team)
        self.assertEqual((listing["active"], listing["limit"]), (3, 3))
        self.assertIsNone(listing["runtime_issue"])
        self.assertEqual(len(listing["sessions"]), 2)
        self.ok("task_set", **dict(self.task, id="next"))
        self.reject("session_start", **dict(self.start, task="next"))
        self.assertEqual(self.ok("session_start", **self.start)["session"], first["session"])
        self.ok("session_stop", **first)
        self.wait_for(first, "interrupted")
        self.assertEqual(self.ok("session_read", **peer)["status"], "running")
        self.assertFalse(second.interrupted or third.interrupted)
        self.ok("session_start", **dict(self.start, task="next"))
        self.assertTrue(fourth.started.wait(3))

    def test_parallel_workers_have_no_implicit_ceiling_or_brief_size_limit(self):
        workers = [self.worker, FakeWorker(), FakeWorker(), FakeWorker()]
        self.factory.side_effect = workers
        self.start["message"] = "a" * 32001
        first = self.launch()
        for index, worker in enumerate(workers[1:]):
            self.launch("task" + str(index), worker)
        listing = self.ok("session_list", team=self.team)
        self.assertIsNone(listing["limit"])
        self.assertEqual(listing["active"], 4)
        self.assertEqual(self.worker.messages, [self.start["message"]])
        self.worker.release.set()
        self.wait_for(first, "completed")
        self.ok("session_send", **first, message="b" * 32001)
        self.assertEqual(self.wait_for(first, "completed")["answer"], "Reply " + "b" * 32001)

    def test_relay_binds_both_turns_and_allows_new_requests_for_same_evidence(self):
        second, third = FakeWorker(), FakeWorker()
        self.factory.side_effect = [self.worker, second, third]
        source = self.launch()
        target = self.launch("editor", second)
        other = self.launch("outsider", third, self.ok("team_start")["team"])
        for worker in (self.worker, second, third):
            worker.release.set()
        a, b, c = [self.wait_for(handle, "completed") for handle in (source, target, other)]
        relay = dict(target, source=a["session"], source_turn=a["turn"], target_turn=b["turn"],
                     message="Review the evidence")
        for change in (dict(source_turn=str(uuid4())), dict(target_turn=str(uuid4())),
                       dict(source=b["session"], source_turn=b["turn"]),
                       dict(source=c["session"], source_turn=c["turn"])):
            self.reject("session_relay", **dict(relay, **change))
        self.ok("session_relay", **relay)
        receipt = self.wait_for(target, "completed")
        self.assertEqual(receipt["relay"], dict(source=a["session"], task="audit",
                                               source_turn=a["turn"], target_turn=b["turn"]))
        self.assertIn(a["answer"], second.messages[-1])
        self.assertNotIn(b["answer"], second.messages[-1])
        self.assertNotIn(c["answer"], second.messages[-1])
        self.assertIn(relay["message"], second.messages[-1])
        self.reject("session_relay", **relay)
        self.ok("session_relay", **dict(relay, target_turn=receipt["turn"], message="x" * 32001))
        receipt = self.wait_for(target, "completed")
        self.assertIn("x" * 32001, second.messages[-1])
        self.ok("session_send", **source, message="More details")
        updated = self.wait_for(source, "completed")
        self.ok("task_set", **self.task, revision=1, scope="Changed")
        self.reject("session_relay", **dict(relay, source_turn=updated["turn"], target_turn=receipt["turn"]))
        self.assertEqual(len(second.messages), 3)

    def test_startup_error_does_not_return_private_diagnostics(self):
        with patch.object(self.worker, "run", side_effect=RuntimeError("PRIVATE-DIAGNOSTIC")):
            record = self.ok("session_start", **self.start)
            target = dict(team=self.team, session=record["session"])
            failed = self.wait_for(target, "failed")
            self.assertTrue(failed["error"])
            self.assertNotIn("PRIVATE-DIAGNOSTIC", str(failed))
            self.assertTrue(self.worker.closed.wait(3))
            self.reject("session_send", **target, message="retry")

    def test_launch_and_continuation_require_current_running_assignment(self):
        self.reject("session_start", **dict(self.start, revision=2))
        self.reject("session_start", **dict(self.start, task="missing"))
        self.factory.assert_not_called()
        target = self.launch()
        self.worker.release.set()
        completed = self.wait_for(target, "completed")
        self.assertFalse(completed["stale"])
        self.assertFalse(self.worker.closed.is_set())
        self.ok("task_set", **self.task, revision=1, scope="Updated")
        self.assertTrue(self.worker.closed.wait(3))
        self.assertEqual(self.ok("session_read", **target), dict(completed, stale=True))
        self.reject("session_send", **target, message="stale")
        self.ok("task_set", **dict(self.task, revision=2, status="done"))
        self.reject("session_start", **dict(self.start, revision=3))
        self.assertEqual(self.worker.messages, ["first brief"])

    def test_thread_team_isolation_and_interrupt_cleanup(self):
        target = self.launch()
        other = self.ok("team_start")["team"]
        self.assertEqual(self.ok("session_list", team=other)["sessions"], [])
        self.reject("session_read", **dict(target, team=other))
        with patch.object(self, "thread", str(uuid4())):
            self.reject("session_read", **target)
            self.reject("session_stop", **target)
        self.assertFalse(self.worker.interrupted)
        self.assertTrue(self.ok("session_stop", **target)["requested"])
        interrupted = self.wait_for(target, "interrupted")
        self.assertTrue(self.worker.closed.wait(3))
        self.assertEqual(self.ok("session_read", **target), interrupted)

    def test_shutdown_interrupts_a_stalled_turn(self):
        self.launch()
        sessions.close()
        self.assertTrue(self.worker.interrupted)
        self.assertTrue(self.worker.closed.wait(3))


class CoordinatorSessionTests(SessionCase):
    """Use the real Coordinator store, Session admission and MCP dispatcher."""

    def create_team(self):
        self.enterContext(patch.object(orbit, "panel_scope", return_value={"thread": self.thread}))
        row = self.ok("coordinator", action="init", request_id="review")
        self.activation = row["activation"]
        self.revision = row["revision"]
        self.apply("confirm")
        self.created = []

        def spawn(*args, **kwargs):
            worker = FakeWorker(*args, **kwargs)
            self.created.append(worker)
            return worker

        self.factory.side_effect = spawn
        return self.ok("team_start", activation=self.activation)["team"]

    def apply(self, action="turn"):
        return self.ok("coordinator", action=action, activation=self.activation, revision=self.revision)

    def configure(self, *, apply=True, **settings):
        row = self.ok("coordinator", action="save", activation=self.activation, revision=self.revision,
                      settings=dict(version=1, **settings))
        self.revision = row["revision"]
        if apply:
            self.apply()

    def assignment(self, name):
        self.ok("task_set", **dict(self.task, id=name, owner="/root/" + name))
        return dict(self.start, task=name, message="Review " + name)

    def begin(self, args):
        record = self.ok("session_start", **args)
        worker = self.created[-1]
        self.assertTrue(worker.started.wait(3))
        return dict(team=self.team, session=record["session"]), worker

    def finish(self, target, worker):
        worker.release.set()
        return self.wait_for(target, "completed")

    def test_host_defaults_and_observed_rerouting_respect_only_explicit_restrictions(self):
        target, worker = self.begin(self.start)
        self.assertIsNone(self.factory.call_args.kwargs["model"])
        self.assertIsNone(self.factory.call_args.kwargs["effort"])
        worker.observed_model = "rerouted-model"
        first = self.finish(target, worker)
        self.assertIsNone(first["model"])
        self.assertEqual(first["observed_model"], "rerouted-model")
        self.assertEqual(first["observed_provider"], "local-provider")
        self.ok("session_send", **target, message="more")
        self.wait_for(target, "completed")
        explicit, other = self.begin(dict(self.assignment("explicit"), model="custom", effort="high"))
        self.assertEqual(self.finish(explicit, other)["model"], "custom")
        self.configure(models={"custom": {}})
        self.reject("session_send", **target, message="now excluded")

    def test_running_turn_queues_followups_in_order_without_consuming_parallel_slots(self):
        os.environ["ORBIT_SESSION_LIMIT"] = "1"
        self.configure(limits=dict(parallel_workers=1), advanced=dict(max_followups=2))
        target, worker = self.begin(self.start)
        for i, text in enumerate(("next", "last"), 1):
            reply = self.ok("session_send", **target, message=text)
            self.assertEqual((reply["queued"], reply["followups"]), (i, 0))
        self.reject("session_send", **target, message="over budget")
        self.assertEqual(worker.messages, ["first brief"])
        final = self.finish(target, worker)
        self.assertEqual((final["followups"], final["queued"], final["unstarted"]), (2, 0, 0))
        self.assertEqual(worker.messages, ["first brief", "next", "last"])
        self.assertEqual(final["answer"], "Reply last")

    def test_queue_rechecks_permissions_before_sending(self):
        target, worker = self.begin(self.start)
        self.ok("session_send", **target, message="changed policy")
        self.resolve.return_value = dict(self.resolve.return_value, approvalPolicy="never")
        final = self.finish(target, worker)
        self.assertEqual(worker.messages, ["first brief"])
        self.assertEqual((final["queued"], final["unstarted"], final["followups"]), (0, 1, 0))
        self.assertIn("permissions changed", final["queue_error"])

    def test_queue_cleared_on_stop(self):
        target, worker = self.begin(self.start)
        self.ok("session_send", **target, message="must not run")
        self.ok("session_stop", **target)
        final = self.wait_for(target, "interrupted")
        self.assertEqual((final["queued"], final["unstarted"]), (0, 1))
        self.assertEqual(worker.messages, ["first brief"])

    def test_parent_policy_applies_to_start_and_cannot_be_overridden_or_reused_after_change(self):
        parent = dict(fixture_policy(self.home), sandbox="danger-full-access",
                      sandboxPolicy=dict(type="dangerFullAccess"), approvalPolicy="never")
        self.reject("session_start", **self.start, policy=parent)
        self.resolve.return_value = parent
        target, worker = self.begin(self.start)
        self.assertEqual(worker.policy, parent)
        first = self.finish(target, worker)
        source, peer = self.begin(self.assignment("peer"))
        sent = self.finish(source, peer)
        self.resolve.return_value = fixture_policy(self.home)
        self.reject("session_send", **target, message="stale")
        self.reject("session_relay", **target, source=sent["session"], source_turn=sent["turn"],
                    target_turn=first["turn"], message="stale")
        self.assertEqual(worker.messages, ["first brief"])
        self.assertEqual(self.ok("session_read", **target)["followups"], 0)

    def test_exact_pins_schema_and_stable_retry_after_preferences_change(self):
        models = dict(writer={"efforts": ["low"]}, judge={"efforts": ["high", "medium"]})
        self.configure(models=models, worker=dict(model="writer", effort="low"))
        for extra in (dict(model="unlisted"), dict(effort="auto"), dict(model="judge", effort="low"),
                      dict(reasoning="high"), dict(effort=True)):
            with self.subTest(extra=extra):
                self.reject("session_start", **dict(self.start, **extra))
        self.reject("session_start", team=self.team, task="audit", revision=1)
        self.factory.assert_not_called()
        args = dict(self.start, model="judge", effort="high")
        target, worker = self.begin(args)
        self.assertEqual(set(worker.allowed_efforts), {"high", "medium"})
        self.assertEqual((worker.observed_model, worker.observed_effort), ("judge", "high"))
        self.configure(models=models, worker=dict(model="judge", effort="medium"))
        self.assertEqual(self.ok("session_start", **args)["session"], target["session"])
        self.reject("session_start", **dict(args, effort="medium"))
        self.reject("session_start", **dict(args, message="new instructions"))
        self.reject("session_send", **target, message="change", model="writer")
        first = self.finish(target, worker)
        self.assertEqual((first["observed_model"], first["observed_effort"]), ("judge", "high"))
        self.factory.assert_called_once()

    def test_pending_edit_applies_only_on_turn_and_never_hot_swaps_active_workers(self):
        models = dict(one={"efforts": ["low"]}, two={"efforts": ["high"]})
        self.configure(models=models, worker=dict(model="one", effort="low"))
        first, one = self.begin(self.start)
        self.configure(apply=False, models={"two": models["two"]}, worker=dict(model="two", effort="high"))
        second, same = self.begin(self.assignment("before"))
        self.assertEqual(same.observed_model, "one")
        self.reject("coordinator", action="turn", activation=self.activation, revision=self.revision - 1)
        self.apply()
        self.assertEqual(self.ok("session_read", **first)["status"], "running")
        self.assertFalse(one.interrupted or same.interrupted)
        self.assertEqual(self.ok("session_start", **self.start)["session"], first["session"])
        self.assertEqual(self.finish(first, one)["observed_model"], "one")
        self.reject("session_send", **first, message="excluded")
        self.ok("session_stop", **second)
        self.wait_for(second, "interrupted")
        third, new = self.begin(self.assignment("after"))
        record = self.finish(third, new)
        self.assertEqual((record["observed_model"], record["observed_effort"]), ("two", "high"))
        self.assertEqual(one.messages, ["first brief"])

    def test_team_limits_count_starts_and_continuations_then_survive_process_loss(self):
        for limits in ({"workers": 0}, {"parallel_workers": 0}, {"runtimes": ["native"]}):
            self.configure(limits=limits)
            self.reject("session_start", **self.start)
        self.factory.assert_not_called()
        self.configure(limits=dict(workers=2, parallel_workers=1))
        first, worker = self.begin(self.start)
        other = self.assignment("other")
        self.reject("session_start", **other)
        self.finish(first, worker)
        second, peer = self.begin(other)
        self.reject("session_send", **first, message="too soon")
        self.finish(second, peer)
        self.ok("session_send", **first, message="follow up")
        self.assertEqual(self.wait_for(first, "completed")["followups"], 1)
        third = self.assignment("third")
        self.reject("session_start", **third)
        sessions.close()
        self.reject("session_start", **self.start)
        self.reject("session_send", **first, message="replay")
        self.reject("session_start", **third)
        listing = self.ok("session_list", team=self.team)
        self.assertEqual(listing["workers"], 2)
        self.assertNotIn("first brief", str(listing))
        self.assertEqual(self.factory.call_count, 2)
        self.configure(limits=dict(workers=3))
        self.finish(*self.begin(third))
        self.assertEqual(self.ok("session_list", team=self.team)["workers"], 3)

    def test_relay_charges_only_target_and_preserves_its_bound_pair(self):
        models = dict(one={"efforts": ["low"]}, two={"efforts": ["high"]})
        self.configure(models=models)
        source, a = self.begin(dict(self.start, model="one", effort="low"))
        target, b = self.begin(dict(self.assignment("review"), model="two", effort="high"))
        sent, received = self.finish(source, a), self.finish(target, b)
        relay = dict(target, source=sent["session"], source_turn=sent["turn"],
                     target_turn=received["turn"], message="Check findings")
        for rule in (dict(relay="off"), dict(relay="excerpts"), dict(max_followups=0)):
            self.configure(models=models, advanced=rule)
            self.reject("session_relay", **relay)
        self.reject("session_send", **source, message="denied")
        self.configure(models=models, advanced=dict(max_followups=1))
        self.ok("session_relay", **relay)
        record = self.wait_for(target, "completed")
        self.assertEqual((record["observed_model"], record["observed_effort"]), ("two", "high"))
        self.assertEqual(record["followups"], 1)
        self.assertEqual(self.ok("session_read", **source)["followups"], 0)
        self.reject("session_send", **target, message="over budget")
        self.ok("session_send", **source, message="allowed")
        self.assertEqual(self.wait_for(source, "completed")["followups"], 1)
        self.assertEqual(len(b.messages), 2)

    def test_terminal_failure_releases_slot_but_not_worker_or_followup_budget(self):
        self.configure(limits=dict(workers=2, parallel_workers=1))
        target, worker = self.begin(self.start)
        self.finish(target, worker)
        worker.dispatched = worker.terminal = True
        with patch.object(worker, "run", side_effect=session_sdk.WorkerError("Failed terminal turn")):
            self.ok("session_send", **target, message="verify")
            failed = self.wait_for(target, "failed")
        self.assertEqual(failed["followups"], 1)
        listing = self.ok("session_list", team=self.team)
        self.assertEqual((listing["active"], listing["team_active"], listing["workers"]), (0, 0, 1))
        self.finish(*self.begin(self.assignment("replacement")))
        self.reject("session_start", **self.assignment("excess"))

    def test_preflight_failure_releases_budget_but_uncertain_followup_keeps_it(self):
        self.configure(limits=dict(workers=1, parallel_workers=1))
        with patch.object(FakeWorker, "run", side_effect=session_sdk.WorkerError("Preflight failed")), \
                patch.object(FakeWorker, "dispatched", False, create=True):
            receipt = self.ok("session_start", **self.start)
            self.wait_for(dict(team=self.team, session=receipt["session"]), "failed")
        self.assertEqual(self.ok("session_list", team=self.team)["workers"], 0)
        target, worker = self.begin(self.assignment("replacement"))
        self.finish(target, worker)
        worker.dispatched, worker.terminal = True, False
        with patch.object(worker, "run", side_effect=TimeoutError("lost connection")):
            self.ok("session_send", **target, message="verify")
            self.assertEqual(self.wait_for(target, "unknown")["followups"], 1)
        sessions.close()
        saved = self.ok("session_read", **target)
        self.assertEqual((saved["available"], saved["status"], saved["followups"]), (False, "unknown", 1))
        self.configure(limits=dict(workers=3, parallel_workers=1))
        self.reject("session_start", **self.assignment("excess"))
