"""Check the isolated pilot's acceptance rules without starting Codex."""

import json
import unittest

from dashboard.phase0 import pilot


class PilotTests(unittest.TestCase):
    def test_requires_read_only_policy_and_fresh_idle_thread(self):
        start = dict(sandbox={"type": "readOnly", "networkAccess": False},
                     approvalPolicy="never", approvalsReviewer="user", cwd="fixture",
                     thread={"status": {"type": "idle"}, "turns": []})
        pilot.check_policy(start, "fixture")
        for change in (
            {"sandbox": {"type": "readOnly", "networkAccess": True}},
            {"sandbox": {"type": "workspaceWrite", "networkAccess": False}},
            {"approvalPolicy": "on-request"}, {"approvalsReviewer": "auto_review"},
            {"cwd": "elsewhere"}, {"thread": {"status": {"type": "active"}}},
            {"thread": {"status": {"type": "idle"}, "turns": [{"id": "previous"}]}},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                pilot.check_policy(start | change, "fixture")

    def test_declines_approvals_and_rejects_unknown_requests(self):
        for action in ("commandExecution", "fileChange"):
            self.assertEqual(pilot.deny(f"item/{action}/requestApproval", {}), {"decision": "decline"})
        self.assertEqual(pilot.deny("item/permissions/requestApproval", {})["permissions"], {})
        with self.assertRaises(ValueError):
            pilot.deny("unknown", {})

    def test_requires_one_fixture_output_and_exact_integer_rows(self):
        output = {"type": "functionCallOutput", "name": "orbit_fixture"}
        items = [output, {"type": "reasoning"}, {"type": "agentMessage"}]
        finding = {"duplicate_rows": [1, 4], "record_id": "A", "destination": "west"}
        answer = json.dumps(finding)
        self.assertEqual(pilot.check_result(items, answer), finding)
        for invalid in (items[1:], [output, *items], [output | {"name": "other"}, *items[1:]],
                        [*items, {"type": "userMessage"}], [*items, {"type": "commandExecution"}]):
            with self.subTest(items=invalid), self.assertRaises(ValueError):
                pilot.check_result(invalid, answer)
        for rows in ([1, 3], [True, 4], [1.0, 4]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                pilot.check_result(items, json.dumps(finding | {"duplicate_rows": rows}))
