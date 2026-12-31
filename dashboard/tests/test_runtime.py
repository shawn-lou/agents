"""Exercise stdio interpreter selection without network access, pip or a live SDK."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import venv

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"
sys.path.insert(0, str(PLUGIN))
import orbit_runtime
from session_sdk import SDK_VERSION


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = root / "Codex Home"
        self.venv = self.home / "orbit" / "venv"
        self.local = root / "Local AppData"
        self.env = dict(os.environ, CODEX_HOME=str(self.home), LOCALAPPDATA=str(self.local))
        for key in ("ORBIT_SESSIONS", "VIRTUAL_ENV", "PYTHONPATH"):
            self.env.pop(key, None)
        self.plugin = shutil.copytree(PLUGIN, root / "Installed Plugin")
        # Observe the interpreter that imports the server, independently of SDK probes.
        with (self.plugin / "delegation_api.py").open("a", encoding="utf-8") as module:
            module.write("\nimport sys\nfrom pathlib import Path\n"
                         "Path(__file__).with_name('prefix').write_text(sys.prefix, encoding='utf-8')\n")

    def environment(self, path):
        venv.EnvBuilder(with_pip=False, symlinks=os.name != "nt").create(path)
        python = path / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        site = subprocess.check_output(
            [str(python), "-I", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
            text=True, env=self.env, timeout=10).strip()
        metadata = Path(site) / f"openai_codex-{SDK_VERSION}.dist-info" / "METADATA"
        metadata.parent.mkdir()
        metadata.write_text(f"Name: openai-codex\nVersion: {SDK_VERSION}\n", encoding="utf-8")
        return python, metadata

    def discover(self, launcher=sys.executable):
        request = dict(jsonrpc="2.0", id=1, method="tools/list", params={})
        result = subprocess.run(
            [str(launcher), "-B", "./orbit.py", "--stdio"], cwd=self.plugin, env=self.env,
            input=json.dumps(request) + "\n", text=True, capture_output=True, check=True, timeout=10)
        tools = json.loads(result.stdout)["result"]["tools"]
        self.assertEqual(len(tools), 11 if self.env.get("ORBIT_SESSIONS") == "0" else 17)
        self.assertIn("orbit_get_dashboard", {item["name"] for item in tools})
        return Path((self.plugin / "prefix").read_text(encoding="utf-8")).resolve()

    def test_selects_compatible_environment_without_activation(self):
        python, metadata = self.environment(self.venv)
        self.assertEqual(self.discover(), self.venv.resolve())
        self.assertEqual(self.discover(python), self.venv.resolve())
        self.env["ORBIT_SESSIONS"] = "0"
        self.assertEqual(self.discover(), Path(sys.prefix).resolve())
        self.env.pop("ORBIT_SESSIONS")
        metadata.write_text("Name: openai-codex\nVersion: 0.0.1\n", encoding="utf-8")
        self.assertEqual(self.discover(), Path(sys.prefix).resolve())
        metadata.unlink()
        self.assertEqual(self.discover(), Path(sys.prefix).resolve())

    def test_default_home_and_incomplete_environment(self):
        self.env.pop("CODEX_HOME")
        self.env.update(HOME=str(self.local), USERPROFILE=str(self.local))
        default = self.local / ".codex" / "orbit" / "venv"
        self.assertEqual(self.discover(), Path(sys.prefix).resolve())
        self.assertFalse(default.exists())
        self.environment(default)
        self.assertEqual(self.discover(), default.resolve())
        (default / "pyvenv.cfg").unlink()
        self.assertEqual(self.discover(), Path(sys.prefix).resolve())

    def test_cli_help_keeps_original_interpreter(self):
        self.environment(self.venv)
        subprocess.run(
            [sys.executable, "-B", "./orbit.py", "--help"],
            cwd=self.plugin, env=self.env, capture_output=True, check=True, timeout=10)
        self.assertEqual(Path((self.plugin / "prefix").read_text(encoding="utf-8")).resolve(),
                         Path(sys.prefix).resolve())

    @unittest.skipUnless(os.name == "nt", "Windows legacy environment")
    def test_legacy_windows_environment_and_precedence(self):
        legacy = self.local / "Orbit" / "venv"
        self.environment(legacy)
        self.assertEqual(self.discover(), legacy.resolve())
        self.environment(self.venv)
        self.assertEqual(self.discover(), self.venv.resolve())

    def test_platform_search_order(self):
        with patch.dict(os.environ, LOCALAPPDATA=str(self.local)):
            self.assertEqual(list(orbit_runtime.interpreters(self.home, False)), [self.venv / "bin/python"])
            self.assertEqual(list(orbit_runtime.interpreters(self.home, True)), [
                self.venv / "Scripts/python.exe", self.local / "Orbit/venv/Scripts/python.exe"])
