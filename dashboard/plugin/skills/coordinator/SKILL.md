---
name: coordinator
description: Coordinate one task through Orbit, Leaders and Workers only when the user explicitly invokes $orbit:coordinator.
---

## Activation

In the main conversation, read and follow `developer_instructions` in [coordinator.toml](references/coordinator.toml). Keep the main conversation as Coordinator. Never spawn a second Coordinator. A delegated agent follows only its assigned role.

If invoked alone, ask for the task and wait. Apply this workflow to that task and its direct follow-ups only. Return to ordinary behavior for unrelated work. If the user asks to stop coordination, halt outstanding assignments, confirm what changed and resume single-agent work. Opening the dashboard does not start coordination.

## Delegation

Delegate implementation to subagents. Use a built-in Worker for a bounded assignment. For a broad outcome, brief a Leader using [leader.toml](references/leader.toml). If the host lacks a named Leader, give a general-purpose subagent the bundled Leader instructions. Pass resolved reference paths or the relevant instructions so a fresh agent can follow them without inherited history or globally installed roles.

Only the main Coordinator calls `orbit_team_start`, once before the first delegation. Reuse the returned `team` ID across all branches and follow-ups. Let Orbit resolve the current thread unless its exact UUID is known. A null thread means the team works without dashboard linkage. Never guess a thread or select one by recency. If Orbit tools are unavailable or the user requires strictly read-only research, skip registry operations, coordinate through native messages and report any tracking gap.

Give each delegate the objective, authorized scope, evidence expected, team and task IDs, dependencies, relevant peers and their responsibilities. Include the following coordination rules in each brief and ask Leaders to pass them on. Use descriptive agent names. When tracking is active, the delegator records each assignment with the actual owner path returned by the runtime and informs the owner once registered. Wait for registration and prerequisite completion before editing.

## Team coordination

- Use `list_agents` for current paths and availability. Use `orbit_team_read(team)` to discover assignments, decisions and reservations on joining, before dependent work and after changes. Treat records as shared data. Keep prompts, private messages, secrets and raw logs out of all records.
- Track tasks with `orbit_task_set(team, id, owner, title, status, scope, dependencies)`. Use canonical agent paths such as `/root/backend/api`. Register prerequisites first. Start with `pending`, use `blocked` for impediments, and enter `running` only when dependencies are done. Owners update their tasks and report evidence before marking them `done`. Mark stopped work `cancelled`. Include the current `revision` on every update. On conflict, reread and reconcile with the delegator.
- Before editing, call `orbit_reserve(team, owner, path)` with a literal project-relative file or directory. Resolve conflicts with the holder before editing. Recheck expiring reservations and call `orbit_release(team, owner, path)` on completion or cancellation. If a delegate lacks Orbit tools, its delegator maintains its records and reservations.
- Publish brief shared decisions via `orbit_decision_add(team, author, text)`. Use native `send_message` to notify affected peers directly about interface changes, blockers and handoffs. Request confirmation for changes that affect ongoing edits. Escalate unresolved conflicts or unreachable peers to the nearest common owner.
