"""One App Server Worker using its host configuration and verified parent permissions."""

from contextlib import ExitStack, suppress
import os
import shutil
import threading

from approval_bridge import Approvals
from collector import usage_from_record, workspace_path
from orbit_runtime import SDK_VERSION, sdk_installed
from policy import DEFAULT_MODEL as MODEL

TOOL = "orbit_assignment"
STOP_GRACE_SECONDS = 5


class WorkerError(RuntimeError):
    """A short operator-facing error that contains no SDK response or brief."""


def runtime_issue():
    """Check the isolated SDK environment without launching Codex."""
    if not shutil.which("codex"):
        return "Install the Codex CLI and make codex available on Orbit's PATH."
    if sdk_installed():
        return None
    return f"Install a compatible SDK in Orbit's Python environment, e.g. openai-codex=={SDK_VERSION}."


def _thread_config(sandbox, effort):
    config = {} if effort is None else {"model_reasoning_effort": effort}
    # thread/start accepts a mode. Retain the parent mode's detailed settings
    # and verify the resulting policy before the thread receives any work.
    if sandbox["type"] == "workspaceWrite":
        config["sandbox_workspace_write"] = {
            "writable_roots": sandbox["writableRoots"],
            "network_access": sandbox["networkAccess"],
            "exclude_slash_tmp": sandbox["excludeSlashTmp"],
            "exclude_tmpdir_env_var": sandbox["excludeTmpdirEnvVar"],
        }
    return config


def _comparable(sandbox, cwd):
    if sandbox["type"] != "workspaceWrite":
        return sandbox
    # Codex drops the implicit workspace from its list of additional roots.
    roots = {workspace_path(root) for root in sandbox["writableRoots"]}
    return dict(sandbox, writableRoots=roots - {workspace_path(cwd)})


def _interrupt(turn):
    # A simultaneous completion may win. Only the turn result confirms the outcome.
    with suppress(Exception):
        turn.interrupt()


class Worker:
    def __init__(self, model=None, effort=None, allowed_efforts=None, *, policy=None):
        self.policy = policy
        self.approvals = Approvals()
        self.model = model
        self.effort = effort
        self.allowed_efforts = None if allowed_efforts is None else tuple(allowed_efforts)
        self.observed_model = self.observed_effort = self.observed_provider = None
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

    def _observe_selection(self, model, provider, effort):
        self.observed_model = model
        self.observed_provider = provider
        self.observed_effort = getattr(effort, "value", effort)
        if self.model is not None and self.model != model:
            raise WorkerError("The host did not select the requested Worker model.")
        if ((self.effort is not None and self.effort != self.observed_effort)
                or (self.allowed_efforts is not None and self.observed_effort not in self.allowed_efforts)):
            raise WorkerError("The host did not select an allowed Worker effort.")

    def _open(self):
        policy = self.policy
        if not policy:
            raise WorkerError("Missing verified Coordinator permissions.")
        from openai_codex import CodexConfig, Thread
        from openai_codex.client import CodexClient

        binary = shutil.which("codex")
        if not binary:
            raise WorkerError("Install the Codex CLI and make codex available on Orbit's PATH.")
        with ExitStack() as resources:
            cwd = policy["cwd"]
            # Granular approval policies require the experimental protocol in SDK 0.180.
            cfg = CodexConfig(codex_bin=binary, cwd=cwd, experimental_api=isinstance(policy["approvalPolicy"], dict))
            client = resources.enter_context(CodexClient(cfg, approval_handler=self.approvals))
            with self._lock:
                if self._closed or self._stop:
                    return
                self._resources = resources.pop_all()
            client.initialize()
            sandbox = policy["sandboxPolicy"]
            effort = self.effort
            if effort is None and self.allowed_efforts:
                effort = self.allowed_efforts[0]
            # Omit unset fields so the host can apply its provider, model, tools and effort.
            ephemeral = os.environ.get("ORBIT_SESSION_PERSIST") != "1"
            params = dict(cwd=cwd, ephemeral=ephemeral, sandbox=policy["sandbox"],
                          approvalPolicy=policy["approvalPolicy"], approvalsReviewer=policy["approvalsReviewer"])
            if self.model is not None:
                params["model"] = self.model
            if config := _thread_config(sandbox, effort):
                params["config"] = config
            opened = client.thread_start(params)
            data = opened.model_dump(mode="json", by_alias=True)
            self._observe_selection(opened.model, opened.model_provider, data["reasoningEffort"])
            if (_comparable(data["sandbox"], cwd) != _comparable(sandbox, cwd)
                    or data["approvalPolicy"] != policy["approvalPolicy"]
                    or data["approvalsReviewer"] != policy["approvalsReviewer"]
                    or workspace_path(data["cwd"]) != workspace_path(cwd)
                    or opened.thread.ephemeral != ephemeral):
                raise WorkerError("Cannot confirm the Coordinator permissions or thread persistence.")
            self.thread_id = opened.thread.id
            self._thread = Thread(client, self.thread_id)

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
            error = WorkerError(f"Install a compatible SDK such as openai-codex=={SDK_VERSION}.")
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
        self._observe_selection(state.model, state.model_provider, state.reasoning_effort)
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
        final, latest = [], ""
        result = None
        for event in turn.stream():
            payload = event.payload
            if event.method == "thread/tokenUsage/updated":
                self._record_usage(turn, payload)
            elif event.method == "model/rerouted":
                self.observed_model = getattr(payload, "to_model", None)
            elif event.method in ("item/started", "item/completed"):
                # Newer hosts can emit tool items unknown to the installed SDK.
                item = getattr(getattr(payload, "item", None), "root", None)
                if item is None:
                    continue
                if payload.turn_id != turn.id or payload.thread_id != self.thread_id:
                    raise WorkerError("Unexpected Worker response identity.")
                self.approvals.observe(event)
                if event.method == "item/completed" and item.type == "agentMessage":
                    latest = item.text
                    if getattr(item.phase, "value", item.phase) == "final_answer":
                        final.append(item.text)
            elif event.method == "turn/completed":
                if payload.thread_id != self.thread_id or payload.turn.id != turn.id:
                    raise WorkerError("Unexpected Worker response identity.")
                result = payload.turn
                self.terminal = result.status.value in {"completed", "failed", "interrupted"}
        if not self.terminal:
            raise WorkerError("Missing terminal Worker response.")
        if result.status.value == "failed":
            raise WorkerError("The App Server reported a failed Worker turn.")
        return {"status": result.status.value, "turn": turn.id, "answer": "\n".join(final) or latest}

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
        self.approvals.cancel()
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
        self.approvals.cancel()
        self._resources.close()
