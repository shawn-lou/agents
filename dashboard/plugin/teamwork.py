"""Local Orbit assignments and optional links to confirmed Coordinators."""

from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import unicodedata

from collector import read_only, thread_id


def string(limit, **constraints):
    return {"type": "string", "minLength": 1, "maxLength": limit, **constraints}


TEAM = string(32, pattern="^[a-f0-9]{32}$")
ACTOR = string(256, pattern=r"^/root(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*$")
KEY = string(64, pattern=r"^[A-Za-z0-9_-][A-Za-z0-9_.-]*$")
PATH = string(512, description="Literal project-relative file or directory, without globs.")
STATUS = string(16, enum=["pending", "running", "blocked", "done", "cancelled"])


def tool(name, description, properties, optional=()):
    if name != "orbit_team_start":
        properties = {"team": TEAM, **properties}
    return {
        "name": name, "description": "Only for explicit $orbit:coordinator runs. " + description,
        "inputSchema": {
            "type": "object", "properties": properties, "additionalProperties": False,
            "required": [key for key in properties if key not in optional],
        },
        "annotations": {"readOnlyHint": name == "orbit_team_read", "openWorldHint": False},
    }


TOOLS = [
    tool("orbit_team_start", "Start a new local team only for explicitly requested coordination. "
         "Pass the current confirmed activation when present. Share the team ID only with this team.",
         {"thread": string(36, format="uuid"), "activation": TEAM}, ("thread", "activation")),
    tool("orbit_team_read", "Read this team's assignments, decisions and active reservations.", {}),
    tool("orbit_task_set", "Create a task or supply its current revision to update it. "
         "Use the owner's full agent path. Running and done require completed dependencies.",
         {"id": KEY, "owner": ACTOR, "title": string(240), "status": STATUS, "scope": string(512, minLength=0),
          "dependencies": {"type": "array", "items": KEY, "maxItems": 64, "uniqueItems": True},
          "revision": {"type": "integer", "minimum": 1}}, ("scope", "dependencies", "revision")),
    tool("orbit_decision_add", "Publish a brief shared decision. Omit private messages and secrets.",
         {"author": ACTOR, "text": string(2000)}),
    tool("orbit_reserve", "Request or renew an advisory path reservation within this team.",
         {"owner": ACTOR, "path": PATH, "ttl": {"type": "integer", "minimum": 1,
          "maximum": 86400, "default": 1800}}, ("ttl",)),
    tool("orbit_release", "Release this owner's exact path reservation.",
         {"owner": ACTOR, "path": PATH}),
]
SCHEMAS = {t["name"]: t["inputSchema"] for t in TOOLS}


def validate(value, schema):
    if schema["type"] == "integer":
        return type(value) is int and schema["minimum"] <= value <= schema.get("maximum", 2**53 - 1)
    if schema["type"] == "array":
        return (isinstance(value, list) and len(value) <= schema["maxItems"]
                and all(validate(v, schema["items"]) for v in value) and len(set(value)) == len(value))
    if value == "" and schema["minLength"] == 0:
        return True
    return (isinstance(value, str) and len(value) <= schema["maxLength"] and bool(value.strip())
            and not any(unicodedata.category(c) in ("Cc", "Cs") for c in value)
            and ("enum" not in schema or value in schema["enum"])
            and ("pattern" not in schema or re.fullmatch(schema["pattern"], value)))


def database(home):
    return Path(home) / "orbit" / "teamwork.db"


