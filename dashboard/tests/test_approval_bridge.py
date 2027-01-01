"""Exercise the human approval bridge without launching a model or prompting a user."""

import io
import json
import os
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
import approval_bridge as bridge
import orbit

ITEM = dict(threadId="thread", turnId="turn", itemId="item")
COMMAND = dict(ITEM, command="echo example", cwd="/work")
READ = {"id": 2, "result": {"structuredContent": {"task": "review"}}}
YES = {"action": "accept", "content": {"decision": "Approve request"}}


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.channel = bridge.Approvals()
        self.messages = []
        self.forms = bridge.Forms(self.messages.append)
        self.forms.initialize({"capabilities": {"elicitation": {"form": {}}}})
        self.addCleanup(self.forms.cancel)

    def begin(self, method=bridge.COMMAND, params=COMMAND):
        self.replies = []
        def run():
            self.replies.append(self.channel(method, params))
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join, 1)
        self.addCleanup(self.channel.cancel)
        until = time.monotonic() + 2
        while not self.channel.pending and time.monotonic() < until:
            time.sleep(.001)
        self.assertTrue(self.channel.pending)

    def answer(self):
        self.thread.join(2)
        self.assertFalse(self.thread.is_alive())
        return self.replies[0]

    def offer(self):
        self.assertTrue(self.forms.offer(READ, lambda: self.channel))
        return self.messages[-1]["id"]

    def test_stdio_associates_one_form_with_one_read(self):
        self.enterContext(patch.dict(os.environ, ORBIT_SESSIONS="1"))
        self.begin()
        output = io.StringIO()
        def lines():
            def request(i, method, **params):
                return json.dumps(dict(jsonrpc="2.0", id=i, method=method, params=params))
            yield request(1, "initialize", capabilities={"elicitation": {}})
            yield request(2, "tools/call", name="orbit_session_read", arguments={})
            form = json.loads(output.getvalue().splitlines()[-1])
            self.assertEqual(form["method"], "elicitation/create")
            self.assertIn(COMMAND["command"], form["params"]["message"])
            yield request(3, "ping")
            self.assertEqual(json.loads(output.getvalue().splitlines()[-1])["id"], 3)
            reply = json.dumps(dict(jsonrpc="2.0", id=form["id"], result=YES))
            yield reply
            yield reply
        with patch.object(sys, "stdin", SimpleNamespace(buffer=lines())), patch.object(sys, "stdout", output), \
                patch.object(orbit.sessions, "call", return_value=READ["result"]), \
                patch.object(orbit.sessions, "active_approvals", return_value=self.channel) as check:
            orbit.stdio()
        self.assertEqual(self.answer(), {"decision": "accept"})
        self.assertEqual(check.call_count, 2)
        self.assertEqual([m["id"] for m in map(json.loads, output.getvalue().splitlines()) if "result" in m],
                         [1, 3, 2])

    def test_incorrect_id_then_malformed_accept(self):
        self.begin()
        token = self.offer()
        self.assertFalse(self.forms.offer(READ, lambda: self.channel))
        self.forms.reply({"id": "different", "result": YES})
        self.assertTrue(self.channel.pending)
        self.forms.reply({"id": token, "result": {"action": "accept", "content": {"decision": "acceptForSession"}}})
        self.assertEqual(self.answer(), {"decision": "decline"})

    def test_revalidate_before_granting(self):
        self.begin()
        current = iter([self.channel, None])
        self.forms.offer(READ, lambda: next(current))
        self.forms.reply({"id": self.messages[0]["id"], "result": YES})
        self.assertEqual(self.answer(), {"decision": "decline"})

    def test_cannot_accept_after_stop(self):
        self.begin()
        token = self.offer()
        self.channel.cancel()
        self.forms.reply({"id": token, "result": YES})
        self.assertEqual(self.answer(), {"decision": "decline"})
        self.assertEqual(self.channel(bridge.COMMAND, COMMAND), {"decision": "decline"})

    def test_read_cancelled(self):
        self.begin()
        self.offer()
        self.forms.cancel(2)
        self.assertEqual(self.answer(), {"decision": "decline"})
        self.assertEqual(self.messages[-1]["method"], "notifications/cancelled")

    def test_eof_releases_pending_request(self):
        self.begin()
        self.offer()
        self.forms.cancel()
        self.assertEqual(self.answer(), {"decision": "decline"})

    def test_no_form_capability(self):
        self.forms.initialize({"capabilities": {"elicitation": {"url": {}}}})
        self.begin()
        self.assertFalse(self.forms.offer(READ, lambda: self.channel))
        self.assertEqual(self.answer(), {"decision": "decline"})
        self.assertEqual(self.messages, [])

    def test_explicit_permission_scope(self):
        permissions = {"network": {"enabled": True}}
        for scope in ("turn", "session"):
            self.begin(bridge.PERMISSIONS, dict(ITEM, permissions=permissions))
            self.choose(f"Allow for this Worker {scope}")
            self.assertEqual(self.answer(), {"permissions": permissions, "scope": scope})

    def choose(self, label):
        token = self.offer()
        options = self.messages[-1]["params"]["requestedSchema"]["properties"]["decision"]["enum"]
        self.assertIn(label, options)
        self.forms.reply({"id": token, "result": {"action": "accept", "content": {"decision": label}}})

    def test_file_change_includes_exact_patch(self):
        item = SimpleNamespace(type="fileChange", id="item", model_dump=lambda **kw: {"changes": [
            {"path": "/work/example", "diff": "+new text"}]})
        payload = SimpleNamespace(thread_id="thread", turn_id="turn", item=SimpleNamespace(root=item))
        self.channel.observe(SimpleNamespace(method="item/started", payload=payload))
        self.begin(bridge.FILE, ITEM)
        token = self.offer()
        self.assertIn("+new text", self.messages[-1]["params"]["message"])
        self.forms.reply({"id": token, "result": YES})
        self.assertEqual(self.answer(), {"decision": "accept"})

    def test_session_scope_and_complete_details(self):
        command = "echo " + "x" * 18000
        self.begin(bridge.COMMAND, dict(COMMAND, command=command, availableDecisions=["acceptForSession"]))
        self.choose("Approve matching requests for this Worker session")
        self.assertIn(command, self.messages[-2]["params"]["message"])
        self.assertEqual(self.answer(), {"decision": "acceptForSession"})

    def test_root_grant_shows_requested_path(self):
        self.begin(bridge.FILE, dict(ITEM, grantRoot="/work"))
        self.choose("Approve matching requests for this Worker session")
        self.assertIn("/work", self.messages[-2]["params"]["message"])
        self.assertEqual(self.answer(), {"decision": "acceptForSession"})

    def test_user_chooses_proposed_amendment(self):
        proposal = ["git", "status"]
        self.begin(bridge.COMMAND, dict(COMMAND, proposedExecpolicyAmendment=proposal))
        token = self.offer()
        options = self.messages[-1]["params"]["requestedSchema"]["properties"]["decision"]["enum"]
        choice = next(o for o in options if o.startswith("Apply persistent policy change"))
        self.forms.reply({"id": token, "result": {"action": "accept", "content": {"decision": choice}}})
        self.assertEqual(self.answer(), {"decision": {"acceptWithExecpolicyAmendment": {
            "execpolicy_amendment": proposal}}})

    def test_no_silent_substitution_for_unavailable_choice(self):
        self.begin(bridge.COMMAND, dict(COMMAND, availableDecisions=["acceptForSession"]))
        self.forms.reply({"id": self.offer(), "result": YES})
        self.assertEqual(self.answer(), {"decision": "decline"})

    def test_ordinary_questions(self):
        questions = [dict(id="color", header="Color", question="Which color?", options=[
            {"label": "Blue", "description": "Ocean"}, {"label": "Red", "description": "Sunset"}]),
                     dict(id="note", header="Note", question="Add a note?")]
        self.begin(bridge.INPUT, dict(ITEM, questions=questions))
        token = self.offer()
        properties = self.messages[-1]["params"]["requestedSchema"]["properties"]
        self.assertEqual(properties["answer0"]["enum"], ["Blue", "Red"])
        self.forms.reply({"id": token, "result": {"action": "accept", "content": {
            "answer0": "Blue", "answer1": "Sunrise"}}})
        self.assertEqual(self.answer(), {"answers": {"color": {"answers": ["Blue"]},
                                                     "note": {"answers": ["Sunrise"]}}})

    def test_mcp_form(self):
        schema = {"type": "object", "properties": {"count": {"type": "integer"}}}
        self.begin(bridge.MCP, dict(ITEM, serverName="counter", mode="form", requestedSchema=schema,
                                    message="How many?"))
        token = self.offer()
        self.assertEqual(self.messages[-1]["params"]["requestedSchema"], schema)
        result = {"action": "accept", "content": {"count": 123}, "_meta": {"field": "foo"}}
        self.forms.reply({"id": token, "result": result})
        self.assertEqual(self.answer(), result)

    def test_mcp_url(self):
        self.forms.initialize({"capabilities": {"elicitation": {"url": {}}}})
        url = "https://example.org/login"
        self.begin(bridge.MCP, dict(ITEM, serverName="example", mode="url", url=url, elicitationId="test",
                                    message="Open this link"))
        token = self.offer()
        self.assertEqual(self.messages[-1]["params"]["url"], url)
        self.forms.reply({"id": token, "result": {"action": "cancel"}})
        self.assertEqual(self.answer(), {"action": "cancel", "content": None, "_meta": None})

    def test_secret_questions_cannot_use_ordinary_mcp_forms(self):
        self.begin(bridge.INPUT, dict(ITEM, questions=[dict(id="a", isSecret=True)]))
        self.assertFalse(self.forms.offer(READ, lambda: self.channel))
        self.assertEqual(self.answer(), {"answers": {}})
        self.assertFalse(self.messages)
