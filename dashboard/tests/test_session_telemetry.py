"""Offline checks for Session dashboard history, privacy and cumulative usage."""

from contextlib import closing
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as Data
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
import policy
import session_sdk
import sessions

if __package__:
    from . import test_sessions
else:
    import test_sessions


class TelemetryTests(test_sessions.SessionCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch("coordinators.for_team", return_value=policy.normalize({"version": 1})))

    def dashboard(self):
        return {item["task"]: item for item in sessions.dashboard(self.home, self.team)}

    def test_relay_history_and_usage_survive_restart_without_private_fields(self):
        peer = test_sessions.FakeWorker()
        self.factory.side_effect = [self.worker, peer]
        source = self.launch()
        target = self.launch("editor", peer)
        peer.readings = (dict(input=100, cached=23, output=17, reasoning=4), None)
        active = self.dashboard()
        self.assertEqual(active["editor"]["usage"]["cached"], 23)
        self.assertIsNone(active["audit"]["usage"])
        self.assertEqual(sessions.dashboard(self.home, "another-team"), [])
        self.worker.release.set()
        peer.release.set()
        a = self.wait_for(source, "completed")
        b = self.wait_for(target, "completed")
        self.ok("session_relay", **target, source=source["session"], source_turn=a["turn"],
                target_turn=b["turn"], message="private synthesis")
        self.wait_for(target, "completed")
        self.ok("session_send", **target, message="private followup")
        self.wait_for(target, "completed")
        self.ok("task_set", **dict(self.task, id="editor", owner="/root/other", revision=1, status="done"))
        live = self.dashboard()
        sessions.close()
        saved = self.dashboard()
        self.assertEqual(saved, {k: dict(v, available=False) for k, v in live.items()})
        editor = saved["editor"]
        self.assertEqual(editor["owner"], "/root/editor")
        self.assertEqual(editor["id"], active["editor"]["id"])
        self.assertEqual(editor["usage"], peer.readings[0])
        events = editor["events"]
        self.assertEqual([e["kind"] for e in events],
                         ["assignment", "result", "relay", "result", "followup", "result"])
        self.assertTrue(all(e["at"] > 10**12 for e in events))
        self.assertEqual(events[2]["source"], saved["audit"]["id"])
        with closing(sessions.writable(self.home)) as db:
            summaries = list(db.execute("SELECT summary FROM session_receipts"))
        for private in (a["thread"], b["thread"], a["turn"], b["turn"], source["session"], target["session"],
                        "first brief", "private synthesis", "private followup", "Reply "):
            self.assertNotIn(private, str(summaries) + str(saved))
        self.assertNotIn("events", self.ok("session_read", **target))

    def test_stop_and_failure_are_distinct(self):
        target = self.launch()
        self.ok("session_stop", **target)
        self.wait_for(target, "interrupted")
        with patch.object(self.worker, "run", side_effect=session_sdk.WorkerError("private error")):
            self.wait_for(self.launch("lost"), "unknown")
            self.worker.terminal = True
            failed = self.launch("retry")
            self.wait_for(failed, "failed")
        sessions.close()
        items = self.dashboard()
        self.assertEqual([e["kind"] for e in items["audit"]["events"]], ["assignment", "stop", "interrupted"])
        self.assertEqual(items["lost"]["events"][-1]["kind"], "unknown")
        self.assertEqual(items["retry"]["events"][-1]["kind"], "failed")
        self.assertNotIn("private error", str(items))

    def test_legacy_receipt_and_nested_allowlist(self):
        target = self.launch()
        self.worker.release.set()
        self.wait_for(target, "completed")
        legacy = sessions.records[target["session"]].summary()
        sessions.close()
        with closing(sessions.writable(self.home)) as db:
            for extra in ({}, dict(events=[dict(kind="result", at=123, message="private")],
                                   usage=dict(input=7, message="private"), answer="private")):
                db.execute("UPDATE session_receipts SET summary=?", (json.dumps(dict(legacy, **extra)),))
                db.commit()
                item = self.dashboard()["audit"]
                self.assertNotIn("private", str(item))
                self.assertIsNone(item["owner"])
                self.assertEqual(item["events"], [dict(kind="result", at=123)] if extra else [])


class StreamTests(unittest.TestCase):
    def test_only_latest_matching_thread_totals_count(self):
        def reading(value, thread="worker", turn="turn"):
            total = Data(input_tokens=value, cached_input_tokens=3, output_tokens=9, reasoning_output_tokens=2)
            usage = Data(total=total, last=Data(total_tokens=23), model_context_window=1024)
            return Data(method="thread/tokenUsage/updated",
                        payload=Data(thread_id=thread, turn_id=turn, token_usage=usage))

        worker = session_sdk.Worker()
        worker.thread_id = "worker"
        worker._cwd = Path(self.enterContext(tempfile.TemporaryDirectory()))
        result = Data(id="turn", status=Data(value="interrupted"))
        terminal = Data(method="turn/completed", payload=Data(thread_id="worker", turn=result))
        stream = [reading(20), reading(45), reading(999, thread="other"), reading(888, turn="other"),
                  reading(-1), reading("invalid"), Data(method="thread/tokenUsage/updated", payload=None), terminal]
        with patch.dict(sys.modules, {"openai_codex.generated.v2_all": Data(MessagePhase=None)}):
            worker._collect(Data(id="turn", stream=lambda: iter(stream)))
        self.assertEqual(worker.readings, (dict(input=45, output=9, cached=3, reasoning=2),
                                           dict(used=23, limit=1024, estimate=True)))
