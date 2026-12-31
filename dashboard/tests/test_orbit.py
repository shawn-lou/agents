"""Exercise the packaged stdio entry point against disposable Codex-shaped data."""

import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from uuid import UUID

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"
ROOT = PLUGIN.parents[1]
MAIN, LEAD, WORKER, OTHER = [str(UUID(int=i)) for i in range(1, 5)]


class OrbitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.project = self.home / "workspace"
        (self.project / ".git").mkdir(parents=True)
        (self.home / "sessions").mkdir()
        self.package = shutil.copytree(PLUGIN, self.home / "installed plugin")
        self.env = dict(os.environ, CODEX_HOME=tmp.name, CODEX_THREAD_ID=MAIN, ORBIT_LIBRARY=str(ROOT))
        with sqlite3.connect(self.home / "state_5.sqlite") as db:
            db.execute("""CREATE TABLE threads(id, cwd, name, agent_role, agent_nickname, model, reasoning_effort,
                        created_at_ms, updated_at_ms, rollout_path, thread_source, archived, first_user_message)""")
            db.execute("CREATE TABLE thread_spawn_edges(parent_thread_id,child_thread_id)")
            for i, key in enumerate((MAIN, LEAD, WORKER, OTHER)):
                path = self.home / "sessions" / (key + ".jsonl")
                usage = {"total_token_usage": {"input_tokens": 110, "cached_input_tokens": 80,
                         "output_tokens": 15, "reasoning_output_tokens": 5},
                         "last_token_usage": {"total_tokens": 30}, "model_context_window": 100}
                if key != WORKER:
                    path.write_text(json.dumps({"type": "event_msg", "payload": {
                        "type": "token_count", "info": usage}}) + '\n{"incomplete":', encoding="utf-8")
                db.execute("INSERT INTO threads VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (key, str(self.project if key != OTHER else self.home), '</script><i>untrusted</i>',
                            [None, 'Leader', 'Worker', None][i], None, 'example', 'high', 1000+i, 1200+i,
                            str(path), 'user' if key in (MAIN, OTHER) else 'subagent', 0, 'PRIVATE-PROMPT'))
            db.executemany("INSERT INTO thread_spawn_edges VALUES (?,?)", [(MAIN, LEAD), (LEAD, WORKER)])
        with sqlite3.connect(self.home / "thread_history_1.sqlite") as db:
            db.execute("CREATE TABLE thread_turns(thread_id,started_at,completed_at,status)")
            db.execute("CREATE TABLE thread_items(thread_id,item_type,created_at_ms,completed_at_ms,item_json)")
            for recipient, status in ((WORKER, 'completed'), (OTHER, 'completed'), (WORKER, 'failed')):
                body = {"tool": "sendMessage", "status": status, "senderThreadId": LEAD,
                        "receiverThreadIds": [recipient], "prompt": "PRIVATE-BODY"}
                db.execute("INSERT INTO thread_items VALUES (?, 'collabAgentToolCall', 1200, 1300, ?)",
                           (LEAD, json.dumps(body)))

    def invoke(self, *args, input=None, check=True):
        return subprocess.run([sys.executable, "-B", str(self.package / "orbit.py"), *args], input=input,
                              cwd=self.project, env=self.env, check=check, text=True, capture_output=True, timeout=10)

    def call(self, **args):
        requests = [
            ("initialize", {"protocolVersion": "2025-11-25"}), ("notifications/initialized", {}),
            ("tools/list", {}), ("resources/list", {}),
            ("resources/read", {"uri": "ui://orbit/dashboard.html"}),
            ("tools/call", {"name": "orbit_get_dashboard", "arguments": dict(project=str(self.project), **args)}),
        ]
        lines = [json.dumps(dict(jsonrpc="2.0", method=method, params=params, **({} if i == 1 else {"id": i})))
                 for i, (method, params) in enumerate(requests)]
        response = self.invoke("--stdio", input="\n".join(lines) + "\n").stdout
        self.assertNotIn("PRIVATE-", response)
        replies = [json.loads(line) for line in response.splitlines()]
        self.assertEqual([x["id"] for x in replies], [0, 2, 3, 4, 5])
        return [x["result"] for x in replies]

    def test_discovery_and_ui(self):
        init, tools, resources, ui, data = self.call()
        self.assertEqual(init["protocolVersion"], "2025-11-25")
        tool = tools["tools"][0]
        self.assertTrue(tool["annotations"]["readOnlyHint"])
        self.assertEqual(tool["_meta"]["ui"]["resourceUri"], resources["resources"][0]["uri"])
        self.assertEqual(ui["contents"][0]["mimeType"], "text/html;profile=mcp-app")
        self.assertIn("ui/initialize", ui["contents"][0]["text"])
        self.assertNotIn("fetch(", ui["contents"][0]["text"])
        self.assertNotIn("developer_instructions", json.dumps(data))

    def test_manual_thread_entry(self):
        tools = self.call()[1]["tools"]
        panel = next(t for t in tools if t["name"] == "orbit_open_panel")
        self.assertEqual(panel["_meta"]["openai/ui"]["entrypoints"], [{"type": "thread"}])
        self.assertEqual(panel["inputSchema"]["properties"], {})
        self.env["CODEX_THREAD_ID"] = OTHER
        def open_panel(thread):
            message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": panel["name"], "arguments": {}, "_meta": {"threadId": thread}}}
            return json.loads(self.invoke("--stdio", input=json.dumps(message) + "\n").stdout)["result"]["_meta"]
        meta = open_panel(MAIN)
        self.assertTrue(meta["panel"])
        self.assertEqual(meta["scope"]["thread"], MAIN)
        self.assertEqual(meta["orbit"]["focus"], MAIN)
        self.assertEqual(open_panel(str(UUID(int=99))), {"chooseProject": True})

    def test_scope_relationships_messages_and_usage(self):
        result = self.call()[-1]
        data = result["_meta"]["orbit"]
        self.assertEqual(len(data["sessions"]), 1)
        session = data["sessions"][0]
        self.assertEqual([a["parentId"] for a in session["agents"]], [None, MAIN, LEAD])
        self.assertEqual([a.get("avatarSlot") for a in session["agents"]], [None, 18, 19])
        self.assertNotIn("data:image", json.dumps(result))
        self.assertEqual(session["messages"], [{"at": 1300, "from": LEAD, "to": WORKER, "kind": "Message"}])
        self.assertEqual(session["agents"][0]["context"], {"used": 30, "limit": 100, "estimate": True})
        self.assertEqual(session["agents"][0]["usage"], {"input": 110, "output": 15, "cached": 80, "reasoning": 5})
        self.assertIsNone(session["agents"][2]["usage"])
        self.assertTrue(all(a["files"]["antigravity"]["status"] == "Current" for a in data["library"]["records"]))

    def test_unavailable_desktop_artwork_does_not_block_team(self):
        self.env["CODEX_ELECTRON_RESOURCES_PATH"] = str(self.home)
        for header in (b"", b"unsupported archive"):
            (self.home / "webview.asar").write_bytes(header)
            _, _, _, ui, data = self.call()
            self.assertIn('id="orbit-avatars">{}</script>', ui["contents"][0]["text"])
            self.assertEqual(len(data["structuredContent"]["agents"]), 3)

    def test_evaluation_answers(self):
        team, other = [self.call(thread=key)[-1]["structuredContent"] for key in (MAIN, OTHER)]
        agents = {a["id"]: a for a in team["agents"]}
        message, = team["messages"]
        sender = agents[message["from"]]
        recipient = agents[message["to"]]
        measured = [a["usage"] for a in agents.values() if a["usage"] is not None]
        results = [
            len(agents) - len(other["agents"]),
            max(team["sessionCount"], other["sessionCount"]),
            len(team["messages"]) + len(other["messages"]),
            agents[recipient["parentId"]]["name"].split(" · ")[0],
            len(measured),
            sum(u["input"] + u["output"] for u in measured),
            sum(u["input"] - u["cached"] for u in measured),
            sum(u["output"] - u["reasoning"] for u in measured),
            round(100 * sender["context"]["used"] / sender["context"]["limit"]),
            sum(a["parentId"] == recipient["id"] and a["usage"] is not None for a in agents.values()),
        ]
        answers = ET.parse(Path(__file__).with_name("evaluation.xml")).findall("qa_pair/answer")
        self.assertEqual([str(n) for n in results], [a.text for a in answers])

    def test_unmatched_thread_and_missing_history(self):
        self.env["CODEX_THREAD_ID"] = OTHER
        (self.home / "thread_history_1.sqlite").rename(self.home / "unavailable")
        summary = self.call()[-1]["structuredContent"]
        self.assertIsNone(summary["focus"])
        self.assertTrue(summary["partial"])
        self.assertEqual(summary["agents"], [])
        self.assertTrue(self.call(thread="invalid")[-1]["isError"])

    def test_snapshot_and_profile_opt_in(self):
        path = self.home / "snapshot.html"
        self.invoke("--project", str(self.project), "--snapshot", str(path))
        view = path.read_text(encoding="utf-8")
        self.assertNotIn("</script><i>untrusted", view)
        self.assertIn(r"\u003c/script>\u003ci>untrusted", view)
        self.assertNotIn("PRIVATE-", view)
        self.assertNotIn("developer_instructions", view)
        self.assertNotIn("http://127.0.0.1", view)
        self.assertNotEqual(self.invoke("--snapshot", str(path), check=False).returncode, 0)
        full = self.home / "profiles.html"
        self.invoke("--include-profiles", "--snapshot", str(full))
        self.assertIn("developer_instructions", full.read_text(encoding="utf-8"))
