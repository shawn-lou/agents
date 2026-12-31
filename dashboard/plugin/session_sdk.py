"""One read-only, ephemeral Codex session. The optional SDK loads on first use."""

from contextlib import ExitStack, suppress
import os
from pathlib import Path
import shutil
import tempfile
import threading
import tomllib

from collector import usage_from_record
from orbit_runtime import SDK_VERSION, sdk_installed
from policy import DEFAULT_MODEL as MODEL

TOOL = "orbit_assignment"
STOP_GRACE_SECONDS = 5
OFF = "apps plugins hooks shell_tool computer_use image_generation memories multi_agent multi_agent_v2 code_mode".split()


class WorkerError(RuntimeError):
    """A short operator-facing error that contains no SDK response or brief."""


def runtime_issue():
    """Check the isolated SDK environment without launching Codex."""
    if not shutil.which("codex"):
        return "Install the Codex CLI and make codex available on Orbit's PATH."
    if sdk_installed():
        return None
    return f"Install openai-codex=={SDK_VERSION} in Orbit's Python environment."


def _deny(method, params):
    # SDK 0.180.0's default handler accepts file and command requests.
    if method in ("item/commandExecution/requestApproval", "item/fileChange/requestApproval"):
        return {"decision": "decline"}
    if method == "item/permissions/requestApproval":
        return {"permissions": {}, "scope": "turn"}
    if method == "item/tool/requestUserInput":
        return {"answers": {}}
    if method == "mcpServer/elicitation/request":
        return {"action": "decline", "content": None, "_meta": None}
    raise ValueError("Unexpected server request")


def _overrides():
    # Empty TOML tables merge with configured servers. Disable each by name.
    path = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "config.toml"
    servers = tomllib.loads(path.read_text(encoding="utf-8")).get("mcp_servers", {}) if path.exists() else {}
    return (
        'web_search="disabled"', "notify=[]", "agents.enabled=false",
        'sandbox_mode="read-only"', 'approval_policy="never"',
        *(f"features.{feature}=false" for feature in OFF),
        *(f"mcp_servers.{name}.enabled=false" for name in servers),
    )


def _interrupt(turn):
    # A simultaneous completion may win. Only the turn result confirms the outcome.
    with suppress(Exception):
        turn.interrupt()


def _select_effort(model_info, requested, allowed):
    if requested is None and allowed is None:
        return None  # Leave the user's configured default intact.
    choices = [item.reasoning_effort for item in model_info.supported_reasoning_efforts
               if allowed is None or item.reasoning_effort in allowed]
    if requested is not None:
        if requested not in choices:
            raise WorkerError("The requested reasoning effort is unavailable for this model or assignment.")
        return requested
    if not choices:
        raise WorkerError("This model supports none of the permitted reasoning efforts.")
    default = model_info.default_reasoning_effort
    return default if default in choices else choices[0]


def _model_info(client, model):
    from openai_codex.generated.v2_all import ConfigRequirementsReadResponse, ModelListResponse

    policy = client.request("configRequirements/read", {}, response_model=ConfigRequirementsReadResponse)
    if policy.requirements:
        providers = policy.requirements.allowed_model_providers
        if providers is not None and "openai" not in providers:
            raise WorkerError("The OpenAI provider is unavailable under this Codex policy.")
    params = {"modelProvider": "openai"}
    seen = set()
    while True:
        page = client.request("model/list", params.copy(), response_model=ModelListResponse)
        for entry in page.data:
            if entry.model == model:
                return entry
        if not page.next_cursor or page.next_cursor in seen:
            raise WorkerError("The requested model is unavailable in the OpenAI model catalog.")
        seen.add(page.next_cursor)
        params["cursor"] = page.next_cursor


