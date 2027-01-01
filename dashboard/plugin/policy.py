"""Orbit delegation preferences. Read personal defaults only from the Codex home."""

import os
from pathlib import Path
import re
from threading import Lock
import tomllib

from orbit_runtime import sessions_enabled

RUNTIMES = ("native", "session")
DEFAULT_MODEL = "gpt-6.3-astra"
_ceilings = {}
_settings_lock = Lock()


def _table(value, field, keys):
    if not isinstance(value, dict) or value.keys() - set(keys):
        raise ValueError(f"{field}: use a table containing only {', '.join(keys)}.")
    return value


def _count(value, field, minimum=0):
    if value is None and minimum == 0:
        return None
    if type(value) is not int or not minimum <= value <= 2**53 - 1:
        raise ValueError(f"{field}: use a safe integer of at least {minimum}.")
    return value


def _name(value):
    return isinstance(value, str) and value != "auto" and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,127}", value)


def _options(values, field, valid):
    if (not isinstance(values, list) or not values or not all(valid(item) for item in values)
            or len(set(values)) != len(values)):
        raise ValueError(f"{field}: supply a nonempty list of distinct allowed names.")
    return list(values)


def _choice(value, field, choices):
    if value not in choices:
        raise ValueError(f"{field}: choose one of {', '.join(choices)}.")
    return value


def normalize(raw):
    """Validate a complete revision or personal file. Never mutate the input."""
    _table(raw, "Settings", ("version", "limits", "models", "defaults", "worker", "leader", "advanced"))
    if type(raw.get("version")) is not int or raw["version"] != 1:
        raise ValueError("version: set the integer version to 1.")

    limits = _table(raw.get("limits", {}), "limits", ("workers", "parallel_workers", "session_turns", "runtimes"))
    turns = limits.get("session_turns")
    routes = list(RUNTIMES) if sessions_enabled() else ["native"]
    worker = raw.get("worker")
    if isinstance(worker, dict) and worker.get("runtime") == "session":
        routes = list(RUNTIMES)  # Preserve explicit preferences while Session tools are off.
    limits = {
        "workers": _count(limits.get("workers"), "limits.workers"),
        "parallel_workers": _count(limits.get("parallel_workers"), "limits.parallel_workers"),
        "session_turns": None if turns is None else _count(turns, "limits.session_turns", 1),
        "runtimes": _options(limits.get("runtimes", routes), "limits.runtimes", lambda v: v in RUNTIMES),
    }
    allowed = raw.get("models", {})
    if not isinstance(allowed, dict) or not all(_name(model) for model in allowed):
        raise ValueError('models: use quoted model tables with exact model IDs.')
    models = {}
    for model, entry in allowed.items():
        _table(entry, "models.<id>", ("efforts",))
        models[model] = {}
        if "efforts" in entry:
            models[model]["efforts"] = _options(entry["efforts"], "models.<id>.efforts", _name)

    result = {"version": 1, "limits": limits, "models": models}
    for role in ("defaults", "worker", "leader"):
        keys = ("model", "effort", "runtime") if role == "worker" else ("model", "effort")
        prefs = dict(_table(raw.get(role, {}), role, keys))
        if role == "defaults":
            prefs = {"model": "auto", "effort": "auto", **prefs}
        if role == "worker":
            prefs["runtime"] = _choice(prefs.get("runtime", "auto"), "worker.runtime", ["auto", *limits["runtimes"]])
        # Preserve omitted role fields. Explicit "auto" clears the corresponding shared preference.
        result[role] = prefs
        model = prefs.get("model", result["defaults"]["model"])
        effort = prefs.get("effort", result["defaults"]["effort"])
        if model != "auto" and (not _name(model) or (models and model not in models)):
            raise ValueError(f"{role}.model: choose an allowed model or auto.")
        candidates = (models.values() if model == "auto" else [models.get(model, {})]) or [{}]
        if effort != "auto" and (not _name(effort) or not any(
                "efforts" not in entry or effort in entry["efforts"] for entry in candidates)):
            raise ValueError(f"{role}.effort: choose an effort allowed for the selected model or auto.")

    advanced = _table(raw.get("advanced", {}), "advanced",
                      ("relay", "native_context", "max_followups", "independent_review"))
    result["advanced"] = {
        "relay": _choice(advanced.get("relay", "full"), "advanced.relay", ("full", "excerpts", "off")),
        "native_context": _choice(advanced.get("native_context", "auto"), "advanced.native_context", ("auto", "fresh")),
        "max_followups": _count(advanced.get("max_followups"), "advanced.max_followups"),
        "independent_review": _choice(advanced.get("independent_review", "auto"),
                                      "advanced.independent_review", ("auto", "prefer")),
    }
    return result


def _personal(home):
    try:
        with (Path(home) / "orbit" / "settings.toml").open("rb") as stream:
            return tomllib.load(stream)
    except FileNotFoundError:
        return {"version": 1}
    except OSError:
        raise ValueError("Cannot read Orbit settings.toml. Check file access.") from None
    except (ValueError, RecursionError):
        raise ValueError("Invalid Orbit settings.toml. Check UTF-8 and TOML syntax.") from None


def _environment_limit():
    value = os.environ.get("ORBIT_SESSION_LIMIT")
    if value is None:
        return None
    value = value.strip()
    try:
        return int(value) if value.isascii() and value.isdecimal() else 0
    except ValueError:
        return 0


def defaults(home):
    """Remember only process capacity, never a fallback for a new activation."""
    key = Path(home).absolute()
    with _settings_lock:
        raw = _personal(home)
        limits = raw.get("limits", {})
        cap = limits.get("session_turns") if isinstance(limits, dict) else None
        try:
            settings = normalize(raw)
        except ValueError:
            # A readable tighter ceiling still applies if another field is broken.
            if key in _ceilings and type(cap) is int and 0 < cap <= 2**53 - 1:
                prior = _ceilings[key]
                _ceilings[key] = cap if prior is None else min(cap, prior)
            raise
        _ceilings[key] = cap
        return settings


def session_limit(home):
    """Return the tighter explicit ceiling, None for no cap, or zero for invalid settings."""
    try:
        defaults(home)
    except ValueError:
        # Existing Coordinators can keep working with the last verified ceiling.
        pass
    configured = _ceilings.get(Path(home).absolute(), 0)
    ceiling = _environment_limit()
    if ceiling is None:
        return configured
    return ceiling if configured is None else min(ceiling, configured)
