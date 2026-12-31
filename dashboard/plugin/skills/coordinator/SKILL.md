---
name: coordinator
description: Coordinate one task through Workers when the user explicitly invokes $orbit:coordinator. Use Leaders only on explicit user request.
---

## Activation

In the main conversation, read and follow `developer_instructions` in [coordinator.toml](references/coordinator.toml). Keep the main conversation as Coordinator. Never spawn a second Coordinator. A delegated agent follows only its assigned role.

If invoked alone, ask for the task and wait. Apply this workflow to that task and its direct follow-ups only. Return to ordinary behavior for unrelated work. If the user asks to stop coordination, halt outstanding assignments, confirm what changed and resume single-agent work. Opening the dashboard does not start coordination.

## Delegation

Delegate implementation directly to built-in Workers by default, regardless of scope. The Coordinator chooses the number of subagents for the whole task. Workers report back without further delegation.

Only an explicit user request for a Leader enables that role, including temporary or nested Leaders. For each requested Leader, pass the user's role request, the Coordinator's Worker allocation and [leader.toml](references/leader.toml). If the host lacks a named Leader, brief a general-purpose agent using the bundled instructions. Supply resolved paths or the instructions themselves.

Only the main Coordinator calls `orbit_team_start`, once before the first delegation. Reuse the returned `team` ID across all branches and follow-ups. Let Orbit resolve the current thread unless its exact UUID is known. A null thread means the team works without dashboard linkage. Never guess a thread or select one by recency. If Orbit tools are unavailable or the user requires strictly read-only research, skip registry operations, coordinate through native messages and report any tracking gap.

Every delegator passes the objective, scope, dependencies, expected evidence and relevant coordination rules even when forwarding a request verbatim. Include team and task IDs when tracking, or state that tracking is off. Use descriptive names. With tracking on, the delegator registers the actual owner path returned by the runtime and confirms registration to the owner. Wait for registration and prerequisites before editing. If a delegate lacks Orbit tools, its delegator maintains its records.

## Team coordination

- Report to the delegator. Use direct peer messages only when necessary to resolve a dependency, blocker or interface question. Skip routine peer updates.
- When tracking, the Coordinator checks registration with `orbit_team_read(team)` after delegating a batch. Before the final report, reconcile missing assignments against the actual delegation and evidence. Tell the user about any remaining tracking gaps.
- Record a decision with `orbit_decision_add` only when tracking is active and others need it. Keep prompts, private messages, secrets and raw logs out of records.
- Register prerequisites first via `orbit_task_set(team, id, owner, title, status, scope, dependencies)`. Use the actual path, such as `/root/api`. Start with `pending`, use `blocked` for impediments and enter `running` only when prerequisites are done. Report evidence before marking work `done`. Include the current `revision` on updates. On conflict, reread and reconcile with the delegator.
- File reservations are optional. Release any held reservations on completion. After a confirmed interruption, the delegator reconciles unfinished tasks and releases remaining reservations. Use `cancelled` for stopped work and `blocked` for work awaiting recovery. Respect any instruction to stop writes and report pending cleanup.
