"""Select Orbit's optional session interpreter without activating a shell."""

from functools import cache
import os
from pathlib import Path
import subprocess
import sys

SDK_VERSION = "0.180.0"


def interpreters(home: Path, windows: bool):
    venv = home / "orbit" / "venv"
    if windows:
        yield venv / "Scripts" / "python.exe"
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        if local.is_absolute():
            yield local / "Orbit" / "venv" / "Scripts" / "python.exe"
    else:
        yield venv / "bin" / "python"


def _probe(python, prefix):
    """Keep SDK imports, output and startup failures outside the MCP server."""
    try:
        result = subprocess.run(
            [python, "-B", __file__, prefix], timeout=3, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


@cache
def sdk_installed():
    """Check the running interpreter once, including when no dedicated venv exists."""
    return _probe(sys.executable, sys.prefix)


def _worker_imports():
    """Exercise the same imports as session_sdk.Worker without creating a client."""
    from importlib.metadata import version

    if version("openai-codex") != SDK_VERSION:
        return False
    from openai_codex import CodexConfig, ExternalMessage, Thread, __version__
    from openai_codex.client import CodexClient
    from openai_codex.generated.v2_all import (
        ConfigReadResponse, ConfigRequirementsReadResponse, ListMcpServerStatusResponse,
        MessagePhase, ModelListResponse,
    )

    return __version__ == SDK_VERSION


def select_runtime(home: Path):
    """Probe before replacing the server so stale environments don't break Native."""
    if os.environ.get("ORBIT_SESSIONS") == "0":
        return
    for python in interpreters(home, os.name == "nt"):
        venv = python.parent.parent
        try:
            if not python.is_absolute() or not (venv / "pyvenv.cfg").is_file() or not python.is_file():
                continue
            # A venv's executable can be a symlink to the bootstrap interpreter.
            if venv.samefile(sys.prefix):
                return
            if not _probe(python, venv):
                continue
            args = [str(python), "-B", *sys.argv]
            if os.name == "nt":
                # Windows exec does not keep the original MCP process alive.
                raise SystemExit(subprocess.call(args))
            os.execv(python, args)
        except OSError:
            continue


if __name__ == "__main__":
    # Only a child that will recognize its own prefix can pass this probe.
    if sys.version_info < (3, 11) or not Path(sys.argv[1]).samefile(sys.prefix):
        sys.exit(1)
    try:
        ready = _worker_imports()
    except SystemExit:  # An import that exits early did not finish the probe.
        ready = False
    sys.exit(0 if ready else 1)