@contextmanager
def writer(home):
    """Bootstrap both legacy and Coordinator databases under one write lock."""
    path = database(home)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS teams (team TEXT PRIMARY KEY, thread TEXT);
            CREATE INDEX IF NOT EXISTS team_threads ON teams(thread);
            CREATE TABLE IF NOT EXISTS tasks (team TEXT, id TEXT, record TEXT, PRIMARY KEY (team,id));
            CREATE TABLE IF NOT EXISTS decisions (team TEXT, author TEXT, text TEXT);
            CREATE TABLE IF NOT EXISTS reservations (
                team TEXT, owner TEXT, path TEXT, expires INTEGER, PRIMARY KEY (team,path));
        """)
        yield db


def start(home, params, args):
    import coordinators

    meta = params.get("_meta", {})
    if not isinstance(meta, dict):
        raise ValueError("Invalid thread metadata.")
    environment = os.environ.get("CODEX_THREAD_ID")
    source = meta.get("threadId") or environment
    requested = args.get("thread")
    thread = thread_id(requested or source)
    if (requested or source) and not thread:
        raise ValueError("Expected a Codex thread UUID.")
    if source and thread_id(source) != thread:
        raise ValueError("Use the current thread for the new team.")
    activation = args.get("activation")
    if activation and (not source or (environment and thread_id(environment) != thread)):
        raise ValueError("A Coordinator needs a consistent current thread ID from the host.")
    with writer(home) as db:
        team = coordinators.bind(db, thread, activation)
        db.execute("INSERT OR IGNORE INTO teams VALUES (?,?)", (team, thread))
    return {"team": team, "thread": thread}


def tasks(db, team):
    return [json.loads(row[0]) for row in db.execute(
        "SELECT record FROM tasks WHERE team=? ORDER BY rowid", (team,))]


def dashboard_teams(home, threads):
    """Resolve the latest team and tasks together. Keep the handles internal."""
    path = database(home)
    keys = {key for value in threads if (key := thread_id(value))}
    if not keys or not path.is_file():
        return {}
    with closing(read_only(path)) as db:
        result = {}
        for key in keys:
            row = db.execute("SELECT team FROM teams WHERE thread=? ORDER BY rowid DESC LIMIT 1",
                             (key,)).fetchone()
            if row:
                result[key] = (row[0], tasks(db, row[0]))
        return result


def previews(home, threads):
    """Task summaries only. Never expose team handles or decision text."""
    return {key: tasks for key, (_, tasks) in dashboard_teams(home, threads).items()}


def preview(home, thread):
    return previews(home, [thread]).get(thread_id(thread), [])


def set_task(db, team, args):
    current = {t["id"]: t for t in tasks(db, team)}
    key = args["id"]
    old = current.get(key, {})
    if old.get("revision") != args.get("revision"):
        raise ValueError("Revision conflict. Read the team and retry with the current revision.")
    record = {"scope": "", "dependencies": [], **old, **args, "revision": old.get("revision", 0) + 1}
    deps = record["dependencies"]
    if key in deps or not current.keys() >= set(deps):
        raise ValueError("Use existing tasks other than this task as dependencies.")
    pending = list(deps)
    visited = set()
    while pending:
        dep = pending.pop()
        if dep == key:
            raise ValueError("Circular task dependency.")
        if dep not in visited:
            visited.add(dep)
            pending.extend(current[dep]["dependencies"])
    if record["status"] in ("running", "done") and any(current[d]["status"] != "done" for d in deps):
        raise ValueError("Complete dependencies before running or finishing this task.")
    definition_changed = old.get("status") == "done" and (
        record["title"] != old["title"] or record["scope"] != old["scope"]
        or set(deps) != set(old["dependencies"])
    )
    if (record["status"] != "done" or definition_changed) and any(
        key in t["dependencies"] and t["status"] in ("running", "done") for t in current.values()
    ):
        raise ValueError("Pause or reopen dependent tasks first.")
    db.execute("""INSERT INTO tasks VALUES (?,?,?)
                  ON CONFLICT(team,id) DO UPDATE SET record=excluded.record""",
               (team, key, json.dumps(record)))
    return {"task": record}


def reservation(db, team, args, now, release):
    path = unicodedata.normalize("NFC", args["path"].replace("\\", "/")).rstrip("/")
    if (any(c in path for c in ":*?[]") or any(
            p in ("", ".", "..") or p.endswith((" ", ".")) for p in path.split("/"))):
        raise ValueError("Use a literal relative file or directory without traversal or globs.")
    owner = args["owner"]
    db.execute("DELETE FROM reservations WHERE team=? AND expires<=?", (team, now))
    # Compare complete path segments conservatively on case-insensitive filesystems.
    target = path.casefold() + "/"
    for row in db.execute("SELECT owner,path FROM reservations WHERE team=?", (team,)):
        held = row["path"].casefold() + "/"
        if row["owner"] == owner and held == target:
            db.execute("DELETE FROM reservations WHERE team=? AND path=?", (team, row["path"]))
            if release:
                return {"released": row["path"]}
        elif not release and row["owner"] != owner and (held.startswith(target) or target.startswith(held)):
            raise ValueError(f"Conflict with {row['owner']} on {row['path']}. Coordinate directly.")
    if release:
        raise ValueError("No matching active reservation for this owner.")
    expires = now + args.get("ttl", 1800)
    db.execute("INSERT INTO reservations VALUES (?,?,?,?)", (team, owner, path, expires))
    return {"reservation": {"owner": owner, "path": path, "expires": expires}}


def execute(params, home):
    name = params.get("name")
    schema = SCHEMAS.get(name) if isinstance(name, str) else None
    args = params.get("arguments", {})
    if not schema or not isinstance(args, dict) or not args.keys() >= set(schema["required"]):
        raise ValueError("Unknown tool or missing arguments.")
    for key, val in args.items():
        if key not in schema["properties"] or not validate(val, schema["properties"][key]):
            raise ValueError("Invalid tool arguments. Check the schema and agent paths.")
    if name == "orbit_team_start":
        return start(home, params, args)
    args = args.copy()
    team = args.pop("team")
    path = database(home)
    if not path.is_file():
        raise ValueError("No local Orbit team. Start one explicitly first.")
    reading = name == "orbit_team_read"
    conn = read_only(path) if reading else sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)
    with closing(conn) as db, db:
        db.row_factory = sqlite3.Row
        if not reading:
            db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM teams WHERE team=?", (team,)).fetchone():
            raise ValueError("Unknown Orbit team.")
        now = time.time()
        if reading:
            import coordinators

            result = {
                "tasks": tasks(db, team),
                "decisions": [dict(r) for r in db.execute(
                    "SELECT author,text FROM decisions WHERE team=? ORDER BY rowid", (team,))],
                "reservations": [dict(r) for r in db.execute(
                    "SELECT owner,path,expires FROM reservations WHERE team=? AND expires>?", (team, now))],
            }
            coordinator = coordinators.team_details(db, team)
            if coordinator:
                result["coordinator"] = coordinator
        elif name == "orbit_task_set":
            result = set_task(db, team, args)
        elif name == "orbit_decision_add":
            db.execute("INSERT INTO decisions VALUES (?,?,?)", (team, args["author"], args["text"]))
            result = {"decision": args}
        else:
            result = reservation(db, team, args, now, name == "orbit_release")
        return {"team": team, **result}


def call(params, home):
    try:
        result = execute(params, home)
        return {"structuredContent": result, "content": [{"type": "text", "text": json.dumps(result)}]}
    except (ValueError, sqlite3.Error, OSError) as exc:
        message = str(exc) if isinstance(exc, ValueError) else "Local Orbit storage unavailable. Retry later."
        return {"isError": True, "content": [{"type": "text", "text": message}]}
