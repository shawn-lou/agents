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


def model(name):
    return Data(model=name, id="display-" + name, default_reasoning_effort="medium",
                supported_reasoning_efforts=[Data(reasoning_effort=e) for e in ("low", "medium", "high")])


class SessionAdapterTests(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CODEX_HOME=home))
        self.enterContext(patch("shutil.which", return_value="codex"))
        self.client = MagicMock()
        self.client.__enter__.return_value = self.client
        self.client.request.side_effect = self.request
        self.client.thread_start.side_effect = self.thread_start
        self.thread = MagicMock()
        self.thread.read.return_value.thread = Data(id="worker", status=Data(root=Data(type="idle")),
                                                    model="review", model_provider="openai", reasoning_effort="high")
        package = Data(__version__=sdk.SDK_VERSION, CodexConfig=Data, Thread=lambda *_: self.thread,
                       ExternalMessage=Data)
        types = MagicMock()
        types.MessagePhase.final_answer = "final_answer"
        self.enterContext(patch.dict(sys.modules, {
            "openai_codex": package,
            "openai_codex.client": Data(CodexClient=lambda *_args, **_kwargs: self.client),
            "openai_codex.generated.v2_all": types,
        }))
        self.pages = []
        self.requirements = None
        self.provider = "openai"
        self.observed = "high"
        self.worker = sdk.Worker(model="review", effort="high", allowed_efforts=["low", "high"])
        self.addCleanup(self.worker.close)

    def request(self, name, params, **kwargs):
        if name == "config/read":
            settings = dict(agents={"enabled": False}, web_search="disabled", notify=[],
                            features={key: False for key in sdk.OFF})
            return Data(config=Data(model_dump=lambda **_: settings))
        if name == "mcpServerStatus/list":
            return Data(next_cursor=None, data=[])
        if name == "configRequirements/read":
            return Data(requirements=self.requirements)
        if name == "model/list":
            self.pages.append(params.copy())
            if not params.get("cursor"):
                misleading = model("other")
                misleading.id = "review"
                return Data(data=[misleading], next_cursor="page-two")
            return Data(data=[model("review")], next_cursor=None)
        self.fail("Unexpected SDK call " + name)

    def thread_start(self, params):
        response = dict(cwd=params["cwd"], sandbox={"type": "readOnly", "networkAccess": False},
                        approvalPolicy="never", approvalsReviewer="user", reasoningEffort=self.observed,
                        modelProvider=self.provider, model="review")
        return Data(model_dump=lambda **kw: response, model="review", model_provider=self.provider,
                    reasoning_effort=self.observed, instruction_sources=[],
                    thread=Data(id="worker", ephemeral=True, turns=[]))

    def test_effort_selection_intersects_the_model_catalog(self):
        item = model("review")
        choose = sdk._select_effort
        self.assertIsNone(choose(item, None, None))
        self.assertEqual(choose(item, None, ["high", "medium"]), "medium")
        self.assertEqual(choose(item, None, ["high", "low"]), "low")
        self.assertEqual(choose(item, "high", ["low", "high"]), "high")
        with self.assertRaises(sdk.WorkerError):
            choose(item, "unsupported", None)
        with self.assertRaises(sdk.WorkerError):
            choose(item, None, ["unsupported"])

    def test_lookup_uses_exact_model_and_provider_on_every_page(self):
        self.worker._open()
        self.assertEqual([p.get("cursor") for p in self.pages], [None, "page-two"])
        self.assertEqual([p["modelProvider"] for p in self.pages], ["openai", "openai"])
        params = self.client.thread_start.call_args.args[0]
        self.assertEqual((params["model"], params["modelProvider"]), ("review", "openai"))
        self.assertEqual(params["config"]["model_reasoning_effort"], "high")
        self.assertEqual((self.worker.observed_model, self.worker.observed_effort), ("review", "high"))

    def test_mismatched_provider_never_receives_brief(self):
        self.provider = "other"
        with self.assertRaises(sdk.WorkerError):
            self.worker.run("private")
        self.client.thread_start.assert_called_once()
        self.thread.turn.assert_not_called()

    def test_mismatched_effort_never_receives_brief(self):
        self.observed = "low"
        with self.assertRaises(sdk.WorkerError):
            self.worker.run("private")
        self.client.thread_start.assert_called_once()
        self.thread.turn.assert_not_called()

    def test_provider_restriction_stops_before_model_lookup(self):
        self.requirements = Data(allowed_model_providers=["different-provider"])
        with self.assertRaises(sdk.WorkerError):
            self.worker._open()
        self.assertEqual(self.pages, [])
        self.client.thread_start.assert_not_called()

    def test_bound_pair_checked_again_before_follow_up(self):
        def item(**values):
            payload = Data(thread_id="worker", turn_id="turn", item=Data(root=Data(**values)))
            return Data(method="item/completed", payload=payload)

        turn = self.thread.turn.return_value
        turn.id = "turn"
        terminal = Data(id=turn.id, status=Data(value="completed"))
        turn.stream.return_value = [
            item(type="functionCallOutput", name=sdk.TOOL),
            item(type="agentMessage", phase="commentary", text="working"),
            item(type="agentMessage", phase="final_answer", text="finished"),
            Data(method="turn/completed", payload=Data(thread_id="worker", turn=terminal)),
        ]
        self.assertEqual(self.worker.run("first")["answer"], "finished")
        self.thread.read.return_value.thread.reasoning_effort = "low"
        with self.assertRaises(sdk.WorkerError):
            self.worker.run("second")
        self.thread.turn.assert_called_once()

    def test_model_reroute_rejects_answer(self):
        turn = self.thread.turn.return_value
        turn.id = "turn"
        terminal = Data(id=turn.id, status=Data(value="interrupted"))
        turn.stream.return_value = [
            Data(method="model/rerouted", payload=Data(to_model="different")),
            Data(method="turn/completed", payload=Data(thread_id="worker", turn=terminal)),
        ]
        with self.assertRaisesRegex(sdk.WorkerError, "rerout"):
            self.worker.run("private")
        self.assertEqual(self.worker.observed_model, "different")
        self.assertTrue(self.worker.terminal)

    def test_failed_turn_is_terminal_for_capacity_accounting(self):
        turn = self.thread.turn.return_value
        turn.id = "turn"
        failure = Data(id=turn.id, status=Data(value="failed"))
        turn.stream.return_value = [Data(method="turn/completed", payload=Data(thread_id="worker", turn=failure))]
        with self.assertRaises(sdk.WorkerError):
            self.worker.run("private")
        self.assertTrue(self.worker.dispatched)
        self.assertTrue(self.worker.terminal)
