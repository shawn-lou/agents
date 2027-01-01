"""Exercise the packaged stdio entry point against disposable Codex-shaped data."""

from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from uuid import UUID

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"
ROOT = PLUGIN.parents[1]
sys.path.insert(0, str(PLUGIN))
import orbit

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
        self.env.pop("ORBIT_SESSIONS", None)
        self.env.pop("ORBIT_SESSION_LIMIT", None)
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db, db:
            db.execute("""CREATE TABLE threads(id, cwd, name, agent_role, agent_nickname, model, reasoning_effort,
                        created_at_ms, updated_at_ms, rollout_path, thread_source, archived, first_user_message)""")
            db.execute("CREATE TABLE thread_spawn_edges(parent_thread_id,child_thread_id,status DEFAULT 'open')")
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
            db.executemany("INSERT INTO thread_spawn_edges(parent_thread_id,child_thread_id) VALUES (?,?)",
                           [(MAIN, LEAD), (LEAD, WORKER)])
        with closing(sqlite3.connect(self.home / "thread_history_1.sqlite")) as db, db:
            db.execute("CREATE TABLE thread_turns(thread_id,started_at,completed_at,status,rollout_ordinal)")
            db.execute("CREATE TABLE thread_items(thread_id,item_type,created_at_ms,completed_at_ms,item_json)")
            for recipient, status in ((WORKER, 'completed'), (OTHER, 'completed'), (WORKER, 'failed')):
                body = {"tool": "sendMessage", "status": status, "senderThreadId": LEAD,
                        "receiverThreadIds": [recipient], "prompt": "PRIVATE-BODY"}
                db.execute("INSERT INTO thread_items VALUES (?, 'collabAgentToolCall', 1200, 1300, ?)",
                           (LEAD, json.dumps(body)))

    def invoke(self, *args, input=None, check=True):
        return subprocess.run([sys.executable, "-B", str(self.package / "orbit.py"), *args], input=input,
                              cwd=self.project, env=self.env, check=check, text=True, capture_output=True, timeout=10)

    def tool(self, name, arguments, **meta):
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": name, "arguments": arguments, "_meta": meta}}
        response = json.loads(self.invoke("--stdio", input=json.dumps(request) + "\n").stdout)
        self.assertNotIn("error", response)
        self.assertFalse(response["result"].get("isError"), response)
        return response["result"]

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

    @unittest.skipUnless(os.name == "nt", "Windows extended paths")
    def test_windows_workspace_aliases(self):
        child = self.project / "src"
        child.mkdir()
        sibling = self.home / "workspace-other"
        sibling.mkdir()
        extended = "\\\\?\\" + str(self.project)
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db, db:
            db.execute("UPDATE threads SET cwd=? WHERE id=?", (extended + "\\src", MAIN))
            db.execute("UPDATE threads SET cwd=? WHERE id=?", (str(sibling), OTHER))
        dashboard = self.call(thread=MAIN)[-1]
        panel = self.tool("orbit_open_panel", {})
        for result in (dashboard, panel):
            self.assertEqual(result["structuredContent"]["focus"], MAIN)
            self.assertEqual(result["structuredContent"]["sessionCount"], 1)
        self.assertEqual(dashboard["_meta"]["orbit"]["projects"], panel["_meta"]["orbit"]["projects"])
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db, db:
            db.execute("UPDATE threads SET cwd=? WHERE id=?", (str(self.project), MAIN))
        reverse = self.tool("orbit_get_dashboard", {"project": extended, "thread": MAIN})
        self.assertEqual(reverse["structuredContent"]["focus"], MAIN)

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

    def test_dashboard_does_not_create_a_team(self):
        self.env["ORBIT_SESSIONS"] = "1"
        _, tools, _, _, data = self.call()
        flags = {t["name"]: t["annotations"]["readOnlyHint"] for t in tools["tools"]}
        self.assertEqual({name for name, readonly in flags.items() if readonly},
                         {"orbit_get_dashboard", "orbit_open_panel", "orbit_team_read", "orbit_agent_context",
                          "orbit_session_list"})
        self.assertEqual({name for name, readonly in flags.items() if not readonly},
                         {"orbit_team_start", "orbit_task_set", "orbit_decision_add",
                          "orbit_reserve", "orbit_release", "orbit_session_start", "orbit_session_send",
                          "orbit_session_read", "orbit_session_stop", "orbit_session_relay",
                          "orbit_coordinator", "orbit_settings_save"})
        save = next(t for t in tools["tools"] if t["name"] == "orbit_settings_save")
        self.assertEqual(save["_meta"]["ui"]["visibility"], ["app"])
        self.assertEqual(data["_meta"]["orbit"]["sessions"][0]["tasks"], [])
        self.assertFalse((self.home / "orbit").exists())

    def test_live_delegation_save_persists_without_applying_or_exporting(self):
        initial = self.tool("orbit_coordinator", dict(action="init", request_id="review",
                            label="Confidential review"), threadId=MAIN)["structuredContent"]
        self.assertFalse(initial["runtime"]["sessions_enabled"])
        self.assertEqual(initial["settings"]["limits"]["runtimes"], ["native"])
        self.assertIn("ORBIT_SESSIONS=1", initial["runtime"]["runtime_issue"])
        self.assertEqual((initial["runtime"]["limit"], initial["runtime"]["process_active"]), (None, 0))
        target = dict(activation=initial["activation"], revision=initial["revision"])
        self.tool("orbit_coordinator", dict(action="confirm", **target), threadId=MAIN)
        team = self.tool("orbit_team_start", {"activation": target["activation"]}, threadId=MAIN)["structuredContent"]
        settings = initial["settings"]
        settings["limits"]["workers"] = 4
        saved = self.tool("orbit_settings_save", dict(thread=MAIN, settings=settings, **target), threadId=MAIN)
        self.assertNotIn("Confidential review", json.dumps(saved["content"]))
        self.assertNotIn("structuredContent", saved)
        self.assertEqual(saved["_meta"]["delegation"]["current"], target["activation"])
        # Every call uses a fresh stdio process.
        dashboard = self.tool("orbit_open_panel", {}, threadId=MAIN)
        self.assertNotIn(team["team"], json.dumps(dashboard))
        self.assertNotIn(target["activation"], json.dumps(dashboard["structuredContent"]))
        panel = dashboard["_meta"]["orbit"]["sessions"][0]["delegation"]
        self.assertTrue(panel["editable"])
        self.assertFalse(panel["sessions_enabled"])
        self.assertEqual(panel["defaults"]["limits"]["runtimes"], ["native"])
        record, = panel["items"]
        self.assertEqual(record["settings"]["limits"]["workers"], 4)
        self.assertEqual((record["revision"], record["applied_revision"]), (2, 1))
        self.assertIsNone(record["applied"]["limits"]["workers"])
        path = self.home / "private-settings.html"
        self.invoke("--project", str(self.project), "--snapshot", str(path))
        snapshot = path.read_text(encoding="utf-8")
        self.assertNotIn("Confidential review", snapshot)
        self.assertNotIn(target["activation"], snapshot)
        self.assertNotIn(team["team"], snapshot)

    def test_delegation_requires_verified_root_and_exact_save_target(self):
        def dispatch(name, args, caller=MAIN):
            return orbit.dispatch("tools/call", {"name": name, "arguments": args, "_meta": {"threadId": caller}})

        with patch.dict(os.environ, CODEX_HOME=str(self.home), CODEX_THREAD_ID=MAIN):
            init = dict(action="init", request_id="first")
            for caller in (LEAD, OTHER, "invalid"):
                self.assertTrue(dispatch("orbit_coordinator", init, caller)["isError"])
            self.assertTrue(dispatch("orbit_coordinator", dict(init, thread=OTHER))["isError"])
            with patch.dict(os.environ, CODEX_THREAD_ID=LEAD):
                self.assertTrue(dispatch("orbit_coordinator", init, LEAD)["isError"])
            record = dispatch("orbit_coordinator", init)["structuredContent"]
            target = dict(thread=MAIN, activation=record["activation"], revision=1, settings=record["settings"])
            for change in (dict(thread=OTHER), dict(revision=True), dict(activation="unknown"),
                           dict(settings={"version": 1, "tools": ["all"]}), dict(action="confirm")):
                with self.subTest(change=change):
                    self.assertTrue(dispatch("orbit_settings_save", target | change)["isError"])
            self.assertTrue(dispatch("orbit_settings_save", target, OTHER)["isError"])
            unchanged = dispatch("orbit_coordinator", dict(action="read"))["structuredContent"]
            self.assertEqual(unchanged["revision"], 1)
            self.assertFalse(unchanged["confirmed"])
            self.assertNotIn("isError", dispatch("orbit_settings_save", target))
            self.assertTrue(dispatch("orbit_settings_save", target)["isError"])
            self.assertFalse(dispatch("orbit_coordinator", dict(action="read"))["structuredContent"]["confirmed"])
            with patch.dict(os.environ, ORBIT_SESSIONS="0"), patch("session_sdk.runtime_issue") as probe:
                runtime = dispatch("orbit_coordinator", dict(action="read"))["structuredContent"]["runtime"]
                self.assertFalse(runtime["sessions_enabled"])
                self.assertIn("ORBIT_SESSIONS=1", runtime["runtime_issue"])
                probe.assert_not_called()

    def test_session_list_reports_default_and_environment_limit(self):
        self.env["ORBIT_SESSIONS"] = "1"
        team = self.tool("orbit_team_start", {}, threadId=MAIN)["structuredContent"]["team"]
        for configured, expected in ((None, None), ("1", 1)):
            if configured:
                self.env["ORBIT_SESSION_LIMIT"] = configured
            listing = self.tool("orbit_session_list", {"team": team}, threadId=MAIN)["structuredContent"]
            self.assertEqual((listing["limit"], listing["active"]), (expected, 0))

    def test_panel_context_only_reads_the_selected_subagents_public_messages(self):
        tool = next(t for t in self.call()[1]["tools"] if t["name"] == "orbit_agent_context")
        self.assertEqual(tool["_meta"]["ui"]["visibility"], ["app"])
        def read(session, agent, **extra):
            return orbit.dispatch("tools/call", {"name": tool["name"], "arguments": {
                "session": session, "agent": agent, **extra}})

        with closing(sqlite3.connect(self.home / "thread_history_1.sqlite")) as db, db:
            for target, kind, phase, text in [
                (MAIN, "agentMessage", "final_answer", "PRIVATE-PARENT"),
                (LEAD, "agentMessage", "commentary", "PRIVATE-OTHER"),
                (WORKER, "reasoning", "commentary", "PRIVATE-REASONING"),
                (WORKER, "agentMessage", "analysis", "PRIVATE-INTERNAL"),
                (WORKER, "agentMessage", "commentary", "Reviewing"),
                (WORKER, "agentMessage", "final_answer", "Reviewed"),
            ]:
                db.execute("INSERT INTO thread_items VALUES (?,?,2000,2100,?)",
                           (target, kind, json.dumps({"phase": phase, "text": text})))
        self.call()
        result = self.tool("orbit_agent_context", {"session": MAIN, "agent": WORKER})
        self.assertNotIn("PRIVATE-", json.dumps(result))
        self.assertNotIn("Reviewed", json.dumps(result["content"]))
        self.assertEqual([m["text"] for m in result["_meta"]["agentContext"]["messages"]], ["Reviewing", "Reviewed"])
        with patch.object(orbit, "codex_home", return_value=self.home):
            for invalid in (MAIN, "new", WORKER + "?prompt=x"):
                with self.assertRaises(ValueError):
                    read(MAIN, invalid)
            self.assertTrue(read(OTHER, WORKER)["isError"])
            self.assertTrue(read(MAIN, OTHER)["isError"])
            with self.assertRaises(ValueError):
                read(MAIN, WORKER, before=-1)
        self.assertFalse((self.home / "orbit").exists())

    def test_agent_context_pages(self):
        with closing(sqlite3.connect(self.home / "thread_history_1.sqlite")) as db, db:
            db.executemany("INSERT INTO thread_items VALUES (?, 'agentMessage', ?, NULL, ?)",
                           [(WORKER, n, json.dumps({"phase":"commentary", "text":str(n)})) for n in range(42)])
        args = {"session": MAIN, "agent": WORKER}
        page = self.tool("orbit_agent_context", args)["_meta"]["agentContext"]
        self.assertEqual([m["at"] for m in page["messages"]], list(range(2, 42)))
        older = self.tool("orbit_agent_context", dict(args, before=page["before"]))["_meta"]["agentContext"]
        self.assertEqual([m["at"] for m in older["messages"]], [0, 1])
        self.assertIsNone(older["before"])

    def test_unreadable_task_store_does_not_break_dashboard(self):
        folder = self.home / "orbit"
        folder.mkdir()
        (folder / "teamwork.db").write_bytes(b"invalid database")
        result = self.call(thread=MAIN)[-1]
        self.assertTrue(result["structuredContent"]["partial"])
        self.assertEqual(len(result["structuredContent"]["agents"]), 3)
        data = result["_meta"]["orbit"]
        self.assertTrue(data["sessions"][0]["tasksUnavailable"])
        self.assertTrue(data["tasksUnavailable"])
        self.assertFalse(data["historyUnavailable"])
        (self.home / "thread_history_1.sqlite").rename(self.home / "unavailable")
        both = self.call(thread=MAIN)[-1]["_meta"]["orbit"]
        self.assertTrue(both["tasksUnavailable"])
        self.assertTrue(both["historyUnavailable"])

    def test_live_tasks_follow_session_and_exclude_private_fields(self):
        # Each call starts a new process, like agents opening their own stdio transport.
        self.env["CODEX_THREAD_ID"] = OTHER
        team = self.tool("orbit_team_start", {}, threadId=MAIN)["structuredContent"]["team"]
        task = {"team": team, "id": "api", "owner": "/root/backend", "title": "Check export formatting",
                "scope": "api/export.py", "status": "running"}
        self.tool("orbit_task_set", task)
        self.tool("orbit_decision_add", {"team": team, "author": "/root", "text": "PRIVATE-DECISION"})
        self.tool("orbit_reserve", {"team": team, "owner": task["owner"], "path": "PRIVATE-RESERVATION"})
        read = self.tool("orbit_team_read", {"team": team})["structuredContent"]
        self.assertEqual(read["tasks"][0]["title"], task["title"])
        for result in (self.tool("orbit_open_panel", {}, threadId=MAIN), self.call(thread=MAIN)[-1]):
            self.assertNotIn("PRIVATE-", json.dumps(result))
            self.assertNotIn(team, json.dumps(result))
            self.assertNotIn(task["title"], json.dumps(result["structuredContent"]))
            summary, = result["_meta"]["orbit"]["sessions"][0]["tasks"]
            self.assertEqual(summary["title"], task["title"])
            self.assertEqual(summary["owner"], task["owner"])
        snapshot = self.home / "tasks.html"
        self.invoke("--project", str(self.project), "--thread", MAIN, "--snapshot", str(snapshot))
        self.assertNotIn(task["title"], snapshot.read_text(encoding="utf-8"))
        self.tool("orbit_team_start", {}, threadId=MAIN)
        self.assertEqual(self.call(thread=MAIN)[-1]["_meta"]["orbit"]["sessions"][0]["tasks"], [])

    def test_manual_thread_entry(self):
        tools = self.call()[1]["tools"]
        panel = next(t for t in tools if t["name"] == "orbit_open_panel")
        self.assertEqual(panel["_meta"]["openai/ui"]["entrypoints"], [{"type": "thread"}])
        self.assertEqual(panel["inputSchema"]["properties"], {})
        self.env["CODEX_THREAD_ID"] = OTHER
        def open_panel(thread):
            return self.tool(panel["name"], {}, threadId=thread)["_meta"]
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
        self.assertEqual(session["undirectedInteractions"], 0)
        self.assertTrue(all("agentPath" not in a for a in session["agents"]))
        self.assertEqual(session["agents"][0]["context"], {"used": 30, "limit": 100, "estimate": True})
        self.assertEqual(session["agents"][0]["usage"], {"input": 110, "output": 15, "cached": 80, "reasoning": 5})
        self.assertIsNone(session["agents"][2]["usage"])
        self.assertTrue(all(a["files"]["antigravity"]["status"] == "Current" for a in data["library"]["records"]))

    def test_native_agent_paths_and_undirected_interactions(self):
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db, db:
            db.execute("ALTER TABLE threads ADD COLUMN agent_path TEXT")
            db.executemany("UPDATE threads SET agent_path=? WHERE id=?",
                           [("/root/api", LEAD), ("/root/api/schema", WORKER)])
        with closing(sqlite3.connect(self.home / "thread_history_1.sqlite")) as db, db:
            for parent, child, kind in [(MAIN, LEAD, "interacted"), (LEAD, WORKER, "interacted"),
                                        (LEAD, WORKER, "completed"), (LEAD, OTHER, "interacted")]:
                body = {"kind": kind, "agentThreadId": child, "prompt": "PRIVATE-BODY"}
                db.execute("INSERT INTO thread_items VALUES (?, 'subAgentActivity', 1400, NULL, ?)",
                           (parent, json.dumps(body)))
        result = self.call()[-1]
        session, = result["_meta"]["orbit"]["sessions"]
        self.assertEqual([a.get("agentPath") for a in session["agents"]], [None, "/root/api", "/root/api/schema"])
        self.assertEqual(session["undirectedInteractions"], 2)
        self.assertEqual(result["structuredContent"]["undirectedInteractions"], 2)
        self.assertEqual(session["messages"], [{"at": 1300, "from": LEAD, "to": WORKER, "kind": "Message"}])
        self.assertEqual(sum(item[2] == "interact" for item in session["log"]), 2)

    def test_latest_turn_controls_status_even_when_edge_is_open(self):
        def statuses():
            return [a["status"] for a in self.call()[-1]["structuredContent"]["agents"]]
        history = self.home / "thread_history_1.sqlite"
        self.assertEqual(statuses(), ["unknown"] * 3)
        with closing(sqlite3.connect(history)) as db, db:
            db.executemany("INSERT INTO thread_turns VALUES (?,?,?,?,?)", [
                (MAIN, 2, None, "inProgress", 1),
                (WORKER, 4, None, "inProgress", 3),
                (WORKER, 4, 4, "completed", 2),
                (LEAD, 1, 4, "completed", 1),
            ])
        self.assertEqual(statuses(), ["working", "completed", "working"])
        with closing(sqlite3.connect(history)) as db, db:
            db.execute("UPDATE thread_turns SET completed_at=5, status='failed' WHERE thread_id=? AND rollout_ordinal=3", (WORKER,))
            db.execute("INSERT INTO thread_turns VALUES (?, 6, 7, 'interrupted', 2)", (LEAD,))
        self.assertEqual(statuses(), ["working", "interrupted", "failed"])
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db, db:
            db.execute("UPDATE thread_spawn_edges SET status='closed' WHERE child_thread_id=?", (LEAD,))
        self.assertEqual(statuses(), ["working", "closed", "failed"])

    def test_parent_lifecycle_reconciles_missing_or_stale_turns(self):
        history = self.home / "thread_history_1.sqlite"

        def status():
            return self.call()[-1]["structuredContent"]["agents"][2]["status"]

        def marker(kind, ms, parent=LEAD):
            body = json.dumps({"kind": kind, "agentThreadId": WORKER})
            with closing(sqlite3.connect(history)) as db, db:
                db.execute("INSERT INTO thread_items VALUES (?, 'subAgentActivity', ?, ?, ?)",
                           (parent, ms, ms, body))

        marker("started", 1900)
        self.assertEqual(status(), "unknown")
        marker("completed", 3200)
        marker("interrupted", 4000, MAIN)  # The grandparent is not the direct owner.
        marker("interacted", 5000)
        self.assertEqual(status(), "completed")
        with closing(sqlite3.connect(history)) as db, db:
            db.execute("INSERT INTO thread_turns VALUES (?, 1, NULL, 'inProgress', 1)", (WORKER,))
        self.assertEqual(status(), "completed")
        with closing(sqlite3.connect(history)) as db, db:
            db.execute("UPDATE thread_turns SET completed_at=3, status='completed'")
        self.assertEqual(status(), "completed")
        marker("started", 4100)
        self.assertEqual(status(), "unknown")
        with closing(sqlite3.connect(history)) as db, db:
            db.execute("INSERT INTO thread_turns VALUES (?, 4, NULL, 'inProgress', 2)", (WORKER,))
        self.assertEqual(status(), "working")
        marker("interrupted", 4800)
        self.assertEqual(status(), "unknown")  # Same second, ordering across threads is ambiguous.
        marker("interrupted", 5200)
        marker("completed", 5100)  # Late delivery of an older event.
        self.assertEqual(status(), "interrupted")
        marker("started", 5200)
        self.assertEqual(status(), "unknown")
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db, db:
            db.execute("UPDATE thread_spawn_edges SET status='closed' WHERE child_thread_id=?", (WORKER,))
        self.assertEqual(status(), "closed")

    def test_legacy_status_columns_are_optional(self):
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db, db:
            db.execute("ALTER TABLE thread_spawn_edges DROP COLUMN status")
        with closing(sqlite3.connect(self.home / "thread_history_1.sqlite")) as db, db:
            db.execute("ALTER TABLE thread_turns DROP COLUMN rollout_ordinal")
            db.executemany("INSERT INTO thread_turns VALUES (?,?,?,?)", [
                (LEAD, 4, None, "inProgress"), (LEAD, 1, 2, "completed"),
                (WORKER, 1, 2, "inProgress"),
            ])
        agents = self.call()[-1]["structuredContent"]["agents"]
        self.assertEqual([a["status"] for a in agents], ["unknown", "working", "unknown"])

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
        result = self.call()[-1]
        summary = result["structuredContent"]
        self.assertTrue(result["_meta"]["orbit"]["historyUnavailable"])
        self.assertFalse(result["_meta"]["orbit"]["tasksUnavailable"])
        self.assertIsNone(summary["focus"])
        self.assertTrue(summary["partial"])
        self.assertEqual(summary["agents"], [])
        error = self.call(thread="invalid")[-1]
        self.assertTrue(error["isError"])
        self.assertEqual(error["_meta"]["scope"], {"project": str(self.project), "thread": "invalid"})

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
