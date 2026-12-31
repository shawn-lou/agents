# Orbit design proposal · Independent Codex sessions as Workers

**Decision requested** — Approve a local, read-only comparison of native delegation and one independent session. Implement only the capabilities the comparison shows Orbit needs. Keep the user's conversation as the control point. Let the Coordinator and any explicitly requested Leader choose how each assignment runs and how its participants communicate. Give them one new option, a fresh Codex thread with its own context that Orbit can address through App Server. Preserve Native as the default for existing installations.

**Status** — Proposed against [Orbit 0.6.0](https://github.com/shawn-lou/agents/commit/e5967d9b5c6fd0579694c8c05cc3d2ab9d13d37c). This is a design, with no changes to installed tools, role prompts or permissions. Protocol evidence comes from [OpenAI's App Server guide][protocol], the [upstream implementation notes][upstream] and schemas generated with local `codex-cli 0.180.0-alpha.5.1`. Real launches, recovery, approval routing and desktop behavior still require experiments.

**Read next** — [Codex capability audit](codex-native-capability-audit.md) · [Delegation](#1-delegation) · [Execution architecture](#2-execution-architecture) · [Protocol](#3-app-server-protocol) · [State and recovery](#4-state-and-recovery) · [Communication](#5-communication) · [Dashboard](#6-dashboard) · [Delivery](#7-delivery-and-decision-gates). The companion [autonomous coordination proposal](orbit-autonomous-coordination.md) covers routing decisions and examples in depth.

## 1. Delegation

The user chooses the outcome, limits and optional constraints. The delegator decides whether to split the work, which execution mechanism fits each part, and when to contact another participant. Orbit checks those choices against the authorized scope and available capabilities. The dashboard is optional.

**Use the smallest sufficient mechanism.** First inspect the active host's [native subagent controls][native]. Reuse its spawn, wait, direct communication, follow-up, interrupt and close operations wherever supported. A native Worker with no conversation history can already give an independent review on a host that supports that option. A fresh context alone rarely justifies App Server. Choose a managed thread when the assignment needs a separately addressable lifecycle, explicit later resumption, a verified distinct execution profile or a user pin. If neither route satisfies the mandate, return the specific missing capability.

Orbit owns the cross-runtime assignment, delegation authority, correlation and acceptance decision. Codex owns execution, history, model access, sandboxing, native approvals and runtime recovery. The [capability audit](codex-native-capability-audit.md) inventories what is available at each layer. Treat an SDK method, a schema entry, a desktop feature and a control exposed to the active model as four different claims.

| Team mode | Available ways to run a Worker | Decision authority |
| --- | --- | --- |
| Native | Existing Codex subagent tools | Preserve today's delegation and messaging. Orbit starts no additional App Server process. |
| App Server | Independent Codex threads for delegated work | The main conversation stays in its host. A delegated Leader, if requested, also has its own thread. |
| Hybrid | Both, even within one branch | Auto lets each authorized delegator choose per assignment. Honor a user pin within the allowed mode and permissions. |

This extends the [existing roadmap](agent-architecture.md#deferred-roadmap-item). All three modes can run locally. Remote execution, cloud routing and cross-provider messaging are separate decisions. An opt-in applies to one team and its direct follow-ups. A later unrelated team starts Native. Opening the dashboard grants no authority.

After the pilot, offer a trusted personal preference, optionally scoped to a verified project, to use Hybrid Auto for future explicitly coordinated teams. This saves the user from repeating mode and routing choices. A current user instruction takes priority. A repository file cannot opt the user in, activate coordination or expand permissions.

### Example of a mixed team

> Investigate duplicate CSV exports. Use a Leader for compatibility checks. Give me a diagnosis and a test plan. Keep the repository unchanged.

```mermaid
flowchart TD
  C["Coordinator · original chat"] --> A["Native Worker · trace export"]
  C --> L["Requested Leader · independent thread"]
  L --> B["Session Worker · Windows behavior"]
  A -. "requests an independent check" .-> C
  C --> D["Session Worker · duplicate reproduction"]
  D -. "reviewed finding" .-> A
  B -. "evidence" .-> L
  L -. "combined result" .-> C
```

The Coordinator keeps the short trace close to the current conversation. The Leader needs an addressable Windows investigation that can resume against a later fixture after the first client exits. That route requires a verified resume path. The trace Worker discovers a second hypothesis and requests a fresh session. The Coordinator first checks existing findings and a history-free native route. In this example the reproduction must use a separately verified read-only profile that the native Worker cannot select. The Coordinator allocates the managed check and returns the finding. No user decision is required within the agreed limits. A decision to fix the bug would expand the assignment.

**Worker-initiated sessions.** The request can originate inside either kind of Worker. Preserve the [current role boundary](../dashboard/plugin/skills/coordinator/SKILL.md). A Worker can propose a child and continue independent work. Only the Coordinator or a Leader explicitly authorized for that branch can allocate it. Record the requester separately from the accountable owner. Do not silently promote the requester to Leader.

| Initiator | How a new session starts | How the result gets back |
| --- | --- | --- |
| Coordinator or native Leader | Use the controller after validating the caller's allocation. If a Leader lacks an authenticated control channel, send the intended command to the Coordinator for execution within that allocation. | Poll a bounded wait or read the result on the next active turn. |
| Native Worker | Send a `child_request` to its delegator using native messaging or the normal assignment return. No App Server credentials or team administration tools needed. | Delegator sends a native follow-up to the exact Worker when supported, or incorporates the finding itself. |
| Session Worker | Return a structured `child_request` in a completed public answer. The controller checks the originating thread and turn. Prefer the existing return path over a new tool. | Delegator reviews the answer and sends a follow-up turn to the requesting thread, or queues it for the next explicit continuation. |
| Session Leader | Return a bounded launch decision through the same verified channel. The broker executes it only inside the delegated allocation. No need to ask the Coordinator to choose the runtime again. | Resume the Leader with the result under its continuation allowance. Route issues beyond its authority upward. |

**When a Session Leader chooses Native.** Only the root chat has the required native launch channel in this design. If it can act within the deadline, retain a pending decision reference for the Coordinator's next active turn. The Coordinator validates the allocation, revision, capacity and prerequisites, dispatches the chosen native Worker, registers the actual returned native path before work starts and forwards the binding and subsequent result to the Leader. The Leader retains ownership and its routing decision. If the root cannot be reached in time or a result cannot get back, exclude Native before selection. If a previously available route disappears, return the undelivered decision to the Leader for replanning.

**Optional later shortcut.** A delegator could preallocate one narrowly defined session to a Worker. The Worker triggers that slot when its condition holds. Fix the objective, checkout, deadline, read permissions, remaining turns and maximum depth at allocation. Consume the slot once under the controller's lock. The resulting Worker receives no slots. Ship this only after enforcing caller identity and quota across tool invocations. An instruction in a prompt cannot enforce that restriction.

Proposed request from the trace Worker, carried as data in its return. The controller derives sender identity from the delivery channel.

```json
{
  "kind": "child_request",
  "messageId": "check-duplicate-1",
  "objective": "Compare retry paths for repeated export IDs",
  "neededFor": "trace",
  "scope": "Read the export handlers and tests only",
  "evidence": "Two call sites and a minimal reproduction plan",
  "preferredRuntime": "app_server"
}
```

Keep the task dependency graph separate from the reporting tree. A child can check a hypothesis while its requester is running. If the requester needs that answer to proceed, record a wait relationship. Reject circular waits and never make the child depend on completion of its waiting parent.

## 2. Execution architecture

```mermaid
flowchart LR
  R["Root chat · Coordinator"] -->|"native tools"| N["Codex subagents"]
  R -->|"bounded MCP calls"| M["Orbit controller · one owner per team"]
  M <-->|"one supported client"| S["Local codex app-server"]
  S --> T1["Thread A"]
  S --> T2["Thread B"]
  M <-->|"intent, receipts, bindings"| D[("Orbit SQLite")]
  E["Other MCP instances"] -->|"read only"| D
  V["Live dashboard"] --> E
  E -->|"read only"| H["Codex metadata"]
```

**First experiment.** Use the official [Python SDK][sdk] in an isolated operator harness. Published builds use a pinned runtime. For a deliberate comparison against the installed CLI, select that exact executable via `CodexConfig(codex_bin=...)` and record the SDK and binary versions. Check the [SDK API][sdk-source] against the direct App Server schema and a small disposable protocol probe. A convenience method returning only final text cannot prove turn identity, policy, cancellation or recovery. Inspect supported lower-level access before declaring a gap.

**One client.** If the SDK passes the required gates, delegate process lifecycle, framing, response correlation and event handling to it. Keep the optional dependency out of Native installs and the standard-library dashboard. If a gap affects only an optional feature, disable the feature. If a required operation is absent, document a reproducible failing case and evaluate a minimal direct adapter for that version as a separate decision. Never ship two competing transports or switch clients in the middle of an attempt.

**Plugin integration after the experiment.** Lazily open one client for the controlling team on the first authorized session command. Begin with one thread and one compatible execution policy. Never inherit the main chat's thread identifier as Worker identity. The [synchronous MCP dispatcher](../dashboard/plugin/orbit.py#L226-L271) must remain responsive while the client drains events and handles server requests. Keep MCP stdout private to MCP, bound each wait, prioritize stops and permission requests over progress and reconcile gaps. The dashboard reads projections through its existing MCP bridge. No database transaction spans a subprocess round trip.

**Ownership.** A controller holds an exclusive local lock and a persisted generation number for the team. Only that generation can commit transitions. Other plugin instances read sanitized state and return `controller_unavailable` on unsupported control calls. A stale heartbeat signals suspicion. A generation check fences local writes but cannot withdraw a command already sent to Codex. Require proof of old controller shutdown and reconciliation before dispatching again.

**Trust boundary.** The existing [team tools](../dashboard/plugin/teamwork.py) accept caller-supplied paths. A team ID, path, model reply, copied token in a prompt or thread ID alone cannot authorize execution. Require a trusted host-bound origin for controller creation and subsequent commands. If the host cannot distinguish a root call from an inherited child tool call, restrict the experiment to a dedicated operator-controlled harness. Do not expose privileged launch tools to every model. Validate immutable grants independently of mutable task rows. Verify the effective filesystem policy and network policy separately. A read-only workspace does not constrain every connector or network call. Isolate startup hooks, plugins, MCP tools, native spawning and nested controller launches before admitting a managed child. Exercise these restrictions with harmless fixtures. A tool list or disabled-plugin field cannot prove containment. If the environment cannot enforce the chosen limits, that launch profile remains unavailable.

**Lifetime.** Closing the dashboard does nothing to a Worker. The first version offers no guarantee after the controlling MCP process exits. On orderly shutdown freeze new work, request interruption of owned active turns, drain acknowledgments and terminal events within a deadline, then mark unverified attempts uncertain. After a crash do not assume child processes stopped. If host tests show frequent MCP replacement, first recover known threads with the supported resume API. Consider a separate supervisor only for a measured requirement for execution during disconnection. Do this before promising unattended work.

| Alternative | Why defer it |
| --- | --- |
| Connect to the desktop's private App Server | Ownership, approval routing and lifecycle have not been established. A separate process is easier to test. |
| Launch a fresh CLI process for every message | Loses a continuous channel for approvals, steering and completion events. Useful as a comparison for simple batch jobs. |
| Always-on service or browser control plane | Adds installation, trust and recovery obligations to every Native user. |
| Fork the parent for each assignment | Copies unrelated context and offers no filesystem isolation. Prefer a minimal brief. |

## 3. App Server protocol

**What a session means.** A managed Worker gets a fresh durable Codex thread via `thread/start`, followed by one or more turns. Orbit owns the delegation edge. The examined schemas expose no general RPC to create a native child under an arbitrary parent. `Thread.id` identifies the thread. `sessionId` may describe a wider tree. `parentThreadId` and `forkedFromId` describe different relationships. Turn attribution fields do not confer control. Do not promise that an independently started thread appears in the desktop sidebar, opens there, or wakes the existing chat.

The [official protocol][protocol] and [upstream notes][upstream] evolve. Generate the schema with the actual target binary using `codex app-server generate-ts --out <temporary-directory>`. Compare default and experimental schemas separately. Pin tested client/server combinations. Disable unsupported operations individually. The table below describes wire behavior for testing SDK coverage. Avoid reimplementing it when the supported client can perform the operation.

**Preflight and reattachment.** Initialization negotiates a connection and supplies no complete methods catalog. Probe read-only operations against the chosen version. Inspect `account/read` with `refreshToken: false` and verify the account and provider without reading credentials. A nullable or missing user ID, including API-key configurations, cannot establish account continuity. If the required namespace cannot be proven, disallow cross-process reuse. Inspect `config/read` for the target `cwd`, `configRequirements/read`, `model/list` and `mcpServerStatus/list` where supported. Respect managed requirements and the user's model and effort choices. Keep only pass/fail observations and minimal nonsecret identifiers. Recheck on resume and on policy changes. Do not change settings, authenticate a new account or silently substitute a runtime.

| Stage | Codex operation | Orbit checks |
| --- | --- | --- |
| Connect | Spawn `codex app-server --listen stdio://`. Exchange newline-delimited JSON without the MCP `jsonrpc` header. Send `initialize`, await success and notify `initialized` once per connection. | Separate response IDs, server requests and notifications. Verify binary, account context and allowed configuration. No automatic login or settings changes. |
| Prepare | Inspect available models and policy. Call `thread/start` with an approved directory, model and restrictive execution settings. | Verify returned directory, model, provider, sandbox, approval policy, reviewer and instruction sources where available. Unknown required controls stop dispatch. Preserve the [model and effort policy](agent-architecture.md#model-choice-and-reasoning-effort). |
| Dispatch | Confirm a newly created idle thread. Send `turn/start` using the verified first-turn path below. | Serialize per thread. A start during an active turn can merge input. Any unexpected concurrent activity suspends control. Bind the returned turn ID, reconciling events that preceded the response. |
| Observe | Handle `thread/status/changed`, `turn/started`, `item/agentMessage/delta`, `item/completed` and `turn/completed`. | Deltas are transient. Associate completed public answers with the exact turn. A turn can finish completed, failed or interrupted. A completed message alone cannot settle a turn. |
| Change course | `turn/steer` with `expectedTurnId` for authorized user input only. `turn/interrupt` for a stop. | No configuration overrides on steer. A stale target returns a conflict. Interrupt acknowledgment means a request was received. Wait for the actual outcome. |
| Inspect or recover | `thread/read` for passive inspection. Where supported, page `thread/turns/list` and `thread/items/list` for the bound turn. `thread/resume` attaches a live client, optionally with `excludeTurns: true`. | Reconcile persisted history with buffered events by stable IDs and an overlapping anchor. Missing anchor requires a fresh read. Revalidate policy and exclusive ownership before attachment. Unsubscribe may unload a thread. |

**First-turn authority.** The controller checks the actual user mandate against the allocation and verifies the delegator, revision and disclosure limits before dispatch. Keep the approved objective separate from generated task instructions, evidence and peer content. Only a genuine user-authored request authorized for that Worker and sufficient on its own may use the user input path. Never forward the whole parent conversation.

For a generated brief, retrieve the validated assignment through Orbit's own tool and return its bounded output as external content on the fresh idle thread, using the [communication contract](#5-communication). Include only the necessary objective, scope, exclusions and evidence requirements, labeled by source. This path requires a tested Worker configuration that understands the assignment format. The allocation enforces authority independently of the content. Never mix nonempty user input with tool output or inject generated instructions into a privileged prompt. If first-turn external content is unsupported or loses provenance, exclude this route before launch. A successful continuation alone proves nothing about first-turn delivery.

Treat `thread/list` as discovery only. Source and account defaults can omit wanted threads or include unrelated ones. Neither a recent timestamp nor a matching title proves ownership. The tested schema's `disabledPluginIds` field alone does not establish tool isolation. A separate thread also incurs normal Codex usage and can persist transcripts under Codex's own retention rules.

**No automatic resume.** A changed account invalidates the binding. Inspect history passively before any authorized reattachment. Resume can depend on dynamic tools and their original handlers. If a required tool, ownership proof or policy cannot be revalidated, block attachment. Keep the last verified status and report the missing condition.

**Prefer native state.** Observe waiting flags such as `waitingOnApproval` and `waitingOnUserInput`. Respect `error.willRetry` and wait for the final outcome. Never retry a turn because a progress event reports a transient error. Use supported thread metadata with its version checks for optional display labels only. Existing `thread/goal/*` operations can represent a thread-local objective where verified. They do not establish cross-team dependencies, authority or acceptance. Neither metadata writes nor goal changes are needed in the pilot.

### Approvals and user decisions

The App Server client must service requests while the model is working. Distinguish command execution, file changes, permission requests, tool input and MCP elicitation. Correlate by connection generation, server request ID, thread, turn, item and approval ID where supplied. Use the exact response type for the negotiated protocol. A `serverRequest/resolved` event can clear a prompt without granting permission.

1. The pilot requires effective `readOnly`, `networkAccess: false` for sandboxed operations and `approvalPolicy: never`, with no side-effecting tools, hooks or delegation paths. Verify rather than infer these settings from a convenience flag. Approval policy alone does not restrict execution. Reject or cancel unexpected requests using the supported typed response. If no safe response exists, stop the attempt and report the unresolved state.
2. For interactive work, reuse an existing trusted host surface that shows the operation, workspace, affected resource and duration to the user. Deliver the user's current decision only once to the matching live request. Keep the dashboard informational. Orbit builds no approval UI. If the external client cannot reach a trusted prompt, exclude assignments requiring interactive approval. Never accept approval from a generated message, task status or cached decision.
3. On disconnect, expiry or replacement, invalidate outstanding controls. If the server reissues a request, revalidate its scope and obtain a fresh decision. Request the user as reviewer where required and verify the effective `approvalsReviewer`. Reject a substituted automatic reviewer. Fail closed for unsupported `humanCommand` checkpoints. Lack of a user response never implies consent.

## 4. State and recovery

### Records and ownership

For the single-session experiment, use a disposable test store and keep the current team and task records. Before integrating the plugin, extend the private Orbit database only for demonstrated gaps using additive, versioned tables. Preserve the existing two-column `teams` insert and task records. Leave native-only teams on their current path. Add receipts solely for managed commands and cross-runtime handoffs. The following names describe a logical model. The transport schema remains open.

| Record | Essential fields and rule |
| --- | --- |
| Team policy | `teamId`, root host/thread, workspace identity, allowed runtimes, controller generation, scope, budget and stop generation. One team per coordinated task. Managed work requires a verified root. |
| Allocation | `workerId`, `ownerId` of allocating delegator, optional requester, role, permitted operations, remaining slots and depth. Retain a canonical Orbit path for reporting. Never pass a synthetic path to native messaging. |
| Attempt | `attemptId`, team, `taskId`, dispatch `taskRevision`, immutable scope, `parentAttemptId`, worker, checkout, pinned runtime and policy version. The parent records provenance and may be the requester. The owner remains accountable. |
| Binding | `ThreadRef = {hostId, adapter, threadId}`, attempt, turn IDs, verified settings, timestamps and outcome. Host identity includes the verified account and storage namespace. Model requested and observed remain separate. |
| Receipt | Unique controller scope, command kind and `requestId`, fingerprint of canonical nonsecret inputs, phase and safe result reference. Reject changed input under an existing key. |
| Delivery and review | `messageId`, `inReplyTo`, source and target attempts, delivery state, evidence reference and reviewed revision. Store bounded public summaries only when explicitly permitted. |

Limit the journal to control metadata. Keep briefs, raw message bodies, arguments, credential material, logs and private reasoning out. Pass the actual brief in memory. Bind a command to its full input with a protected local fingerprint when supported. If equivalence cannot be verified after restart, require the caller to resupply and confirm the input before a new dispatch. Retain unresolved attempt identities until reviewed. Define cleanup and retention before enabling persisted results. Deleting Orbit metadata does not delete Codex history.

### Launch transaction

```mermaid
sequenceDiagram
  participant D as Delegator
  participant O as Orbit controller
  participant J as Private registry
  participant S as Codex App Server
  D->>O: Start task with revision and requestId
  O->>J: Validate grant and reserve attempt, budget and receipt
  O->>S: thread/start
  S-->>O: Thread ID and effective settings
  O->>J: Persist idle binding
  O->>J: Recheck scope, dependencies, stop generation and revision
  alt Authorized
    O->>J: Set running, capture new revision and commit turn intent
    O->>S: turn/start
    S-->>O: Turn ID, events and final outcome
    O->>J: Record turn and evidence reference
    D->>O: Read result and review
    D->>O: Accept with matching current revision
    O->>J: Validate delegator and record acceptance
  else Registration conflict
    O->>J: Keep idle binding, report conflict
  end
```

Use the [existing task validation](../dashboard/plugin/teamwork.py#L133-L166) in the same transaction as the turn intent. Require a registered pending task and completed prerequisites. The stored review revision is the one **after** moving to running. Hold an exclusive dispatch gate across the final stop check and sending the command. If a stop arrives after send, interrupt and reconcile. Apply request receipts to team creation too. The current [team start and preview](../dashboard/plugin/teamwork.py#L79-L130) can otherwise hide earlier tasks after a lost response and retry.

**Three independent signals** prevent false completion.

- **Assignment** keeps Orbit's pending, running, blocked, done and cancelled states. Only the delegator can accept a managed result. Enforce this on every mutation path for managed assignments, including the legacy task tool.
- **Execution** progresses from reserved to idle, dispatching, active and terminal. Show approval pending and stopping as additional conditions. Unknown execution consumes capacity until reconciled. A wait timeout ends only the wait.
- **Review** distinguishes no evidence, ready, accepted, rejected and outdated. A changed revision, scope, checkout or owner invalidates pending evidence. Persist the revision accepted and the resulting task revision atomically. Keep earlier attempts separate from the current result.

### Failure contracts

| Fault | Recovery |
| --- | --- |
| Caller loses the response | Repeating the same logical command returns the same receipt or current uncertainty. A new request ID cannot bypass the one-active-attempt constraint. |
| Process dies after sending a create or start, before storing the reply | Mark indeterminate. Inspect a known binding and verifiable correlation only. With no authoritative match, quarantine for explicit resolution. Never relaunch, change runtime or attach by recency. Local deduplication cannot guarantee exactly-once external execution. |
| Unexpected turn, duplicate event, new controller or account switch | Ignore stale generations. Suspend ambiguous ownership. Reconcile the exact thread and bound turn before further operations. Do not interrupt unknown third-party work. |
| User asks to stop or switches to discussion | Freeze affected allocations and queued work before interrupting descendants. Send native stop instructions separately. Await terminal evidence, distinguish completion racing with interruption, inspect partial edits and record remaining uncertainty before releasing reservations. No automatic rollback. |
| Terminal success with missing or malformed output | Mark review incomplete. Request a scoped correction if authorized. Never substitute another task's latest reply. |
| Budget exhausted or storage unavailable | Block new launches. Keep the interruption path available, report monitoring gaps and reconcile in-flight operations before reuse. |

**Capacity.** Pending needs use no slot. Charge admitted launch reservations, active, stopping and uncertain attempts against an atomic shared limit. A verified idle attempt retains a session allocation but releases its compute slot. A parked native agent still consumes the host’s open-thread allowance. Respect `agents.max_concurrent_threads_per_session` independently from Orbit’s active-turn budget and confirm closure before reusing host capacity. Count sessions created, active turns, continuation turns, depth and elapsed time separately. Preserve capacity for the delegator to process child results. Release a turn slot when the turn ends, even if its owner is waiting for a child. Surface usage as observed or unavailable. Token readings cannot guarantee exact monetary limits. Start the pilot with one managed Worker, one turn, no descendant allocation and an explicit deadline. Raise those limits only in tests for mixed teams.

**Files.** Independent contexts can share all files. Start read-only. For writes, first reuse a verified existing checkout. Where available, use desktop Worktrees or Handoff with the operator, or use explicitly authorized Git operations and pass the resulting `cwd`. The audited local App Server interface supplies no general worktree creation or merge RPC. Verify physical paths, Windows aliases, base commit, dirty state and transferred inputs after the operation. A clean Git worktree starts from a commit. Desktop handoff can transfer uncommitted work, and `.worktreeinclude` can bring ignored files. Check actual inputs before sharing a checkout. Never copy secrets or silently discard edits.

Use one writer on a disposable checkout before testing parallel writes. Reuse [Orbit reservations](../dashboard/plugin/teamwork.py#L168-L190) as team-local advice. A patch context check cannot lock a checkout against other writers. Verify cross-team ownership, integration and cleanup responsibility separately. Diff snapshots describe observed changes and cannot prove authorship. Reverting thread history cannot restore filesystem state. Use reviewed Git diffs and an authorized integration or recovery operation.

## 5. Communication

### Proposed Orbit interface

These are internal responsibilities for mixed teams. Map them to existing host calls and registry operations first. Do not expose a parallel set of native management tools. Keep privileged operations outside the dashboard's app-only read path.

| Operation | Inputs and result |
| --- | --- |
| `capabilities` | Report available runtime, scope, addressability, turn control, permission handling, result delivery and recovery separately. Discovery never launches a Worker. |
| `start` | Team, approved allocation, task and expected revision, selected runtime, authorized objective reference, source-labeled assignment data and request ID. Verify the first-turn path before allocating a thread. Return an attempt and receipt as soon as durable. |
| `read` / `wait` | Attempt and optional bounded wait for change. Return progress, unresolved requests, terminal outcome and evidence availability separately. |
| `deliver` | Message ID, source and target attempts, intent, expected turn where needed, revision and request ID. Return queued, submitted, acknowledged, rejected or uncertain. |
| `interrupt` | Attempt, expected turn, stop scope and request ID. Return a receipt plus each affected attempt's confirmation state. |
| `review` | Attempt, evidence references, expected task revision and decision. Return the updated task or an explicit conflict. |

**How decisions run.** A new need, result, blocker, user instruction or deadline prompts the owner to inspect native events and pending task references. Reuse existing waits and returns. No separate inbox or retry service is required. Process safety and user changes first. The controller can enforce stop conditions and execute preauthorized choices. The active delegator decides new work. Before spawning, compare existing answers and in-flight read-only requests for the same goal, revision, workspace state, evidence requirements and visibility. Subscribe compatible requesters to one result. Keep independent reviews, changes, different permissions and uncertain matches separate.

| Communication intent | Native target | Managed target |
| --- | --- | --- |
| Ask a dependency question | Direct native message to a verified address if available. | Use a tool result on an authorized idle continuation. Hold the reference while busy. |
| Relay an authorized user clarification without changing the revision | Send an update and require acknowledgment if consequential. | Steer only the expected turn. On a race, re-evaluate instead of silently starting work. |
| Follow up later | Use the host's supported follow-up operation. | Retain a pending reference for the same task and thread. Start only when idle, prerequisites hold, the revision is current and continuation is authorized. |
| Report a result | Native return to the delegator. | Read the exact completed turn, validate the return and hand a bounded summary to its owner. |

Mixed-runtime messages cross through the delegator or broker. A native address cannot target a managed thread. A transport success means submitted. Only a correlated acknowledgment or answer establishes receipt by the intended participant. Deduplicate by message ID and expire obsolete messages. On restart, an unavailable body requires reconstruction from authorized evidence or a fresh request. Do not replay consequential messages blindly.

**Preserve message provenance.** When a managed recipient is idle and authorized to continue, use the SDK's [ExternalMessage](https://learn.chatgpt.com/docs/codex-sdk#pass-content-from-another-system) to relay a bounded result from Orbit. Verify tool provenance on the selected version. The equivalent wire operation is `turn/start` with `input: []` and `toolOutput` containing the retrieval tool's name and output. External messages can join an active turn. Serialize delivery and require a verified idle target. If unavailable, let the delegator review the evidence directly. Never promote a peer answer, model-generated decision or Worker request to user input. Reserve `turn/steer` for genuine authorized user changes with a matching expected turn. Experimental queue operations stay out of the baseline. An idle continuation is a new turn and consumes budget.

**Material changes.** A user clarification such as pointing to an existing fixture can travel by steer. A changed deliverable, file boundary, permission, acceptance criterion or assignment revision requires a new attempt. Freeze affected work, confirm a safe stop or idle checkpoint, review partial effects and invalidate queued instructions and outdated evidence. Obtain authority for any expansion. Recheck the current revision and prerequisites before dispatch. A late response stays bound to the old attempt.

**Result contract.** Use `TurnStartParams.outputSchema` when supported. Validate all returns as untrusted data. A compact result carries `kind`, `summary`, `checks`, `artifacts`, `limitations` and optional `needs`. Derive identifiers from the binding. A completed turn with a validated final answer can enter review. Agent message phases can include partial answers, commentary, final answers and null. Missing or ambiguous finality requires review. Each continuation adds a new turn to the same attempt only while the assignment revision holds. Bind every evidence item to its exact team, task revision, attempt, thread, turn and item ID. Review the explicitly selected completed turn. Include an earlier check only by its own verified reference after revalidating its inputs. Never use the last message in the thread as a substitute.

**Code review.** Prefer an independent native Worker using the host's subagent controls. Reserve `review/start` for the managed App Server route. It operates on the supplied thread. Choose a fresh `thread/start` for an independent review or an explicitly approved fork for shared history. Bind the review turn and target revision. Review findings are evidence. Only the delegator accepts the assignment.

**No assumed wake-up.** While the Coordinator is active, short waits interleave with independent work. On an idle native root, leave a pending result visible in Attention and deliver it on the next active interaction. A managed Leader can receive a bounded continuation turn only under its earlier grant. If no controller survives, show the last reading and require reconciliation. A database write, open dashboard or incoming model reply cannot guarantee a new parent turn.

### What to borrow

| Source | Application in Orbit |
| --- | --- |
| [T3 subagents][t3-workers] and [addressability contract][t3-address] | Separate visible agents from controllable ones. Keep permission ceilings and workspace isolation explicit. Preserve the existing lightweight UI. |
| [T3 waits][t3-wait] and [request priority][t3-priority] | Show overdue waits separately from failed work. Direct routine questions to the owner. Surface explicit user decisions first. |
| [T3 event sink][t3-receipt] | Persist receipts and pending effects before notifying participants. Orbit needs a narrow journal for its own actions. Codex remains responsible for its thread history. |
| [LangGraph invocation persistence][invocation] and [thread persistence][continuation] | Default to fresh context for independent jobs. Serialize deliberate continuation of the same assignment. No framework dependency or shared checkpoint format is required. |

## 6. Dashboard

Phase 3 adds one scoped write path for [the selected Coordinator's settings](orbit-delegation-settings.md#preview-and-recovery). A saved edit takes effect on that Coordinator's next user turn in the same chat. The panel cannot start work or grant permissions. Activity, approvals and evidence remain informational.

```text
Export review                             Live
Team    Tasks    Messages    Usage

Attention
  Windows check     Result ready       Review evidence
  Retry analysis    Stop unconfirmed   Inspect attempt

Coordinator                                  Native
  Trace export                               Native
  Compatibility lead                        Session
    Windows check                            Session
  Retry analysis                             Session
    Requested by Trace export
```

Use one projection for Team and Tasks. Show the accountable owner in the tree and requester in details. Each row identifies runtime, observed turn state, assignment status, review state and last verified capture. Existing failure alerts remain visible. Sort explicit user decisions ahead of uncertainty, failures, blockers and review. Preserve focus, scroll and the selected session. A result link opens evidence in the panel. It cannot accept work or start another turn.

- Preserve [native collection](../dashboard/plugin/collector.py#L279-L336) and native ancestry checks. Join managed records through the root, team and exact binding. A managed thread can also appear as a separate recent root. Deduplicate only with verified namespace and thread identity. Ambiguous matches remain separate, with totals labeled incomplete. Never synthesize native spawn events.
- Keep the latest-team default, but surface older unresolved attempts separately with a run selector. Use opaque read references tied to root, run and capture. Never export actionable team handles. Do not let a reused task ID or a late response switch the active run.
- Extend [live attachment and rendering](../dashboard/plugin/orbit.py#L182-L224) with an explicit allowlist for both UI metadata and model-facing summaries. Reuse the public reply viewer with a managed data source backed by the supported thread and item reads. Avoid a new session-file scanner. The data source verifies the selected root, team, attempt and thread binding on every read. Preserve [native viewer checks](../dashboard/plugin/orbit.py#L72-L110). Return public messages on demand only. No private reasoning, prompts, approvals, raw tool output or launch data in previews or static snapshots.
- Show confirmed directed exchanges separately from pending delivery. Replace earlier usage and diff snapshots with the latest complete observations. Count cumulative tokens once per verified thread. A missing reading stays unavailable. Separate history, registry and controller health so a healthy native view can coexist with a disconnected session.

## 7. Delivery and decision gates

**Before Phase 3** — Review [delegation settings](orbit-delegation-settings.md) against the 0.8.0 implementation. Its Hybrid Auto default and existing Session environment controls supersede the earlier pilot defaults in this proposal. Each new Coordinator activation shows its own settings and asks whether to keep or change them before team creation. Implement this gate and the live editor with Phase 3 recovery and dashboard work.

**Minimum pilot.** Use a disposable fixture containing a duplicate export and a known expected finding. Run the same read-only brief first with a native history-free Worker where available, then with the SDK on one independent thread. Record sanitized versions, policy checks, IDs, evidence quality, elapsed time and the reason a managed session was necessary. Separate a successful one-turn run from later interruption and resume trials. A single run cannot establish all three.

| Probe | Pass condition | Decision if it fails |
| --- | --- | --- |
| Native coverage | Native can deliver the same evidence under the required controls, including any requested lifecycle. | Document the exact gap that warrants a managed trial. If Native fully suffices, keep this assignment Native. |
| SDK parity | Compare the selected runtime's direct schema and controlled probe with SDK observations for identity, effective policy, item provenance, terminal events and stop confirmation. | Disable unsupported optional operations. Stop the pilot on any missing mandatory guarantee. |
| First turn and continuation | Test a generated assignment on a fresh idle thread and a peer result in a separate authorized idle continuation. Verify each appears as tool output on the intended turn, with no synthetic user message. Separately verify a genuine user request. A busy thread, mixed input or out-of-scope assignment must produce no dispatch. | Disable each unproven path. Never retry generated content through a user channel. |
| Containment | Controlled fixtures show no writes, outbound sandbox traffic, inherited side tools, nested launches or automatic approvals. Typed denials reach a terminal result or visible uncertainty. | No plugin rollout. An isolated harness still requires verified containment before live model execution. |
| Distinct lifecycle | In separate trials, interrupt an owned turn, passively read the exact saved result after client exit and explicitly resume only after revalidation. Simulate account and tool drift. | Keep unsupported routes disabled. Never use desktop visibility as proof of control. |

Leave the supervisor, generic protocol client, persistent mailbox, custom retry loop, approval UI, settings editor, worktree manager, multi-writer scheduling and new dashboard controls out of this experiment. Later stages require evidence from the preceding gates.

| Stage | Work and acceptance gate |
| --- | --- |
| 0 · Compatibility experiment | Use a disposable local workspace and an authorized test account. Verify CLI schemas, host identity, child tool restrictions, approvals, actual MCP lifetime and desktop visibility. Try two MCP instances. Record every unsupported feature. If authority or containment is unproven, stay in the operator harness. |
| 1 · One read-only session | Launch one fresh thread, collect a structured diagnosis, review it from the root and stop cleanly. Prove zero workspace changes, zero unsolicited launches, no prompt leakage into Orbit and no acceptance on turn completion. |
| 2 · Mixed team | Run the export scenario with a native requester, a session requester and an explicitly requested Leader. Verify coalescing, a separate independent review, bounded continuation, no unauthorized recursion, exact reply delivery and no wake-up dependency. Test pure App Server delegation with the same contracts. |
| 3 · Recovery, settings and UI | Pass the [delegation settings checks](orbit-delegation-settings.md#phase-3-implementation), including configuration changes during recovery. Drop replies at every journal boundary. Race two controllers, replay an approval, disconnect mid-turn, switch accounts, reuse a task ID and cancel while a child completes. Expect no blind retries, false acceptance or cross-session replies. Check narrow and wide panels, aggregate usage and private exports. |
| 4 · Controlled writes | Require a working trusted approval path and verified sandbox. Test Windows aliases, overlapping checkouts, dirty inputs, stale reservations, partial edits and manual integration. Enable parallel edits only after single-writer recovery passes. |
| 5 · Optional autonomy | Evaluate preallocated slots and longer-lived supervision independently. Measure time to first useful result, duplicate dispatches, unnecessary user interruptions, unresolved stops, usage and review errors against Native. Retain only improvements supported by trials. |

**Implementation map.** Add a thin adapter for the selected client under [dashboard/plugin](../dashboard/plugin/) only after the pilot establishes a gap. Keep controller policy and reconciliation independent of the client. Reuse [teamwork.py](../dashboard/plugin/teamwork.py) for transactional validation, [orbit.py](../dashboard/plugin/orbit.py) for MCP boundaries, [team.js](../dashboard/plugin/ui/team.js) and [app.js](../dashboard/plugin/ui/app.js) for presentation. Extend [tests](../dashboard/tests/) with a deterministic fake App Server, subprocess integration, privacy fixtures and a browser bridge. Change [Coordinator](../dates/codex/coordinator.toml), [Leader](../dates/codex/leader.toml) and the [activation skill](../dashboard/plugin/skills/coordinator/SKILL.md) only when their respective features work. Generate bundled profiles through the existing build.

Run the Python and Node suites, build and check all distributions, verify installation in a disposable Codex home, then run an explicitly authorized live trial. Report simulation, live CLI and desktop results separately. Include a representative read-only task and an out-of-scope request to deploy. A successful proposal must never turn the latter into a launch.

**Rollout and rollback.** Keep support disabled until explicitly enabled for a team. Create side tables only on opt-in, test upgrades from 0.6.0 and reject unsupported schema versions for control operations. Older clients cannot enforce managed-task rules. Require exclusive use of compatible controllers while managed work exists. To roll back, stop intake, settle or quarantine remaining work, export a sanitized unresolved list, then return to Native. Preserve the journal until reconciled. Never silently convert active attempts to native work.

**Decisions that can wait.** Choose an always-on supervisor only if process lifetime measurements justify it. Decide whether the user needs desktop-sidebar visibility after the compatibility trial. Keep direct Worker-triggered slots, durable public result storage and multiple concurrent writers off until their individual gates pass. The first managed run needs one authorized read-only thread and a verified path back to its owner.

[native]: https://learn.chatgpt.com/docs/agent-configuration/subagents
[sdk]: https://learn.chatgpt.com/docs/codex-sdk#python-library
[sdk-source]: https://github.com/openai/codex/blob/main/sdk/python/README.md
[protocol]: https://learn.chatgpt.com/docs/app-server
[upstream]: https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md
[t3-workers]: https://github.com/pingdotgg/t3code/blob/71f01202c25075e4283c1c88655407c9c217c127/docs/user/subagents.md#L1-L10
[t3-address]: https://github.com/pingdotgg/t3code/blob/71f01202c25075e4283c1c88655407c9c217c127/packages/contracts/src/orchestratorMcp.ts#L230-L250
[t3-wait]: https://github.com/pingdotgg/t3code/blob/71f01202c25075e4283c1c88655407c9c217c127/packages/contracts/src/orchestratorMcp.ts#L756-L781
[t3-receipt]: https://github.com/pingdotgg/t3code/blob/71f01202c25075e4283c1c88655407c9c217c127/apps/server/src/orchestration-v2/EventSink.ts#L1458-L1484
[t3-priority]: https://github.com/pingdotgg/t3code/blob/71f01202c25075e4283c1c88655407c9c217c127/packages/client-runtime/src/state/threadShell.ts#L189-L255
[invocation]: https://docs.langchain.com/oss/python/langgraph/use-subgraphs#per-invocation-default
[continuation]: https://docs.langchain.com/oss/python/langgraph/use-subgraphs#per-thread
