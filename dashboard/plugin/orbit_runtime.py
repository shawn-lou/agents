"""Select Orbit's optional session interpreter without activating a shell."""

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


def sdk_installed():
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("openai-codex") == SDK_VERSION
    except (PackageNotFoundError, OSError, UnicodeError):
        return False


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
            probe = subprocess.run(
                [python, "-B", __file__, venv], timeout=3, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if probe.returncode:
                continue
            args = [str(python), "-B", *sys.argv]
            if os.name == "nt":
                # Windows exec does not keep the original MCP process alive.
                raise SystemExit(subprocess.call(args))
            os.execv(python, args)
        except (OSError, subprocess.TimeoutExpired):
            continue


if __name__ == "__main__":
    # Only a child that will recognize its own prefix can pass this probe.
    if sys.version_info < (3, 11) or not Path(sys.argv[1]).samefile(sys.prefix) or not sdk_installed():
        sys.exit(1)
