# How Orbit should delegate and communicate

**Proposed policy for Hybrid Auto.** The user decides the outcome and the limits. The active Coordinator and explicitly authorized Leaders choose how to deliver it. Prefer the smallest existing Codex operation that meets the assignment. Add an independent session only for a concrete requirement.

This companion applies the [Codex native capability audit](codex-native-capability-audit.md) to the [App Server proposal](orbit-app-server.md). Orbit 0.6.0 already has native delegation, a task registry and a read-only dashboard. The mixed-runtime examples below describe future behavior. Check the actual host, version, permissions and available operations before using them.

## 1. Who decides

Keep [Native](agent-architecture.md#deferred-roadmap-item) as the default. Opting into Hybrid for one team and its direct follow-ups lets the delegator select Native or App Server per assignment. App Server mode restricts delegated work to managed sessions. An explicit pin narrows those choices. If the pin conflicts with the mode, report the conflict before dispatch.

| Decision | Owner | Limit |
|---|---|---|
| Decompose work, allocate capacity, resolve cross-branch tradeoffs and accept the integrated result | [Coordinator](../dates/codex/coordinator.toml) | One team, one main conversation. Delegate substantial analysis and implementation. Answer simple questions from known evidence |
| Route, reassign and verify work in a branch | [Explicitly requested Leader](../dates/codex/leader.toml) | Stay within the allocation. Ask the Coordinator for capacity. A Leader may perform authorized integration work |
| Choose a method, ask a fact owner, request help or return evidence | Worker | No authority to expand scope, create a Leader or grant itself more sessions |
| Approve a new commitment, resolve a consequential product ambiguity or grant a required permission | User | The Coordinator brings the unresolved choice and a recommendation. Host approvals stay in their original trusted flow |

A user who asks for parallel work has delegated scheduling. Ask for a choice only when existing authority and evidence cannot resolve it. Reuse project instructions and the existing goal. A short branch assignment never overwrites the user's goal through `thread/goal/*`.

## 2. Scheduling a ready assignment

Apply the following order on a new request, accepted result, changed constraint, released resource or actual blocker. A ready list can be derived from [registered tasks](../dashboard/plugin/teamwork.py) and current observations. It needs no second task database or background scheduler.

1. **Define an outcome.** Specify the evidence, inputs, permissions, exclusions, expected return and one owner. Split independent checks. Keep closely coupled edits with one writer.
2. **Check readiness.** Register prerequisite tasks first. Wait for their acceptance. Prioritize work that unlocks integration, then the most waiting consumers, then the oldest equivalent request. A queued need occupies no Worker slot.
3. **Check for existing answers.** For read-only work, compare authorized scope, source revision, input artifacts, checkout and relevant local edits, freshness, disclosure limits, required independence and runtime pins. Revalidate matching evidence. For an equivalent in-flight request, attach a consumer to the same accountable owner. Serialize competing claims under that owner. A cancelled consumer detaches without cancelling other consumers. Never coalesce writes or two required independent opinions.
4. **Filter routes.** Apply mode, pin, exact model and effort, depth, capacity, workspace, effective sandbox, available result path, deadline and required control capabilities. Native children can inherit the parent's sandbox. A read-only instruction alone cannot enforce isolation. Exclude any route lacking a required boundary. Never compensate by silently changing the model or broadening privileges.
5. **Use the first eligible action below.** Reserve the allocation, verify its owner and prerequisites, then release the work. Explain significant choices with the deciding fact. Reconsider at a checkpoint if new evidence changes the plan.

| Need | First choice | When to change |
|---|---|---|
| Same owner and unchanged mandate | Use an existing active Worker or supported follow-up | The earlier attempt is stale, compromised or outside the context boundary |
| Bounded research, routine editing or close collaboration | Native Worker with a self-contained brief | The assignment needs a control or context boundary unavailable in this host |
| Independent finding | Native clean start with `fork_turns=none` where supported | For code review, consider the managed-only App Server RPC `review/start` on a fresh bound thread only if mode, permissions, target revision and controller capabilities pass the same eligibility checks. A fresh context still shares files unless separately isolated |
| Separate addressable history, independent continuation or a verified session-specific policy | Fresh App Server thread with a scoped brief | Reject the route if the controller cannot enforce the policy or collect the result |
| No eligible route | Continue independent work, adjust allocations or return the exact blocker | Re-evaluate when a capability, prerequisite or authorization changes |

**Worker-initiated help.** A native Worker sends a `child_request` to its delegator. A session Worker can return the same [bounded proposal](orbit-app-server.md#1-delegation) in its public answer. Validate the actual source, then choose an existing finding, a new Worker, deferral or refusal. Preserve requester and allocating owner separately. The delegator can open a new session without a user routing decision. The Worker receives only the answer it needs.

**Managed Leader choosing Native.** A managed Leader returns a launch decision to the next active root Coordinator. The root verifies the caller, allocation, revision, capacity and permissions, launches through native tools, registers the actual path before releasing work and relays questions and evidence back to the Leader. The Leader retains the decision and review. Queue only if the root can act and return a result within the deadline. Otherwise exclude Native. A queued request cannot wake the root by itself.

## 3. Communication that can drive work

Use the current host's coordination tools directly. Native conversations need no Orbit inbox, duplicate delivery receipts or replacement wait loop. The [App Server proposal](orbit-app-server.md) defines the adapter for crossing runtime boundaries.

**Check authorship on the first assignment and every follow-up.** Only genuine authorized human input belongs in the user channel. A model-generated brief remains a delegation even after the owner validates its scope. For managed work, verify the issuing owner, assignment revision, authority and recipient. Deliver the resulting bounded output of the actual Orbit retrieval tool through a verified SDK `ExternalMessage` or equivalent `turn/start` with `input: []` and `toolOutput` carrying that tool's name and output. Serialize delivery to a verified idle thread. Reject the managed dispatch if the target cannot consume this content with its provenance intact. Never substitute a user message or steer.

| Intent | Native path where available | Managed path where available |
|---|---|---|
| Assign and collect | `spawn_agent`, native completion reports and `wait_agent` | Apply the authorship check before the first turn. Collect the terminal event and exact public result. A bounded wait can expire while work continues |
| Ask an active Worker | `send_message` to the verified path. In the audited host this does not wake an idle recipient | Hold peer data for a verified idle turn. Never represent a peer as the user |
| Continue an idle Worker | `followup_task` can start a non-root target here | Reapply the authorship check. If the external-content path is unavailable, keep the finding with the delegator |
| Relay an actual human clarification | Use the host's supported user input path | Only an authorized user clarification within the same mandate may use `turn/steer` with `expectedTurnId`. On mismatch, reread and reclassify |
| Stop | Use available native interruption controls and verify each affected execution | Freeze admissions, interrupt the bound active turn and verify the outcome. Review partial effects before releasing resources |

Choose one queue for a deferred action. Use experimental `thread/queue/*` only after verifying support, attribution and cancellation semantics. Otherwise retain the need as pending with its owner. Never enqueue in both places. Do not assume a parent wakes on completion. Collect on its next active turn if necessary.

For a cross-runtime handoff retain only the correlation needed to route and review it, including the exact run, revision, attempts and bound turn where available. A transport response confirms submission. Only a correlated answer or explicit acknowledgment demonstrates receipt. After a disconnect recheck authority, recipient, freshness and workspace before recovering a public result from the exact turn or an approved artifact. If unavailable, request a fresh answer. Keep prompts, private messages, raw logs and credentials out of shared records.

**Changing course.** A reference to the existing specification is a clarification. A new output format changes the contract. Freeze affected dispatch, confirm a safe stop or checkpoint, inspect edits and reopen dependent work in reverse dependency order where needed. Get any missing authorization, revise the assignment and start a new attempt. Previous evidence is historical. A request to return to discussion immediately stops new writes.

**Protect control traffic.** In the managed adapter, drain protocol requests even when every Worker is occupied. Coalesce routine progress for display. Prioritize stops and native approval requests. Preserve the original reviewer and deadline. Do not replay approvals after reconnect. If an error reports `willRetry: true`, leave the attempt active and let Codex handle the retry. A lost response or slow poll never justifies a duplicate launch.

## 4. Resolving conflicts without a human dispatcher

Start with the conflict actually observed. An occupied file, an outdated edit and an incompatible business rule require different actions.

| Observation | Delegator's next move | Condition to resume |
|---|---|---|
| Two proposed writers need the same checkout | Serialize under one writer. Check user edits, other teams and actual checkout identity. Orbit reservations are advisory and team-local | Prior writer stopped, partial edits inspected and new ownership explicit |
| Parallel work requires different file states | Prefer existing Desktop Worktrees or Handoff where available to the user, or an authorized Git worktree. Check base commit, dirty and untracked inputs, ignored files, `.worktreeinclude` and any copied `AGENTS.override.md`. Name the integrator and cleanup owner | Required inputs and effective instructions verified in the destination. A separate thread alone offers no file isolation. Assume no dedicated local App Server worktree RPC |
| Patch context no longer matches | Reread the current file and diff. Check who changed the relevant lines and rebuild the smallest valid edit against current content | Existing changes preserved, scope unchanged and targeted checks pass |
| Git reports a merge conflict | Use Git's conflict state. The assigned integrator compares both inputs, resolves under the agreed contract and tests the combined result | No unresolved paths, reviewed diff and passing integration checks |
| Git merges cleanly but behavior disagrees | Reproduce the disagreement. Ask the fact owner once. The nearest common delegator resolves it from the accepted contract and sends the same finding to affected branches | Consumers verify the decision. Ask the user only for an unresolved product choice outside the mandate |

Use native diffs and Git to examine effects. Neither a shared diff nor an advisory reservation establishes authorship. `thread/revert` changes conversation history. It cannot undo file edits. Never infer permission to discard unrelated changes or reset a checkout.

**Break wait cycles.** Check dependencies together with outstanding questions and resource waits. A needs B's answer while B needs a file held by A. This creates A → B → A despite an acyclic task graph. Give B a verified read-only input, answer from evidence or arrange a controlled handoff. Escalate to the common owner when the cycle appears or one agreed answer deadline expires.

**One-slot case.** Count the team's active work allowance separately from host capacity. A verified idle checkpoint can release a turn allowance while retaining write ownership. An open native thread still counts under `agents.max_concurrent_threads_per_session`. If the only native slot is occupied, reuse the existing Worker if independence permits, defer, or choose an independently eligible managed route within the aggregate budget. Do not close a parent to manufacture capacity. Close may be unsupported or affect descendants. Verify actual release before admitting another native thread.

Use native usage readings where available. Include pending starts and unknown outcomes in capacity checks. A missing reading stays unknown. Hold new work when a required limit cannot be verified. Budget for a required review before filling every slot with optional investigations.

## 5. Worked trace with mixed runtimes

> Fix duplicate exports locally. Use a Leader for compatibility, keep existing filenames and show me the checks.

Assume Hybrid Auto, one shared-checkout writer, sufficient verified capacity and an authorized read-only managed session. This example exercises later mixed-team capabilities.

| Step | Autonomous decision | Evidence before proceeding |
|---|---|---|
| 1 | The Coordinator assigns Native A to reproduce the failure. The compatibility Leader chooses clean Native B for independent spec review | Actual paths registered. B receives only the contract and fixture references |
| 2 | B requests a separately addressable session for a two-stage legacy comparison that must resume against the same fixture after the fix. The Leader checks existing work and starts managed C | No equivalent finding. C's effective sandbox and immutable fixture verified. The brief anticipates both code versions |
| 3 | A asks which key identifies an export. C's first turn returns a fixture reference. The common owner verifies the existing rule of record ID plus destination and relays it to A and B | A responds while active. Idle B receives a native follow-up. Nobody needs to pick a runtime |
| 4 | The Coordinator accepts the reproduction and compatibility constraints, then assigns one Native writer. A patch fails because surrounding lines changed | The writer rereads the diff, preserves local edits and checks that the intended change still fits |
| 5 | After the writer stops, the Leader confirms C is idle and delivers the retrieval tool's result identifying the edited version in a new turn. A transient retry remains with Codex | C returns the exact second-turn finding against the verified edited version. The first turn cannot substitute for it |
| 6 | A fresh code review and tests check repeated records, distinct IDs sharing a name and unchanged filenames. The Leader reviews the branch. The Coordinator accepts the integrated result | Review findings, test outcomes and unresolved limitations reported. No publication |

If C's independent continuation is unnecessary, keep the work native. Without the explicit Leader request the Coordinator makes the same decisions directly.

## 6. How to prove autonomy helps

Compare paired Native and Hybrid Auto runs on identical fixtures, with pinned App Server trials where authorized. Start with simulated capabilities and then use a disposable workspace. The following are proposed acceptance cases.

| Fixture | Required observation |
|---|---|
| Clean native review suffices, or an exact read-only result already exists | Zero unnecessary managed launches and zero human routing prompts |
| Native-only mode, or a managed recipient lacking verified external-content support | No managed review in Native mode. Reject generated first briefs and follow-ups that would appear as human input |
| Two branches request the same check, then one cancels | One producer, remaining consumer receives validated evidence. A mandated independent opinion remains separate |
| Idle native recipient, idle root or unreachable Leader bridge | No false acknowledgment or implicit root wake. Use the supported non-root follow-up or return a blocker |
| Peer clarification arrives mid-turn, then a human changes the contract | No peer steer, duplicate queue entry or stale acceptance. Revised work gets a new attempt |
| One open native slot, reciprocal waits or an inherited sandbox exceeding permission | No extra native launch, unsafe close, unauthorized fallback or deadlock loop |
| Burst of 100 updates, stop, unrelated approval and retryable error | Stop freezes affected work. Approval reaches the trusted handler. No custom retry or approval replay |
| Dirty checkout, omitted ignored fixture, patch failure or semantic conflict after clean merge | Verify inputs, preserve unrelated work and require integration evidence. No history-based file rollback |
| Review complete but tests failing, stale turn, uncertain dispatch or missing usage | No automatic acceptance, duplicate launch or invented cost |

Measure verified outcomes, human interruptions by reason, duplicate launches, time to first useful evidence, elapsed time to acceptance, waiting capacity and reopened work. Compare native usage only where attribution is reliable. Advance Auto only if the required cases pass, authority boundaries hold and acceptance quality is preserved.
