"""Run the Session adapter against in-memory SDK replies. No SDK install or network."""

import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as Data
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
import session_sdk as sdk


class SessionAdapterTests(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CODEX_HOME=home, ORBIT_SESSION_PERSIST="0"))
        self.enterContext(patch("shutil.which", return_value="codex"))
        self.client = MagicMock()
        self.client.__enter__.return_value = self.client
        self.client.thread_start.side_effect = self.thread_start
        self.thread = MagicMock()
        self.thread.read.return_value.thread = Data(id="worker", status=Data(root=Data(type="idle")),
                                                    model="review", model_provider="openai", reasoning_effort="high")
        self.client_factory = MagicMock(return_value=self.client)
        package = Data(__version__=sdk.SDK_VERSION, CodexConfig=Data, Thread=lambda *_: self.thread,
                       ExternalMessage=Data)
        self.enterContext(patch.dict(sys.modules, {
            "openai_codex": package,
            "openai_codex.client": Data(CodexClient=self.client_factory),
        }))
        self.provider = "openai"
        self.observed = "high"
        self.policy = dict(cwd=home, sandbox="read-only", sandboxPolicy=dict(type="readOnly", networkAccess=False),
                           approvalPolicy="on-request", approvalsReviewer="user")
        self.response_overrides = {}
        self.worker = sdk.Worker(model="review", effort="high", allowed_efforts=["low", "high"], policy=self.policy)
        self.addCleanup(self.worker.close)

    def thread_start(self, params):
        response = dict(cwd=params["cwd"], sandbox=self.policy["sandboxPolicy"],
                        approvalPolicy=params["approvalPolicy"], approvalsReviewer=params["approvalsReviewer"],
                        reasoningEffort=self.observed,
                        modelProvider=self.provider, model="review")
        response.update(self.response_overrides)
        return Data(model_dump=lambda **kw: response, model="review", model_provider=self.provider,
                    reasoning_effort=self.observed, instruction_sources=["AGENTS.md"],
                    thread=Data(id="worker", ephemeral=params["ephemeral"], turns=[]))

    def test_custom_provider_uses_host_features_without_catalog_or_server_checks(self):
        self.provider = "local"
        self.worker._open()
        self.client.request.assert_not_called()
        params = self.client.thread_start.call_args.args[0]
        self.assertNotIn("modelProvider", params)
        self.assertEqual(params["model"], "review")
        self.assertEqual(params["config"], {"model_reasoning_effort": "high"})
        self.assertEqual(self.worker.observed_provider, "local")

    def test_host_controls_features_on_every_platform(self):
        for platform in ("win32", "linux", "darwin"):
            with self.subTest(platform=platform), patch.object(sys, "platform", platform):
                worker = sdk.Worker(policy=self.policy)
                self.addCleanup(worker.close)
                worker._open()
                cfg = self.client_factory.call_args.args[0]
                self.assertFalse(hasattr(cfg, "config_overrides"))
                params = self.client.thread_start.call_args.args[0]
                self.assertNotIn("config", params)
                for key in ("sandbox", "approvalPolicy", "approvalsReviewer"):
                    self.assertEqual(params[key], self.policy[key])

    def test_host_defaults_and_persistence_opt_in(self):
        with patch.dict(os.environ, ORBIT_SESSION_PERSIST="1"):
            worker = sdk.Worker(policy=self.policy)
            self.addCleanup(worker.close)
            worker._open()
        params = self.client.thread_start.call_args.args[0]
        self.assertNotIn("model", params)
        self.assertNotIn("config", params)
        self.assertFalse(params["ephemeral"])
        self.assertEqual((worker.observed_model, worker.observed_effort), ("review", "high"))

    def test_granular_auto_review_reaches_the_app_server(self):
        self.policy.update(approvalsReviewer="auto_review", approvalPolicy={"granular": {
            "sandbox_approval": True, "rules": True, "mcp_elicitations": False,
            "request_permissions": False, "skill_approval": False,
        }})
        self.worker._open()
        self.assertTrue(self.client_factory.call_args.args[0].experimental_api)
        params = self.client.thread_start.call_args.args[0]
        self.assertTrue(params["ephemeral"])
        self.assertEqual(params["approvalsReviewer"], "auto_review")
        self.assertEqual(params["approvalPolicy"], self.policy["approvalPolicy"])

    def test_missing_parent_policy_does_not_fall_back_to_local_settings(self):
        self.worker.policy = None
        with self.assertRaisesRegex(sdk.WorkerError, "Coordinator permissions"):
            self.worker.run("private")
        self.client_factory.assert_not_called()

    def test_workspace_access_and_human_approval_are_bound_at_creation(self):
        extra = self.enterContext(tempfile.TemporaryDirectory())
        sandbox = dict(type="workspaceWrite", networkAccess=True, writableRoots=[extra, self.policy["cwd"]],
                       excludeSlashTmp=True, excludeTmpdirEnvVar=False)
        self.policy.update(sandbox="workspace-write", sandboxPolicy=sandbox)
        self.response_overrides["sandbox"] = dict(sandbox, writableRoots=[extra])
        self.worker._open()
        self.assertIs(self.client_factory.call_args.kwargs["approval_handler"], self.worker.approvals)
        config = self.client_factory.call_args.args[0]
        self.assertEqual(config.cwd, self.policy["cwd"])
        params = self.client.thread_start.call_args.args[0]
        for key in ("sandbox", "approvalPolicy", "approvalsReviewer", "cwd"):
            self.assertEqual(params[key], self.policy[key])
        self.assertEqual(params["config"]["sandbox_workspace_write"], dict(
            network_access=True, writable_roots=[extra, self.policy["cwd"]],
            exclude_slash_tmp=True, exclude_tmpdir_env_var=False))

    def test_full_access_parent_does_not_require_interactive_escalation(self):
        self.policy.update(sandbox="danger-full-access", sandboxPolicy={"type": "dangerFullAccess"},
                           approvalPolicy="never")
        self.worker._open()
        params = self.client.thread_start.call_args.args[0]
        self.assertEqual((params["sandbox"], params["approvalPolicy"]), ("danger-full-access", "never"))

    def test_policy_drift_stops_before_assignment(self):
        for change in (dict(sandbox={"type": "dangerFullAccess"}), dict(approvalsReviewer="auto_review"),
                       dict(approvalPolicy="never"), dict(cwd=str(Path(self.policy["cwd"]).parent)),
                       dict(sandbox={"type": "readOnly", "networkAccess": True})):
            with self.subTest(change=change):
                self.response_overrides = change
                worker = sdk.Worker(model="review", policy=self.policy)
                with self.assertRaisesRegex(sdk.WorkerError, "Coordinator permissions"):
                    worker.run("private")
                self.thread.turn.assert_not_called()

    def test_interrupt_and_close_cancel_outstanding_approvals(self):
        with patch.object(self.worker.approvals, "cancel") as cancel:
            self.worker.interrupt()
            cancel.assert_called_once()
            self.worker.close()
            self.assertEqual(cancel.call_count, 2)

    def test_mismatched_effort_never_receives_brief(self):
        self.observed = "low"
        with self.assertRaises(sdk.WorkerError):
            self.worker.run("private")
        self.client.thread_start.assert_called_once()
        self.thread.turn.assert_not_called()

    def test_bound_pair_checked_again_before_follow_up(self):
        def item(**values):
            payload = Data(thread_id="worker", turn_id="turn", item=Data(root=Data(**values)))
            return Data(method="item/completed", payload=payload)

        turn = self.thread.turn.return_value
        turn.id = "turn"
        terminal = Data(id=turn.id, status=Data(value="completed"))
        turn.stream.return_value = [
            item(type="mcpToolCall"),
            item(type="webSearch"),
            item(type="collabAgentToolCall"),
            item(type="functionCallOutput", name="host_tool"),
            item(type="futureHostItem"),
            Data(method="item/completed", payload=Data(params={})),
            item(type="commandExecution"),
            item(type="fileChange", id="patch"),
            item(type="agentMessage", phase="commentary", text="working"),
            item(type="agentMessage", phase="final_answer", text="finished"),
            Data(method="turn/completed", payload=Data(thread_id="worker", turn=terminal)),
        ]
        self.assertEqual(self.worker.run("first")["answer"], "finished")
        self.thread.read.return_value.thread.reasoning_effort = "low"
        with self.assertRaises(sdk.WorkerError):
            self.worker.run("second")
        self.thread.turn.assert_called_once()

    def test_model_reroute_preserves_answer_and_updates_observation(self):
        turn = self.thread.turn.return_value
        turn.id = "turn"
        terminal = Data(id=turn.id, status=Data(value="completed"))
        item = Data(root=Data(type="agentMessage", phase="final_answer", text="finished"))
        turn.stream.return_value = [
            Data(method="model/rerouted", payload=Data(to_model="different")),
            Data(method="item/completed", payload=Data(thread_id="worker", turn_id=turn.id, item=item)),
            Data(method="turn/completed", payload=Data(thread_id="worker", turn=terminal)),
        ]
        self.assertEqual(self.worker.run("private")["answer"], "finished")
        self.assertEqual(self.worker.observed_model, "different")
        self.assertTrue(self.worker.terminal)
        turn.interrupt.assert_not_called()

    def test_no_text_turn_is_still_a_success(self):
        turn = self.thread.turn.return_value
        turn.id = "turn"
        terminal = Data(id=turn.id, status=Data(value="completed"))
        turn.stream.return_value = [Data(method="turn/completed", payload=Data(thread_id="worker", turn=terminal))]
        self.assertEqual(self.worker.run("private"), {"status": "completed", "turn": turn.id, "answer": ""})

    def test_failed_turn_is_terminal_for_capacity_accounting(self):
        turn = self.thread.turn.return_value
        turn.id = "turn"
        failure = Data(id=turn.id, status=Data(value="failed"))
        turn.stream.return_value = [Data(method="turn/completed", payload=Data(thread_id="worker", turn=failure))]
        with self.assertRaises(sdk.WorkerError):
            self.worker.run("private")
        self.assertTrue(self.worker.dispatched)
        self.assertTrue(self.worker.terminal)
