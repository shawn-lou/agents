"""Join public Session receipts to one conversation's live dashboard."""

from avatars import avatar_slot


ACTIVITY = {"assignment": "join", "followup": "turn", "relay": "turn", "result": "finished",
            "interrupted": "cancel", "failed": "failure", "unknown": "unknown", "stop": "stopRequest"}
MESSAGES = {"assignment": "Assignment", "followup": "Follow-up", "relay": "Relay", "result": "Result"}


def assignment_owner(item, task):
    """Only link the original assignment or its immediate completion."""
    owner = item.get("owner")
    if task and item["revision"] and task.get("revision") and (not owner or owner == task["owner"]):
        delta = task["revision"] - item["revision"]
        if delta == 0 or (delta == 1 and task["status"] == "done"):
            task["agentId"] = item["id"]
            return task["owner"]
    return owner


def project_workers(session, receipts):
    """Count each instance once. Logical Session paths are never native IDs."""
    parents = {}
    for agent in session["agents"]:
        if agent.get("runtime") == "session":
            continue
        agent["runtime"] = "native"
        path = agent.get("agentPath")
        if path:
            parents[path] = agent["id"] if path not in parents else None

    tasks = {task["id"]: task for task in session["tasks"]}
    workers = {item["id"]: item for item in receipts}
    existing = {agent["id"] for agent in session["agents"]}
    for key, item in workers.items():
        if key in existing:
            continue
        owner = assignment_owner(item, tasks.get(item["task"]))
        parent_path = owner.rpartition("/")[0] if owner else None
        parent = parents.get(parent_path) or session["id"]
        agent = {
            "id": key, "parentId": parent, "runtime": "session", "avatarSlot": avatar_slot(key),
            "name": "Worker · " + item["task"], "taskId": item["task"], "revision": item["revision"],
            "status": "working" if item["status"] == "running" else item["status"],
            "available": item["available"], "followups": item["followups"],
            "model": item["observed_model"] or item["model"], "effort": item["observed_effort"] or item["effort"],
            "requestedModel": item["model"], "requestedEffort": item["effort"],
            "observedModel": item["observed_model"], "observedEffort": item["observed_effort"],
            "usage": item["usage"], "context": item["context"],
        }
        if owner:
            agent["agentPath"] = owner
        session["agents"].append(agent)
        for event in item["events"]:
            at, kind = event["at"], event["kind"]
            session["log"].append((at, key, ACTIVITY[kind]))
            if kind not in MESSAGES:
                continue
            sender, recipient = parent, key
            if kind == "result":
                sender, recipient = key, parent
            elif kind == "relay":
                sender = event.get("source")
                if sender not in workers or sender == key:
                    continue
            session["messages"].append({"at": at, "from": sender, "to": recipient, "kind": MESSAGES[kind]})
    if workers:
        session["log"].sort(key=lambda event: event[0], reverse=True)
