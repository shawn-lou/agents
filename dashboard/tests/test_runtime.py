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
from orbit_runtime import SDK_VERSION


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = root / "Codex Home"
        self.venv = self.home / "orbit" / "venv"
        self.local = root / "Local AppData"
        self.env = dict(os.environ, CODEX_HOME=str(self.home), LOCALAPPDATA=str(self.local))
        for key in ("ORBIT_SESSIONS", "VIRTUAL_ENV", "PYTHONPATH"):
            self.env.pop(key, None)
        self.env["ORBIT_SESSIONS"] = "1"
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
        package = Path(site) / "openai_codex"
        package.mkdir()
        (package / "__init__.py").write_text(
            "CodexConfig = ExternalMessage = object\nclass Thread:\n    read = turn = object\n",
            encoding="utf-8")
        (package / "client.py").write_text(
            "class CodexClient:\n    initialize = thread_start = object\n", encoding="utf-8")
        return python, metadata

    def discover(self, launcher=sys.executable):
        request = dict(jsonrpc="2.0", id=1, method="tools/list", params={})
        result = subprocess.run(
            [str(launcher), "-B", "./orbit.py", "--stdio"], cwd=self.plugin, env=self.env,
            input=json.dumps(request) + "\n", text=True, capture_output=True, check=True, timeout=10)
        tools = json.loads(result.stdout)["result"]["tools"]
        self.assertEqual(len(tools), 17 if self.env.get("ORBIT_SESSIONS") == "1" else 11)
        self.assertIn("orbit_get_dashboard", {item["name"] for item in tools})
        return Path((self.plugin / "prefix").read_text(encoding="utf-8")).resolve()

    def test_selects_compatible_environment_without_activation(self):
        python, metadata = self.environment(self.venv)
        self.assertEqual(self.discover(), self.venv.resolve())
        self.assertEqual(self.discover(python), self.venv.resolve())
        metadata.write_text("Name: openai-codex\nVersion: 1.2.3\n", encoding="utf-8")
        self.assertEqual(self.discover(), self.venv.resolve())
        metadata.unlink()
        self.assertEqual(self.discover(), self.venv.resolve())

    def test_only_explicit_opt_in_probes_session_interpreters(self):
        self.environment(self.venv)
        self.env.pop("ORBIT_SESSIONS")
        for value in (None, "0", "true", "2"):
            if value is not None:
                self.env["ORBIT_SESSIONS"] = value
            with self.subTest(value=value), patch.dict(os.environ, self.env, clear=True), \
                    patch("orbit_runtime._probe") as probe:
                orbit_runtime.select_runtime(self.home)
                probe.assert_not_called()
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

    def test_broken_sdk_with_valid_metadata_falls_back_to_native(self):
        python, metadata = self.environment(self.venv)
        package = metadata.parent.parent / "openai_codex"
        for broken in ("raise SystemExit(0)",
                       "__version__ = '0.0.1'\nCodexConfig = ExternalMessage = Thread = object",
                       "print('SDK import failed')\nraise RuntimeError('broken dependency')"):
            (package / "__init__.py").write_text(broken, encoding="utf-8")
            self.assertEqual(self.discover(), Path(sys.prefix).resolve())
        shutil.rmtree(package)
        self.assertTrue(metadata.exists())
        self.assertEqual(self.discover(), Path(sys.prefix).resolve())
        self.assertFalse(orbit_runtime._probe(python, self.venv))

    def test_missing_worker_import_and_current_interpreter_readiness(self):
        python, metadata = self.environment(self.venv)
        (metadata.parent.parent / "openai_codex/client.py").unlink()
        self.assertEqual(self.discover(), Path(sys.prefix).resolve())
        result = subprocess.run(
            [python, "-B", "-c", "import orbit_runtime; print(orbit_runtime.sdk_installed())"],
            cwd=self.plugin, env=self.env, capture_output=True, text=True, check=True, timeout=10)
        self.assertEqual(result.stdout.strip(), "False")

    def test_slow_current_interpreter_probe_is_bounded_and_cached(self):
        self.addCleanup(orbit_runtime.sdk_installed.cache_clear)
        orbit_runtime.sdk_installed.cache_clear()
        with patch("orbit_runtime.subprocess.run", side_effect=subprocess.TimeoutExpired("probe", 3)) as run:
            self.assertFalse(orbit_runtime.sdk_installed())
            self.assertFalse(orbit_runtime.sdk_installed())
            run.assert_called_once()
            self.assertEqual(run.call_args.kwargs["timeout"], 3)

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
