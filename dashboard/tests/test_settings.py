"""Offline checks for personal defaults, saved revisions and activation boundaries."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
import coordinators
import policy


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.home / "orbit" / "settings.toml"
        self.root = str(uuid4())
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("ORBIT_SESSION_LIMIT", None)
        os.environ.pop("ORBIT_SESSIONS", None)

    def command(self, action, **args):
        return coordinators.command(self.home, self.root, dict(action=action, **args))

    def test_personal_defaults_and_shared_process_ceiling(self):
        defaults = policy.defaults(self.home)
        self.assertEqual(defaults["models"], {})
        self.assertEqual(defaults["limits"]["runtimes"], ["native"])
        self.assertIsNone(defaults["limits"]["session_turns"])
        self.assertIsNone(policy.session_limit(self.home))
        self.assertEqual(policy.normalize(defaults), defaults)
        self.assertIsNone(defaults["limits"]["workers"])
        self.assertFalse(self.file.parent.exists())
        os.environ["ORBIT_SESSION_LIMIT"] = "6"
        self.assertEqual(policy.session_limit(self.home), 6)
        self.file.parent.mkdir()
        self.file.write_text('''version = 1
[limits]
workers = 0
session_turns = 4
[models.review]
efforts = ["low", "high"]
[defaults]
model = "review"
effort = "high"
[worker]
effort = "auto"
''', encoding="utf-8")
        saved = policy.defaults(self.home)
        self.assertEqual(saved["limits"]["workers"], 0)
        self.assertEqual(saved["models"], {"review": {"efforts": ["low", "high"]}})
        self.assertEqual(saved["worker"]["effort"], "auto")
        self.assertNotIn("effort", saved["leader"])
        self.assertEqual(policy.session_limit(self.home), 4)
        os.environ["ORBIT_SESSION_LIMIT"] = "2"
        self.assertEqual(policy.session_limit(self.home), 2)
        self.file.write_text("version =", encoding="utf-8")
        with self.assertRaises(ValueError):
            policy.defaults(self.home)
        self.assertEqual(policy.session_limit(self.home), 2)
        other = self.home / "other"
        (other / "orbit").mkdir(parents=True)
        (other / "orbit" / "settings.toml").write_text("version =", encoding="utf-8")
        self.assertEqual(policy.session_limit(other), 0)
        os.environ["ORBIT_SESSION_LIMIT"] = "invalid"
        self.assertEqual(policy.session_limit(self.home), 0)

    def test_unrestricted_models_accept_preferences_and_opt_in_enables_both_routes(self):
        raw = dict(version=1, worker={"model": "other", "effort": "ultra"})
        self.assertEqual(policy.normalize(raw)["worker"]["model"], "other")
        self.assertEqual(policy.normalize({"version": 1, "limits": {"runtimes": ["session"]}})["limits"]["runtimes"],
                         ["session"])
        os.environ["ORBIT_SESSIONS"] = "1"
        self.assertEqual(policy.defaults(self.home)["limits"]["runtimes"], ["native", "session"])
        os.environ["ORBIT_SESSION_LIMIT"] = "0"
        self.assertEqual(policy.session_limit(self.home), 0)

    def test_invalid_preferences_cannot_expand_policy(self):
        for change in (
            dict(version=True), dict(tools=["all"]), dict(limits={"workers": False}),
            dict(limits={"parallel_workers": 1.5}), dict(limits={"session_turns": 0}),
            dict(limits={"runtimes": []}), dict(models={"model": {}}, worker={"model": "unlisted"}),
            dict(models={"example": {"efforts": []}}),
            dict(models={"example": {"efforts": ["low"]}}, worker={"effort": "high"}),
            dict(leader={"runtime": "session"}), dict(advanced={"max_followups": -1}),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                policy.normalize({"version": 1} | change)

    def test_activations_are_independent_and_switching_requires_the_same_root(self):
        first = self.command("init", request_id="first", label="Review")
        a = first["activation"]
        self.assertFalse(first["confirmed"])
        self.assertIsNone(first["applied"])
        self.assertEqual(self.command("init", request_id="first", label="Review"), first)
        with self.assertRaises(ValueError):
            self.command("init", request_id="first", label="Changed")
        with self.assertRaises(ValueError):
            self.command("turn", activation=a, revision=1)
        second = self.command("init", request_id="second")
        self.assertNotEqual(second["activation"], a)
        saved = self.command("save", activation=a, revision=1, settings=dict(version=1, limits={"workers": 2}))
        self.assertEqual(self.command("read"), second)
        self.assertEqual(len(coordinators.panel(self.home, self.root)["items"]), 2)
        with self.assertRaises(ValueError):
            self.command("confirm", activation=a, revision=2)
        with self.assertRaises(ValueError):
            coordinators.command(self.home, str(uuid4()), dict(action="switch", activation=a))
        self.assertEqual(self.command("switch", activation=a), saved)
        with self.assertRaises(ValueError):
            self.command("confirm", activation=a, revision=1)
        self.assertFalse(self.command("read")["confirmed"])

    def test_only_explicit_turn_applies_saved_limits_and_reset(self):
        self.file.parent.mkdir()
        self.file.write_text("version = 1\n[limits]\nworkers = 4\n", encoding="utf-8")
        key = self.command("init", request_id="first")["activation"]
        self.command("confirm", activation=key, revision=1)
        self.command("save", activation=key, revision=1, settings=dict(version=1, limits={"workers": 2}))
        self.assertEqual(self.command("read")["applied"]["limits"]["workers"], 4)
        applied = self.command("turn", activation=key, revision=2)
        self.assertEqual(applied["applied"]["limits"]["workers"], 2)
        reset = self.command("reset", activation=key, revision=2)
        self.assertEqual((reset["revision"], reset["applied_revision"]), (3, 2))
        self.assertEqual(reset["applied"]["limits"]["workers"], 2)
        self.assertEqual(reset["settings"]["limits"]["workers"], 4)
        with self.assertRaises(ValueError):
            self.command("turn", activation=key, revision=2)
        self.assertEqual(self.command("turn", activation=key, revision=3)["applied"]["limits"]["workers"], 4)

    def test_compare_and_swap_accepts_one_save_and_rejects_process_edits(self):
        key = self.command("init", request_id="first")["activation"]
        with self.assertRaises(ValueError):
            self.command("save", activation=key, revision=1, settings=dict(version=1, limits={"session_turns": 9}))

        def save(workers):
            try:
                return self.command("save", activation=key, revision=1,
                                    settings=dict(version=1, limits={"workers": workers}))
            except ValueError:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(save, (2, 4)))
        winner, = [item for item in results if item]
        self.assertEqual(self.command("read"), winner)
        self.assertEqual(winner["revision"], 2)
