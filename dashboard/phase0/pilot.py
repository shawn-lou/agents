# /// script
# requires-python = ">=3.11"
# dependencies = ["openai-codex==0.180.0"]
# ///
"""Run one synthetic, read-only Codex SDK experiment outside the Orbit plugin."""

import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import time
import tomllib

BRIEF = (
    "Inspect these export rows (row,record_id,destination): 1,A,west | 2,B,west | "
    "3,A,east | 4,A,west. Duplicate means same record_id and destination. Return JSON "
    "only with keys duplicate_rows (all matching row numbers in ascending order), "
    "record_id, destination. Do not edit anything."
)
TOOL = "orbit_fixture"
EXPECTED = {"duplicate_rows": [1, 4], "record_id": "A", "destination": "west"}
MODEL = "gpt-6.3-astra"
OFF = "apps plugins hooks shell_tool computer_use image_generation memories multi_agent multi_agent_v2 code_mode".split()


def deny(method, params):
    # The pinned SDK's default client handler accepts file and command requests.
    if method in ("item/commandExecution/requestApproval", "item/fileChange/requestApproval"):
        return {"decision": "decline"}
    if method == "item/permissions/requestApproval":
        return {"permissions": {}, "scope": "turn"}
    if method == "item/tool/requestUserInput":
        return {"answers": {}}
    if method == "mcpServer/elicitation/request":
        return {"action": "decline", "content": None, "_meta": None}
    raise ValueError("Unexpected server request")


def check_policy(start, cwd):
    if not (
        start.get("sandbox") == {"type": "readOnly", "networkAccess": False}
        and start.get("approvalPolicy") == "never"
        and start.get("approvalsReviewer") == "user"
        and start.get("cwd") == cwd
        and start.get("thread", {}).get("status", {}).get("type") == "idle"
        and not start["thread"].get("turns")
    ):
        raise ValueError("Unexpected effective policy or thread state")


def check_result(items, answer):
    outputs = [i for i in items if i["type"] == "functionCallOutput"]
    if (len(outputs) != 1 or outputs[0].get("name") != TOOL
            or any(i["type"] not in {"functionCallOutput", "reasoning", "agentMessage"} for i in items)):
        raise ValueError("Unexpected provenance or tool activity")
    value = json.loads(answer)
    if value != EXPECTED or any(type(n) is not int for n in value["duplicate_rows"]):
        raise ValueError("Unexpected duplicate finding")
    return value


def main():
    from openai_codex import CodexConfig, ExternalMessage, Thread, __version__
    from openai_codex.client import CodexClient
    from openai_codex.generated.v2_all import ConfigReadResponse, ListMcpServerStatusResponse

    # An empty TOML table merges with configured servers. Disable each by name.
    config = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "config.toml"
    servers = tomllib.loads(config.read_text(encoding="utf-8")).get("mcp_servers", {}) if config.exists() else {}
    overrides = (
        'web_search="disabled"', "notify=[]", "agents.enabled=false",
        'sandbox_mode="read-only"', 'approval_policy="never"',
        *(f"features.{feature}=false" for feature in OFF),
        *(f"mcp_servers.{name}.enabled=false" for name in servers),
    )
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="orbit-pilot-") as cwd:
        cfg = CodexConfig(codex_bin=shutil.which("codex"), cwd=cwd, experimental_api=False,
                          config_overrides=overrides)
        if not cfg.codex_bin:
            raise ValueError("Install the Codex CLI first")
        with CodexClient(cfg, approval_handler=deny) as client:
            runtime = client.initialize().userAgent.split(" (")[0]
            effective = client.request("config/read", {"cwd": cwd}, response_model=ConfigReadResponse).config
            settings = effective.model_dump(mode="json")
            status = client.request("mcpServerStatus/list", {}, response_model=ListMcpServerStatusResponse)
            if (settings["agents"]["enabled"] is not False or settings["web_search"] != "disabled"
                    or settings["notify"] or any(settings["features"].get(f) is not False for f in OFF)
                    or any(s.get("enabled", True) for s in settings.get("mcp_servers", {}).values())
                    or status.next_cursor or any(s.tools for s in status.data)):
                raise ValueError("Side tools are still enabled")
            opened = client.thread_start(dict(cwd=cwd, model=MODEL, ephemeral=True,
                                              sandbox="read-only", approvalPolicy="never",
                                              approvalsReviewer="user"))
            check_policy(opened.model_dump(mode="json", by_alias=True), cwd)
            if opened.model != MODEL or opened.model_provider != "openai" or opened.instruction_sources:
                raise ValueError("Unexpected model, provider or instruction sources")
            thread = Thread(client, opened.thread.id)
            print(f"SDK {__version__}, {runtime}, {MODEL}, thread {thread.id}, preflight passed", flush=True)
            turn = thread.turn(ExternalMessage(tool_name=TOOL, content=BRIEF))
            deadline = threading.Timer(90, turn.interrupt)
            deadline.start()
            try:
                result = turn.run()
            finally:
                deadline.cancel()
            if result.status.value != "completed" or any(Path(cwd).iterdir()):
                raise ValueError("Turn incomplete or workspace changed")
            items = [item.model_dump(mode="json", by_alias=True) for item in result.items]
            finding = check_result(items, result.final_response)
            print(json.dumps(dict(turn=result.id, seconds=round(time.monotonic() - start, 2),
                                  items=[i["type"] for i in items], finding=finding)))


if __name__ == "__main__":
    main()
