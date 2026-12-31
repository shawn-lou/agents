"""Root-scoped Coordinator settings. Reads never create or advance an activation."""

from contextlib import closing
import json
from uuid import uuid4

from collector import read_only, thread_id
import policy
import teamwork


def _exists(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='coordinators'").fetchone()


def _find(db, root, activation=None):
    if not _exists(db):
        if activation is not None:
            raise ValueError("Unknown Coordinator for this conversation.")
        return None
    if activation is None:
        return db.execute("SELECT * FROM coordinators WHERE root=? AND current=1", (root,)).fetchone()
    row = db.execute("SELECT * FROM coordinators WHERE root=? AND activation=?", (root, activation)).fetchone()
    if not row:
        raise ValueError("Unknown Coordinator for this conversation.")
    return row


def _view(row):
    return {
        "activation": row["activation"], "label": row["label"], "revision": row["revision"],
        "confirmed": row["confirmed_revision"] is not None, "confirmed_revision": row["confirmed_revision"],
        "applied_revision": row["applied_revision"], "settings": json.loads(row["settings"]),
        "applied": json.loads(row["applied"]) if row["applied"] else None,
    }


def _result(row):
    if not row:
        return {}
    result = _view(row)
    if row["team"]:
        result["team"] = row["team"]
    return result


def panel(home, root):
    path = teamwork.database(home)
    root = thread_id(root)
    if not root or not path.is_file():
        return {}
    with closing(read_only(path)) as db:
        current = _find(db, root)
        if not current:
            return {}
        rows = db.execute("SELECT * FROM coordinators WHERE root=? ORDER BY rowid", (root,))
        items = [_view(row) for row in rows]
    try:
        defaults = policy.defaults(home)
    except ValueError:
        defaults = None  # An invalid personal file only disables reset and new activations.
    return {"current": current["activation"], "items": items, "defaults": defaults}


def team_for(home, root, activation):
    """Internal lookup for a scoped capacity preview. Keep handles out of the panel."""
    if not activation:
        raise ValueError("An explicit Coordinator activation is required.")
    with closing(read_only(teamwork.database(home))) as db:
        return _find(db, thread_id(root), activation)["team"]


def _switch(db, root, activation):
    db.execute("UPDATE coordinators SET current=0 WHERE root=? AND current=1", (root,))
    db.execute("UPDATE coordinators SET current=1 WHERE root=? AND activation=?", (root, activation))


def _init(db, home, root, args):
    db.execute("""CREATE TABLE IF NOT EXISTS coordinators (
        activation TEXT PRIMARY KEY, root TEXT NOT NULL, request_id TEXT NOT NULL, label TEXT NOT NULL,
        current INTEGER NOT NULL DEFAULT 0, revision INTEGER NOT NULL DEFAULT 1, settings TEXT NOT NULL,
        confirmed_revision INTEGER, applied_revision INTEGER, applied TEXT, team TEXT UNIQUE,
        UNIQUE(root,request_id))""")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS current_coordinator ON coordinators(root) WHERE current=1")
    old = db.execute("SELECT * FROM coordinators WHERE root=? AND request_id=?",
                     (root, args["request_id"])).fetchone()
    if old:
        if "label" in args and old["label"] != args["label"]:
            raise ValueError("Coordinator request ID already used with a different label.")
        return old  # A delayed retry must not take the chat back from a newer activation.
    activation = uuid4().hex
    label = args.get("label", "Coordinator " + activation[:6])
    db.execute("INSERT INTO coordinators(activation,root,request_id,label,settings) VALUES (?,?,?,?,?)",
               (activation, root, args["request_id"], label, json.dumps(policy.defaults(home))))
    _switch(db, root, activation)
    return _find(db, root, activation)


def _update(db, home, row, action, args):
    activation = row["activation"]
    if row["revision"] != args["revision"]:
        raise ValueError("Coordinator revision conflict. Reload the settings and compare changes.")
    if action in ("save", "reset"):
        if action == "reset":
            settings = policy.defaults(home)
        else:
            settings = policy.normalize(args["settings"])
            limit = json.loads(row["settings"])["limits"]["session_turns"]
            if "session_turns" in args["settings"].get("limits", {}) and settings["limits"]["session_turns"] != limit:
                raise ValueError("The shared Session limit is read-only.")
            settings["limits"]["session_turns"] = limit
        db.execute("UPDATE coordinators SET settings=?, revision=revision+1 WHERE activation=?",
                   (json.dumps(settings), activation))
        return
    if not row["current"]:
        raise ValueError("Switch to this Coordinator first.")
    confirmed = row["confirmed_revision"]
    if action == "turn" and confirmed is None:
        raise ValueError("Confirm this Coordinator before starting work.")
    if action == "confirm" and confirmed is not None and confirmed != row["revision"]:
        raise ValueError("Already confirmed. Use turn to apply saved settings.")
    db.execute("""UPDATE coordinators SET confirmed_revision=COALESCE(confirmed_revision,revision),
                  applied=settings, applied_revision=revision WHERE activation=?""", (activation,))


def command(home, root, args):
    root = thread_id(root)
    if not root or not isinstance(args, dict):
        raise ValueError("Coordinator settings require a current conversation.")
    action = args.get("action")
    if action not in ("init", "read", "switch", "confirm", "turn", "save", "reset"):
        raise ValueError("Unknown Coordinator action.")
    fields = {}
    if action == "init":
        fields["request_id"] = teamwork.KEY
        if "label" in args:
            fields["label"] = teamwork.string(80)
    elif action != "read" or "activation" in args:
        fields["activation"] = teamwork.TEAM
    if action in ("confirm", "turn", "save", "reset"):
        fields["revision"] = {"type": "integer", "minimum": 1}
    required = set(fields) | {"action"}
    if action == "save":
        required.add("settings")
    if args.keys() != required or any(not teamwork.validate(args[key], spec) for key, spec in fields.items()):
        raise ValueError("Check the Coordinator arguments and revision.")
    path = teamwork.database(home)
    activation = args.get("activation")
    if action != "init":
        if not path.is_file():
            if action == "read" and not activation:
                return {}
            raise ValueError("Initialize a Coordinator first.")
        if action == "read":
            with closing(read_only(path)) as db:
                return _result(_find(db, root, activation))
    # BEGIN IMMEDIATE serializes revision checks with every write, including team binding.
    with teamwork.writer(home) as db:
        if action == "init":
            return _result(_init(db, home, root, args))
        row = _find(db, root, activation)
        if action == "switch":
            _switch(db, root, activation)
        else:
            _update(db, home, row, action, args)
        return _result(_find(db, root, activation))


def bind(db, root, activation):
    """Called in the same transaction as team creation."""
    row = _find(db, root)
    if not row and not activation:
        return uuid4().hex
    if not row or row["activation"] != activation or row["confirmed_revision"] is None:
        raise ValueError("Use the current confirmed Coordinator activation.")
    if row["team"]:
        return row["team"]
    team = uuid4().hex
    db.execute("UPDATE coordinators SET team=? WHERE activation=?", (team, activation))
    return team


def team_details(db, team):
    if _exists(db):
        row = db.execute("SELECT * FROM coordinators WHERE team=?", (team,)).fetchone()
        if row:
            return _view(row)
    return None


def for_team(db, team):
    if _exists(db):
        row = db.execute("SELECT applied FROM coordinators WHERE team=?", (team,)).fetchone()
        if row:
            if not row[0]:
                raise ValueError("No confirmed Coordinator settings for this team.")
            return json.loads(row[0])
    return None