class Worker:
    def __init__(self, model=None, effort=None, allowed_efforts=None):
        self.model = MODEL if model is None else model
        self.effort = effort
        self.allowed_efforts = None if allowed_efforts is None else tuple(allowed_efforts)
        self.observed_model = self.observed_effort = None
        self.readings = (None, None)
        self.dispatched = self.terminal = False
        self.thread_id = None
        self._thread = self._turn = None
        self._lock = threading.Lock()
        self._running = self._stop = self._closed = False
        self._deadline = None
        self._expired = False
        self._resources = ExitStack()

    def prepare(self):
        # The manager calls this under its lock before publishing a new running turn.
        with self._lock:
            if self._closed or self._running:
                raise WorkerError("Worker unavailable for another turn.")
            self.dispatched = self.terminal = False
            issue = runtime_issue()
            if issue:
                raise WorkerError(issue)
            self._stop = False

    def _open(self):
        from openai_codex import CodexConfig, Thread, __version__
        from openai_codex.client import CodexClient
        from openai_codex.generated.v2_all import ConfigReadResponse, ListMcpServerStatusResponse

        binary = shutil.which("codex")
        if not binary or __version__ != SDK_VERSION:
            raise WorkerError(f"Session Worker requires codex on PATH and openai-codex=={SDK_VERSION}.")
        with ExitStack() as resources:
            cwd = resources.enter_context(tempfile.TemporaryDirectory(prefix="orbit-session-"))
            cfg = CodexConfig(codex_bin=binary, cwd=cwd, experimental_api=False,
                              config_overrides=_overrides())
            client = resources.enter_context(CodexClient(cfg, approval_handler=_deny))
            with self._lock:
                if self._closed or self._stop:
                    return
                self._resources = resources.pop_all()
            client.initialize()
            effective = client.request("config/read", {"cwd": cwd}, response_model=ConfigReadResponse)
            settings = effective.config.model_dump(mode="json")
            status = client.request("mcpServerStatus/list", {}, response_model=ListMcpServerStatusResponse)
            if (settings["agents"]["enabled"] is not False or settings["web_search"] != "disabled"
                    or settings["notify"] or any(settings["features"].get(f) is not False for f in OFF)
                    or any(s.get("enabled", True) for s in settings.get("mcp_servers", {}).values())
                    or status.next_cursor or any(s.tools for s in status.data)):
                raise WorkerError("Cannot confirm that external tools are disabled.")
            model_info = _model_info(client, self.model)
            effort = _select_effort(model_info, self.effort, self.allowed_efforts)
            options = {} if effort is None else {"config": {"model_reasoning_effort": effort}}
            opened = client.thread_start(dict(cwd=cwd, model=self.model, modelProvider="openai", ephemeral=True,
                                              sandbox="read-only", approvalPolicy="never",
                                              approvalsReviewer="user", **options))
            data = opened.model_dump(mode="json", by_alias=True)
            self.observed_model = opened.model
            self.observed_effort = data["reasoningEffort"]
            if (data["sandbox"] != {"type": "readOnly", "networkAccess": False}
                    or data["approvalPolicy"] != "never" or data["approvalsReviewer"] != "user"
                    or data["cwd"] != cwd or opened.model != self.model or opened.model_provider != "openai"
                    or (effort is not None and self.observed_effort != effort)
                    or opened.instruction_sources or not opened.thread.ephemeral or opened.thread.turns):
                raise WorkerError("Cannot confirm the requested model, effort and read-only session policy.")
            self.thread_id = opened.thread.id
            self._thread = Thread(client, self.thread_id)
            self._cwd = Path(cwd)

    def run(self, message):
        with self._lock:
            if self._closed or self._running or not isinstance(message, str) or not message.strip():
                raise WorkerError("Session unavailable or empty assignment.")
            self.dispatched = self.terminal = False
            self._running = True
        error = None
        try:
            result = self._execute(message)
        except ImportError:
            error = WorkerError(f"Session Worker requires openai-codex=={SDK_VERSION}.")
        except WorkerError as exc:
            error = exc
        except Exception:
            error = WorkerError("Session startup or turn failed. Check the Codex login and connection.")
        finally:
            with self._lock:
                if self._deadline:
                    self._deadline.cancel()
                    self._deadline = None
                if self._expired:
                    error = WorkerError("Stop timed out. Disconnect requested. Turn outcome unknown.")
                self._turn = None
                self._running = self._stop = False
        if error:
            self.close()
            raise error
        return result

    def _execute(self, message):
        if not self._stop and self._thread is None:
            self._open()
        if self._stop:
            return {"status": "interrupted", "turn": None, "answer": ""}
        from openai_codex import ExternalMessage

        # ExternalMessage joins an active turn. Only submit to our idle thread.
        state = self._thread.read().thread
        if state.id != self.thread_id or state.status.root.type != "idle":
            raise WorkerError("Cannot confirm that the Worker thread is idle.")
        if (state.model_provider != "openai" or state.model != self.observed_model
                or state.reasoning_effort != self.observed_effort):
            raise WorkerError("The Worker model or effort changed. Use a new assignment.")
        brief = ExternalMessage(tool_name=TOOL, content=message)
        with self._lock:
            if self._stop:
                return {"status": "interrupted", "turn": None, "answer": ""}
            self.dispatched = True
        turn = self._thread.turn(brief)
        with self._lock:
            self._turn = turn
            stopped = self._stop
        if stopped:
            _interrupt(turn)
        return self._collect(turn)

    def _record_usage(self, turn, payload):
        # Replace cumulative thread totals, including earlier turns. Malformed
        # telemetry must neither interrupt a turn nor erase a valid reading.
        with suppress(AttributeError, TypeError, ValueError):
            if payload.turn_id != turn.id or payload.thread_id != self.thread_id:
                return
            usage = payload.token_usage
            totals, context = usage_from_record({
                "total_token_usage": vars(usage.total),
                "last_token_usage": vars(usage.last),
                "model_context_window": getattr(usage, "model_context_window", None),
            })
            if all(n is not None for n in totals.values()):
                self.readings = totals, context

    def _collect(self, turn):
        # The SDK's turn.run() drops model/rerouted events from the collected result.
        from openai_codex.generated.v2_all import MessagePhase

        result = None
        rerouted = False
        items = []
        for event in turn.stream():
            payload = event.payload
            if event.method == "thread/tokenUsage/updated":
                self._record_usage(turn, payload)
                continue
            if event.method == "model/rerouted":
                self.observed_model = getattr(payload, "to_model", None)
                rerouted = True
                self.interrupt()  # Drain the matching terminal event within the stop grace period.
            if event.method == "item/completed":
                if payload.turn_id != turn.id or payload.thread_id != self.thread_id:
                    raise WorkerError("Unexpected Worker response identity.")
                items.append(payload.item.root)
            if event.method == "turn/completed":
                if payload.thread_id != self.thread_id or payload.turn.id != turn.id:
                    raise WorkerError("Unexpected Worker response identity.")
                result = payload.turn
                self.terminal = result.status.value in {"completed", "failed", "interrupted"}
        if rerouted:
            raise WorkerError("Codex rerouted the Worker. The answer cannot be accepted.")
        if not self.terminal or any(self._cwd.iterdir()):
            raise WorkerError("Unexpected turn identity or workspace changes.")
        if result.status.value == "interrupted":
            return {"status": "interrupted", "turn": turn.id, "answer": ""}
        messages = [i for i in reversed(items) if i.type == "agentMessage"]
        answer = next((i.text for phase in (MessagePhase.final_answer, None)
                       for i in messages if i.phase == phase), None)
        if (result.status.value != "completed" or not answer
                or [i.name for i in items if i.type == "functionCallOutput"] != [TOOL]
                or any(i.type not in {"functionCallOutput", "agentMessage", "reasoning"} for i in items)):
            raise WorkerError("Cannot verify the assignment source and final answer.")
        return {"status": "completed", "turn": turn.id, "answer": answer}

    def interrupt(self):
        with self._lock:
            if self._closed or self._stop:
                return False
            self._stop = True
            turn = self._turn
            if self._running:
                self._deadline = threading.Timer(STOP_GRACE_SECONDS, self._disconnect)
                self._deadline.daemon = True
                self._deadline.start()
        if turn:
            threading.Thread(target=_interrupt, args=(turn,), daemon=True).start()
        return True

    def _disconnect(self):
        # Timer cancellation can race with a follow-up. Only close our own run.
        with self._lock:
            if self._closed or self._deadline is not threading.current_thread():
                return
            self._closed = self._expired = True
        self._resources.close()

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = self._stop = True
        self._resources.close()
