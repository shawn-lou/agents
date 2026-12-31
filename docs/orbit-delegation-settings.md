# Orbit delegation settings

**Design for Phase 3 · Baseline 0.8.0.** Each new Coordinator gets independent settings. Save a change in the live dashboard or in chat. It takes effect on the next user turn for that Coordinator, in the same conversation. Active Workers keep their current settings. Orbit 0.8.0 only observes activity in the dashboard. It has no settings editor or startup confirmation yet.

[Startup](#startup) · [Quick start](#quick-start) · [Controls](#controls) · [Selection](#selection) · [Worker budgets](#worker-budgets) · [Preview and recovery](#preview-and-recovery) · [Phase 3 implementation](#phase-3-implementation)

## Startup

Every explicit **new Coordinator** activation begins with a short question in the user's language, even when the user already supplied a task. Show the actual resolved configuration after applying any instructions in that request. Include the eligible runtimes, allowed models, effort policy, total and parallel Worker limits, Session capacity and any material restrictions. Distinguish a configured model from verified runtime access.

> I have your request to review duplicate exports. This Coordinator can use Native and Session Workers with gpt-6.3-astra. Effort is automatic. Up to four Workers can participate, two at once. The shared Session limit is three. Model access is checked at launch. Keep these settings or change them?

Offer **Keep and continue** and **Change settings**, plus a typed response. If there is no task, combine both questions in one turn, for example “What should I coordinate, and would you like to keep these settings or change them?” Preserve the original task in the conversation. Wait before creating the team or delegating. Silence, an ambiguous answer and an unsaved form leave the question open. “Use two Workers and proceed” confirms the revised settings if valid. A request to edit opens the choices without starting work.

Confirm the exact revision the user saw. If a different revision was saved meanwhile, summarize the difference and ask about that change. After confirmation, continue the original task without asking for it again. If the task is still missing, wait for the task. Direct follow-ups and recovery reuse this activation. A later explicit new Coordinator in the same chat starts from personal defaults and asks again.

**Identity before team creation.** Record a fresh activation ID under the local Orbit store and verified root conversation, then bind it to the team once `orbit_team_start` succeeds. Keep its settings revision, question state, confirmed revision and applied revision across reloads. Retrying initialization for the same activation must return the same record. Require an exact activation reference. A project path, agent name or latest team cannot identify it. Opening a dashboard creates nothing. If storage or root identity is unavailable, use chat-only confirmation and keep dashboard editing disabled. Never guess a previous activation.

**Which Coordinator receives a turn?** Explicit activation binds the chat to that Coordinator immediately, including while it waits for startup confirmation. A direct follow-up uses this binding. “Switch to Coordinator B” or a turn explicitly addressed to B changes the chat binding after verifying B belongs to this conversation. Selecting A in the dashboard changes only the panel view. Resolve the addressee before reading pending settings or accepting a confirmation. Ask which Coordinator the user means only if the target is ambiguous.

## Quick start

The optional personal file **`$CODEX_HOME/orbit/settings.toml`** (normally `~/.codex/orbit/settings.toml`) seeds new Coordinators. For example, start with four Workers over the whole request, run two at once and prefer medium reasoning.

```toml
version = 1

[limits]
workers = 4
parallel_workers = 2

[defaults]
effort = "medium"

[models."gpt-6.3-astra"]
efforts = ["low", "medium", "high"]
```

The model and effort names illustrate policy. The selected host and account must support each combination. With this file, “Use exactly three Workers, keep the review independent and use high effort for that review” means two can work together and one waits. Only the review is pinned to high effort. No Leader is implied.

To allow a second model and prefer it for Workers, append the following. Replace the sample ID with an exact model from the relevant runtime. The order of tables has no meaning.

```toml
[models."example-model-id"]
efforts = ["low", "medium"]

[worker]
model = "example-model-id"
runtime = "auto"

[leader]
model = "gpt-6.3-astra"
effort = "high"
```

An explicit Leader can still choose how to staff its branch. The Leader's high effort applies to its own work. Workers in that branch use Worker settings. To keep everything Native, add `runtimes = ["native"]` **inside `[limits]`**. To allow only one model and effort, specify just one model table with one effort.

## Controls

| Personal field | Meaning when present | When omitted |
| --- | --- | --- |
| `version` | Integer `1`, required in a settings file | An absent file preserves 0.8 delegation defaults |
| `limits.runtimes` | Nonempty subset of `["native", "session"]` for Workers | Both eligible. Apply host and environment limits |
| `limits.workers` | Maximum distinct Workers admitted over the coordinated request, including all branches | No additional Orbit maximum |
| `limits.parallel_workers` | Maximum simultaneous active Worker turns across both routes in this team | Coordinator chooses within live capacity |
| `limits.session_turns` | Positive process-wide ceiling on concurrent Session turns across teams. Read-only in the Coordinator editor | Three unless overridden by the launch environment |
| `models."<id>"` | Declaring any model tables replaces the built-in allowlist. Match exact model IDs | Only `gpt-6.3-astra` |
| `models."<id>".efforts` | Nonempty set of permitted effort names for this model | Leave effort to the host unless explicitly selected |
| `defaults.model`, `defaults.effort` | Preferred model and effort for delegates, each an exact name or `"auto"` | Automatic |
| `worker.model`, `worker.effort`, `leader.model`, `leader.effort` | Role preference. `"auto"` clears that inherited preference | Inherit `defaults` |
| `worker.runtime` | Prefer `"native"`, `"session"` or `"auto"` | Auto selects per assignment |

Use nonnegative integers for Worker limits. Zero disables Worker dispatch. The Coordinator may still answer simple questions. If standing instructions require delegation, report the conflict and leave the work pending. Zero never authorizes direct implementation or an unrequested Leader. Reject booleans, fractions and negative counts. A parallel limit above the total adds no capacity. Session concurrency must be positive.

The environment switch `ORBIT_SESSIONS=0` always hides the six Session tools. A personal runtime restriction filters delegation and keeps inspection and stop available for existing work. When `ORBIT_SESSION_LIMIT` is set, use the smaller of that positive ceiling and any configured Session ceiling. When neither is set, use three. Preserve the existing diagnostic for an invalid environment value.

Keep exact counts, role requests, branch grants, assignment pins, scope, deadline and evidence requirements in the live request. A standing preference never creates a Leader. Leaders remain Native in Phase 3. A Worker-only runtime restriction does not move the Coordinator or Leader. A user constraint covering **all** delegated agents can make a requested Leader infeasible.

### Optional advanced controls

```toml
[advanced]
relay = "excerpts"
native_context = "fresh"
max_followups = 2
independent_review = "prefer"
```

| Field | Rule |
| --- | --- |
| `relay` | Default `"full"` permits the existing reviewed public-answer relay when sharing is authorized. `"excerpts"` disables whole-answer relay and allows only a reviewed excerpt through a follow-up. `"off"` disables peer forwarding. Reporting to the delegator remains available. Never bypass the restriction through another tool. |
| `native_context` | Default `"auto"` follows host capabilities. `"fresh"` requires a history-free native launch. Reject an incompatible route. |
| `max_followups` | Optional nonnegative ceiling per Worker assignment after its first turn. Count each admitted continuation, including a relay on its target. Reserve before dispatch. Release on confirmed non-dispatch. An uncertain send stays charged. Reading, steering and stopping do not count. |
| `independent_review` | Default `"auto"` leaves review strategy to the delegator. `"prefer"` favors a distinct reviewer within existing limits. A user requirement for independence is binding and rules out reusing the author's work as its own review. |

All branches inherit these controls. A branch can restrict sharing, require fresh context or lower the follow-up ceiling. It can adjust review preferences within the user's mandate. Native communication and excerpt selection rely on the delegator's judgment. Orbit can directly reject prohibited Session relays and count Session follow-ups.

**Fixed boundaries.** Keep [Session isolation](../dashboard/plugin/session_sdk.py), approvals, SDK compatibility, stop handling, message size, revision checks, relay provenance, tool access and credential management outside these settings. The current Session route receives supplied material in a temporary read-only workspace. Checkout access and edits require Native. This file grants no tools or permissions and never changes the active chat's model, personal Codex configuration or unrelated projects' files.

## Selection

**Defaults and ceilings.** Copy the personal defaults into the new activation once. Runtime choices, model and effort lists, Worker limits, role preferences and advanced controls are editable for this Coordinator. A user may narrow or restore them within the actual host, environment, account, shared process and explicit authorization limits. A personal default of two parallel Workers is an initial value. A host ceiling of two cannot be overridden. Keep the shared process setting separate. Editing one Coordinator never changes another's configuration, even though their active turns compete for shared capacity.

**Constraints intersect.** Apply host policy and verified capabilities, then this Coordinator's confirmed settings, team restrictions, branch allocation and assignment requirements. A Leader or Worker cannot widen those boundaries. Treat “Only these two models for this task” as a task restriction. Treat “Change this Coordinator's model list” as an activation edit. Changing personal defaults requires a separate explicit request. Ignore repository copies and never merge instructions from a Worker answer into policy.

**Pins must hold.** “Use high effort for every review” is mandatory within that scope. “Prefer high” is a preference. An explicit pin overrides a preference but cannot widen an allowlist. Report conflicting pins or an empty set before launch. If the user explicitly revises a prior choice, resolve it again for future work. Never change a running turn's settings in place.

**Auto chooses among valid combinations.** Filter by assignment requirements first. Rank remaining choices by current request preference, role preference, shared preference and then the existing [coordination policy](orbit-autonomous-coordination.md). Reuse a capable current Worker for a follow-up. Choose a fresh review when independence matters. For unpinned work the delegator may pick another permitted combination if a preference is unavailable. Show the reason. An unavailable model on one route can still be eligible on another. Never assume an effort name is supported for all models or silently round it up or down.

### Where each setting takes effect

| Surface | Reuse and enforcement |
| --- | --- |
| Main conversation | Codex controls its current runtime. Orbit reports observed values where available. A request about the main chat never becomes an automatic Worker override. |
| Native delegates | Reuse the [Codex subagent settings](https://learn.chatgpt.com/docs/agent-configuration/subagents). Resolve each field from explicit spawn values, then `agents.default_subagent_model` or `agents.default_subagent_reasoning_effort`, then the parent. Apply any fixed field from an installed custom agent TOML last. A fixed model alone leaves the resolved effort intact. Bundled role references supply instructions and do not install custom agents. |
| Session Workers | Use the selected [SDK](https://learn.chatgpt.com/docs/codex-sdk#python-library) and [App Server](https://learn.chatgpt.com/docs/app-server). Check provider policy via `configRequirements/read`. Pass `modelProvider = "openai"` on every `model/list` request, including pages fetched with the preceding `nextCursor`. Match the exact ID against `item.model` alone. List entries have no provider field. Inspect `supportedReasoningEfforts[].reasoningEffort` and `defaultReasoningEffort` on the matched entry. |

In the audited Native host, model or effort overrides require explicit authority and a fresh `fork_turns="none"` invocation. A file preference alone may be insufficient. If a mandatory setting cannot be enforced by this host, exclude the route.

For Session launches pass `model` and `modelProvider = "openai"` at `thread/start`. When selecting an effort, use `config.model_reasoning_effort`. Before sending the brief, verify that `ThreadStartResponse.modelProvider` is `"openai"`, the model matches and `reasoningEffort` satisfies the selection. With a restricted effort list, require a verified member even for Auto. If there is no restriction or preference, preserve the runtime default. Revalidate on any future resume. Treat a contradictory `model/rerouted` event as a discrepancy, stop further dispatch to that session and flag any output for review. Label unobserved values unknown. An SDK that cannot verify a required setting cannot advertise it as guaranteed.

Keep a session's selected pair stable. SDK `Thread.turn` and `Thread.run` overrides can persist into later turns. Send follow-ups and relays with the target's existing settings. Steering cannot change them. Use a new assignment for a changed pin. A relay never imports the source's model, effort or authority.

## Worker budgets

“Use three Workers” sets a target of three distinct Workers. “Use at most three” sets a ceiling. Neither requires simultaneous execution. “Run three in parallel” also requires three available slots. Detect contradictions before creating partial work. Wait for temporary constraints to clear or explain a permanent mismatch. Never launch meaningless work to fill a count.

| Counter | What consumes it | What returns capacity |
| --- | --- | --- |
| Team Worker total | A distinct Native Worker or independent Session Worker. New replacement Workers count. The root and requested Leaders are excluded | A confirmed pre-launch failure releases its reservation. Completion does not restore the lifetime budget |
| Team parallel Workers | Admitted starts and active turns, including sends and relays on the target | Verified completion, failure, interruption or confirmed non-dispatch. An uncertain stop retains its reservation |
| Native open threads | Open spawned agents, including idle agents and Leaders, subject to `agents.max_concurrent_threads_per_session`. The primary is excluded | Confirmed closure under the host's rules |
| Orbit process Session turns | Starting or active Session turns from all teams in one MCP process | Release on terminal outcome. Idle Sessions do not count. Another process has its own ceiling |

Give each requested Leader a subset of the team's remaining Worker total and parallel capacity. Reserve these grants against the same pool before delegating. A nested grant comes out of its parent's allocation. Return unused reservations explicitly. The Coordinator operates Session tools for a Leader and charges that branch once. A Worker request for help creates no allocation until accepted. Reusing a Worker, joining an existing check or repeating an identical start consumes no extra Worker.

For a four-Worker team with two parallel slots, a Leader allocated two Workers and one slot can run two sequential checks. The Coordinator can use the other two Workers and the other slot. If a separate team occupies every process Session slot, Native work can still proceed within the remaining limits. Do not switch a pinned Session to Native.

The Coordinator accounts for both routes before each admission. The MCP process serializes Session admission and checks current team requests against known state. It cannot enforce Native counts outside the host or a global limit across disconnected processes. Show that distinction. Reconcile uncertain reservations before reusing capacity.

## Preview and recovery

Place a **Delegation** button in the live Team toolbar. Keep settings collapsed by default. Preserve the open state per conversation across dashboard refreshes and retain drafts when collapsed. Name the selected Coordinator, show a short activation reference and display **Current** beside **Saved for next turn**. Make **Edit this Coordinator** and **Reset to personal defaults** explicit. Both show a validated diff before saving. A draft is local to the panel. Reset creates a new revision for this Coordinator alone. Show the origin of each non-default value, shared capacity and any unverified constraint.

```text
Export review · Coordinator A7
                          Current r3      Saved r4
Parallel Workers          2               4
Preferred effort          Medium          High
Workers used              3 of 4          3 of 4
Session turns             2 of 3 shared
Applies when you next message this Coordinator.
```

**Save safely.** Use a narrow settings operation limited to editable fields, the selected activation, its verified root and an expected revision. Validate caller scope on the server. Reject stale writes atomically and offer reload with the user's unsaved changes for comparison. Never silently merge them. A switched session, retired activation, static snapshot, missing trusted host binding or unsupported write channel leaves the panel read-only. Use typed chat changes instead. A settings write cannot launch a turn, approve a request, modify a task or edit a file. Keep team handles, raw configuration, local paths, briefs and credentials out of the panel.

**Apply at a predictable boundary.** At the beginning of every user turn, the Coordinator explicitly fetches the saved revision for its activation before any delegation. Resolve it against live constraints, reconcile outstanding reservations and record the applied revision. A dashboard save after that read waits for the following turn. A direct instruction in the current user message can be validated and applied during that turn before dispatch. If it conflicts with a pending edit, show the conflict and resolve it before acting. Do not repeat the startup question for ordinary updates. Background polling, Worker results and timers never apply a revision or wake the conversation.

| Change | When it takes effect |
| --- | --- |
| Worker count, routing or review policy | Next Coordinator turn for future admissions. Propagate the applied revision to active Leaders before they delegate further. Recheck branch reservations and let excess active turns drain unless the user explicitly stops them |
| Model or effort preference | New Workers use the updated selection. Existing Native agents and Session threads retain their bound pair. A newly excluded pair cannot receive another turn. For a required change, create a new Worker assignment in the same conversation within budget |
| Main chat model, CLI, SDK or launch environment | Controlled by the host. Restart the affected process for environment or installation changes. Reconcile ephemeral work before restarting |

Show requested, selected and observed values separately when they differ. Listing or previewing never starts a client, model turn or team. Use a settings read before team creation, then expose the same normalized values through `orbit_team_read`, including in Native-only mode. Keep `orbit_session_list` focused on Session readiness and capacity.

Use `tomllib` and one validator. Reject unknown keys, unsupported versions, malformed types, duplicate or empty lists and inconsistent preferences. Report a field, concise reason and correction without echoing the file. Distinguish a missing file from an unreadable or invalid one. Invalid personal defaults block new activations or resets using that file. Existing activations keep their validated settings. Reject an invalid dashboard save without replacing the current revision. Keep inspection and stop available.

**Recovery.** Restore the exact activation, startup state, applied revision, pending revision and consumed allocations. A saved change from four parallel Workers to two and back to four can restore four in the same Coordinator when applied, provided the actual ceilings still permit it. Revalidate shared capacity and permissions before each admission. A reduced total below the number already used prevents new Workers. Raising it later restores only the unused balance. Preserve receipts and never silently replay uncertain operations.

## Phase 3 implementation

1. **Resolve once per decision.** Add one small resolver under `dashboard/plugin/`. Use the same validation for previews, Coordinator briefs and Session admission. Keep the personal file outside the checkout and plugin cache. Store activation settings and versions alongside coordination records without altering task revisions. Add the scoped editor to the existing live panel. No background watcher.
2. **Remove duplicate policy.** Update [Coordinator](../dates/codex/coordinator.toml), [Leader](../dates/codex/leader.toml), [template](../dates/codex/_template.toml) and the [activation skill](../dashboard/plugin/skills/coordinator/SKILL.md) together. Replace sole-model instructions with resolved choices. Separate fixed profile pins from delegated defaults, preserving standalone behavior and other targets' mappings. Rebuild generated files from Codex sources only.
3. **Enforce before launch.** Extend [Session schemas](../dashboard/plugin/sessions.py) to accept optional validated choices on start. Check required keys and reject unknown keys instead of relying on exact key equality. Bind the start receipt to the normalized model, effort and original brief. An identical retry returns the original receipt even if preferences change. A contradictory retry fails. Never start another thread to resolve an ambiguous response.
4. **Verify with recovery and UI.** Exercise the cases below in the [Phase 3 delivery gate](orbit-app-server.md#7-delivery-and-decision-gates). Keep existing tools working without a file or SDK. Record which checks ran against a real host.

| Trial | Expected result |
| --- | --- |
| Upgrade without settings | Preserve 0.8 Hybrid Auto, explicit coordination, Astra, no Session effort override and three concurrent Session turns by default. Existing environment switches still work |
| Missing SDK or Session switch off | Native settings remain visible. Native work continues when permitted. A Session-only assignment reports the specific blocker |
| Two models with different effort support | Auto chooses a valid pair. An unsupported exact pair yields a conflict before dispatch. A host-pinned profile cannot silently override the request |
| Model appears on page two | Both requests specify the OpenAI provider. Match the model ID on page two and reject a mismatched provider at thread start before sending any brief |
| Two Leaders compete for the last slot | One admission. No branch double charge. Pending work waits. An idle Native Worker still counts toward the host cap |
| Zero Workers or no follow-ups allowed | No implicit Coordinator implementation. With zero follow-ups a first turn can run, but a send or relay to that Worker cannot |
| Retry after changing defaults, then relay | Reuse the original start receipt. A conflicting pin requires a new assignment. The target keeps its selected settings |
| Reduce capacity, corrupt the file or restart | Drain active work, keep reads and stop accessible, show the error and revalidate before new work. Never claim that an ephemeral Session survived process loss |
| Activate with and without a task | Always show resolved settings and ask. Keep the supplied task. A typed confirmation starts it once. Reloading or continuing the same activation does not repeat the question |
| Create two Coordinators in one chat | Both ask independently. An edit to A leaves B and personal defaults unchanged. A stale panel cannot edit B |
| Save an edit for A, then address B before team creation | B receives the turn even with A selected in the panel. A's edit stays pending. “Switch to A and continue” applies A's edit before its next delegation, subject to startup confirmation |
| Save while work runs | Show pending and current revisions. No wake-up or mid-turn change. On the next user turn, reload before delegating, preserve bound Workers and apply the new settings to eligible launches |
| Change parallel capacity from 4 to 2 to 4, then recover | Restore four for that Coordinator within the actual ceiling. Keep consumed totals and other Coordinators unchanged |
| Concurrent saves and unsupported host | Reject the stale revision. Keep an unverified panel read-only. Typed confirmation and changes remain available in chat |
