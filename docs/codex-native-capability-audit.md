# What Orbit can reuse from Codex

**Design audit · Orbit 0.6.0 · 31 December 2026**

Keep Native as the first choice. A Worker can already investigate in its own native thread and return a finding. Add a managed thread when the assignment needs a separate addressable history or control across turns. For both routes, preserve one owner who can accept the result against the assignment.

[Delegation](#delegation) · [Session control](#session-control) · [Permissions](#permissions) · [Files and review](#files-and-review) · [Pilot](#pilot) · [Reproduce](#reproduce)

This audit informs [App Server integration](orbit-app-server.md) and [autonomous coordination](orbit-autonomous-coordination.md). The baseline is [Orbit 0.6.0](https://github.com/shawn-lou/agents/commit/e5967d9b5c6fd0579694c8c05cc3d2ab9d13d37c). No managed launch, desktop interaction or recovery test was performed for this audit.

**How to read the tables.** *Reuse* means call an existing mechanism on its own surface. *Gate* means a particular runtime, permission or experiment is required. *Orbit* marks a coordination responsibility for which the examined interfaces provide only part of the answer. An available UI action, a model tool and a client RPC are separate kinds of evidence.

## Delegation

| Need | Existing mechanism and evidence | Orbit decision |
| --- | --- | --- |
| Start coordination on request | [Skills][skills] package instructions. [Codex subagents][agents] can follow an explicit request or applicable project or skill instructions. | **Reuse** the [Coordinator skill](../dashboard/plugin/skills/coordinator/SKILL.md). Keep the current explicit Leader rule. The panel stays observational. |
| Parallel investigation, follow-up, stop | Codex handles native spawning, result collection, follow-ups and closing. Supported clients expose native threads. In the audited host, a fresh Worker can start without conversation history. | **Reuse** native delegation even for a fresh read-only opinion if context and permission requirements are satisfied. A history-free conversation still sees applicable files, instructions and tools. |
| Ask a native peer | This host exposes agent listing, directed messages, follow-up, wait and interrupt. A message to an idle target gives no wake guarantee. Follow-up targets a non-root agent. | **Gate** by the exact host contract. Prefer an active peer for a dependency question. Route through its delegator if unreachable. Treat a wait timeout as an unfinished wait. Never assume a root can be awakened. |
| End a branch | [Native controls][agents] differ across app, CLI and IDE. This host exposes interruption. Some hosts may expose a separate close or descendant operation. | **Gate** close and cascading behavior separately. Track affected descendants, verify terminal outcomes and inspect partial effects. Closing a view is unrelated to stopping work. |
| Configure specialization | [Native profiles][agents] resolve role, model and effort. Fixed profile fields can override spawn choices. Parent permissions, provider and MCP servers carry over. | **Reuse** existing profiles or scoped briefs. Check requested settings against the effective selection. Do not use role instructions as an enforced sandbox. |
| Limit parallel work | [Configuration][config] includes `agents.max_concurrent_threads_per_session`, counting open spawned threads excluding the primary. | **Orbit** accounts for simultaneous work across independent sessions, including uncertain launches. An idle native thread may still occupy a host slot. Never multiply team limits by the number of sessions. |
| Ask for another session | Native delegation supplies a return channel. The examined App Server requests expose no generally callable native spawn under a chosen parent. | **Orbit** validates a Worker request in the known assignment return, then lets its authorized delegator reuse work or launch. Keep requester, allocator and execution distinct. |
| Run a one-shot job | [`codex exec`][batch] handles batch jobs, JSON events and structured results. The [Python SDK][sdk] supports thread lifecycle, streaming and external content. | **Gate** an isolated SDK comparison before implementing a transport. The [SDK installation][python] includes a runtime. Verify and pin the actual executable, event coverage, approval handling and shutdown. Keep Native dependency-free. |

## Session control

The [App Server guide][server] defines the wire protocol. Method names below were also checked against the local bindings described under [Reproduce](#reproduce). “Default” refers to generation without the experimental flag. It conveys no account entitlement or stability guarantee.

| Need | Existing mechanism and evidence | Orbit decision |
| --- | --- | --- |
| Connect a client | Private stdio uses newline-delimited JSON, omitting the JSON-RPC version field. Send `initialize` once per connection, wait for its response, then send `initialized`. | **Reuse** a proven client when possible. Isolate the two protocols' pipes. Service incoming requests continuously. The documented WebSocket overload code `-32001` is transport-specific. |
| Launch a fresh Worker | `thread/start` returns a thread and effective settings. `Thread.id` addresses it. `sessionId` can group a tree. `parentThreadId` describes native ancestry. | **Orbit** binds the exact returned thread to the team, attempt, verified host, account and storage namespace before dispatch. No desktop sidebar or launch-link guarantee. |
| Continue or branch | `thread/resume` attaches to a thread and can restore dynamic tools. `thread/fork` copies history, records `forkedFromId` and accepts a finished `lastTurnId`. | **Gate** attachment on ownership and renewed policy checks. Prefer fresh context for independent review. A fork is neither a new checkout nor proof of delegation. |
| Attribute work | `turn/start` supports `parentTurnId` and `rootTurnId` when known. A start on a busy thread can join existing work. | **Reuse** attribution where available. Serialize starts per thread, require verified idle state and reconcile the returned turn ID with early events. Attribution conveys no authority. |
| Relay agent evidence | [SDK ExternalMessage][external] supplies another system's content as the entire input. The [wire equivalent][server] is `turn/start` with `input: []` and `toolOutput` naming the supplying tool and output. It can reach an active turn. | **Gate** on a bound source and exact recipient. Preserve tool provenance and user priority. For the pilot, deliver at an idle checkpoint. An accepted RPC does not prove the recipient understood or resolved the question. |
| Change ongoing work | `turn/steer` requires `expectedTurnId` and accepts user input without configuration overrides. `turn/interrupt` targets a thread and turn. | **Reuse** steer for an authorized current user clarification. Keep peer reports as external content. Freeze affected dispatch on a stop and wait for the actual terminal state, including completion racing cancellation. |
| Queue or continue toward a goal | `thread/queue/changed` appears by default, while queue mutation and listing methods appear only with experimental bindings. `thread/goal/get`, `set` and `clear` manage one thread's objective and budget. | **Gate** queue operations. Leave goals unchanged without authority. A host queue cannot establish cross-team dependencies, revision validity or a global budget. Keep pending assignments in the existing registry. |
| Observe a run | `thread/status/changed` can indicate `waitingOnApproval` or `waitingOnUserInput`. Use `turn/started`, `item/agentMessage/delta`, `item/completed`, `error.willRetry` and `turn/completed`. | **Reuse** events. Keep retries in flight. Terminal outcomes are completed, interrupted or failed. Respect moderation and unknown message phases. A completed item, delta or last reply cannot settle the task. |
| Find a known thread | `thread/list` defaults to interactive sources and does not default to current-account-only. Use `currentAccountOnly`, `includedThreadIds` and `sourceKinds` where supported. `thread/loaded/list` describes in-memory state. | **Gate** discovery on scope. Missing results can reflect filters or storage. A loaded thread, title or recent timestamp proves no ownership. |
| Inspect history and reconnect | `thread/read` is passive. Page `thread/turns/list` and `thread/items/list` by known ID. `thread/resume` supports `excludeTurns: true`. `thread/unsubscribe` may lead to unloading. | **Reuse** persisted history. Deduplicate overlapping anchors, handle unsupported item pagination and surface gaps. Do not assume complete event replay, automatic resumption or survival after process exit. |
| Recover an ambiguous dispatch | RPC IDs correlate responses. No exactly-once start guarantee was established. | **Orbit** stores a minimal launch receipt and exact binding. On uncertainty reserve capacity and reconcile the bound operation. Never blindly repeat a lost start or adopt the newest thread. |
| Display progress and cost | `thread/tokenUsage/updated`, `turn/diff/updated` and status events supply observations. `optOutNotificationMethods` suppresses named notifications. | **Reuse** [Attention and Usage](../dashboard/README.md) with explicit coverage. Keep terminal and decision events enabled. Avoid duplicate counting when two sources show the same turn. Exclude raw diffs and private content from the registry. |

## Permissions

Use the [App Server account, configuration and approval methods][server] and the [upstream checkpoint contract][upstream]. These checks belong in the execution adapter. The dashboard and role prompts cannot grant permissions.

| Need | Existing mechanism and evidence | Orbit decision |
| --- | --- | --- |
| Identify the execution context | `account/read` with `refreshToken: false` can return a null account or null `userId`. An API-key account type supplies no unique user identity. | **Gate** control on a verified host binding. A display name, email, repository path or tool argument cannot replace it. Leave login, account switching and token handling with Codex. |
| Discover constraints | `config/read`, `configRequirements/read`, `permissionProfile/list`, `model/list` and `modelProvider/capabilities/read` describe different layers. A successful null requirements value means none configured. | **Reuse** scoped reads. A failed read leaves constraints unknown. Verify the returned workspace, model, effort, provider, approval settings and sandbox before sending work. Do not rewrite settings to pass the check. |
| Establish actual tool access | Inspect `mcpServerStatus/list`, `skills/list`, `app/list` and loaded instruction sources. App metadata distinguishes `isEnabled` from `isAccessible`. The local `ThreadStartResponse` explicitly warns that saved `disabledPluginIds` do not filter capabilities. | **Gate** on enforced tool limits. Inventory alone cannot prevent recursive launch or side effects. Keep privileged controls outside unverified child reach. Verify again on resume. |
| Keep the pilot read-only | `sandbox: "read-only"` requests file restrictions. Effective `readOnly.networkAccess` is a separate flag. Native agents inherit parent settings. [Project MCP servers][batch] can execute outside the sandbox. | **Gate** filesystem, network and tool effects separately. Use an isolated operator harness if the host cannot distinguish authorized callers. Decline the launch if the required limits cannot be enforced. |
| Handle approvals | Command, file change, permissions, user input and MCP elicitation requests have distinct response types. `serverRequest/resolved` may mean cleanup. Managed `humanCommand` checkpoints require compatible experimental capabilities. | **Reuse** trusted host decisions. Verify `approvalsReviewer: "user"` where human review is required. Grant no expansion in the pilot. Send a typed denial or cancellation when supported, otherwise stop and report uncertainty. Never auto-answer or replay consent. |

## Files and review

| Need | Existing mechanism and evidence | Orbit decision |
| --- | --- | --- |
| Separate concurrent editors | [Desktop Worktree and Handoff][worktree] create or move checkouts. [Git worktree][git] supports independent working trees with shared repository metadata. No dedicated Worktree, Handoff or merge RPC appeared in either client request set. | **Reuse** a verified existing checkout. An authorized operator can prepare a worktree. For automation prefer Git over desktop emulation. Keep the first pilot read-only. |
| Preserve local inputs | Desktop can include unstaged changes, copy ignored matches from `.worktreeinclude` and automatically copy ignored `AGENTS.override.md`. A plain Git checkout at a commit has different inputs. | **Gate** on verified base, local changes, untracked inputs, applicable instructions and setup. Review copied files before use. A shared commit alone cannot establish equivalent evidence. |
| Prevent write collisions | [Patch matching][patch] checks file context. [Orbit reservations](../dashboard/plugin/teamwork.py) advise participants within one team. Neither mechanism excludes an external editor. | **Orbit** serializes writers in a shared checkout and checks for changes before handoff. Use isolated checkouts for parallel writers. Never infer authorship from an aggregate diff. |
| Request a code review | [`review/start`][server] runs inline on the supplied thread in this version. Targets include changes, branch, commit and custom instructions. | **Reuse** the reviewer for code findings. Start a fresh thread first for independent review. Bind findings and verification evidence to a specific assignment revision. The owner decides acceptance. |
| Inspect, integrate or undo | [Desktop review][review] supports per-hunk stage, unstage and revert. [Git merge][merge] handles integration and conflicts. `thread/revert` truncates paginated conversation history only. | **Reuse** standard review and Git tools under explicit authority. Name an integration owner, test the combined result and preserve unrelated edits. No automatic rollback or worktree removal on cancellation. |

## Pilot

**Cut from the first build.** Skip a native agent scheduler, generic peer inbox, custom transcript store, approval or login UI, checkout manager, patch engine and merge editor. Defer experimental queues, automatic reconnect, child launch privileges and unattended execution. Reuse the [task registry](../dashboard/plugin/teamwork.py) for prerequisites and revisions. Add only the binding, command receipt and review state needed to connect one managed attempt to it.

The following are proposed checks. Use disposable projects, explicit test authority and a separate host context. Record binary, client version, effective policy and sanitized observations for each run.

| Trial | Pass condition | If it fails |
| --- | --- | --- |
| Native baseline | A history-free native Worker returns an independent answer. Test active delivery, idle follow-up and interruption separately. | Restrict the route to demonstrated controls. Use the delegator for unresolved delivery. |
| SDK versus direct stdio | The same target binary and policy produce equivalent thread and turn identities, typed request handling, terminal evidence and shutdown behavior. | Choose the smallest supported client that satisfies every required operation. Treat batch execution separately. |
| Single managed read | No privileged child tools, writes or unauthorized network effects. Confirm exact thread, turn and scoped result. Check actual desktop listing separately. | Block unverified execution. Keep sidebar visibility optional. |
| Mixed delegation | Two simultaneous requests for equivalent evidence reuse one admissible check. A distinct independent review gets its own attempt. A stale result releases no dependent task. | Serialize review and disable uncertain reuse. |
| Permission and identity changes | Missing identity, a substituted reviewer, unexpected approval and account switch each prevent the prohibited action. No stale answer can grant access. | Restrict the pilot to an isolated harness or stop. |
| Lost response and shutdown | Simulate a dropped start response, duplicate completion, late event, controller exit and interruption race. No duplicate execution or false acceptance. | Keep the attempt unresolved and charged against capacity. |
| Checkout and review | Before allowing writers, compare a dirty source, managed worktree and plain Git checkout using harmless fixtures. Confirm changed instructions, conflict detection and preservation of local edits. | Continue read-only or permit a single separately authorized writer after checks. |

## Reproduce

Inspected `codex-cli 0.180.0-alpha.5.1` on Windows. Default TypeScript bindings contained **114** distinct client requests. The experimental set contained **200**, adding **86**. Both sets contained **10** server request names and **90** server notification names. Counts describe names only. A field or behavior may still be experimental. Published references and the upstream main branch can change independently of an installed binary.

Run the following in a disposable directory with the target CLI on PATH. It writes only generated bindings under a fresh temporary directory and does not start a Worker.

```powershell
codex --version
codex app-server --help
$root = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
codex app-server generate-ts --out "$root/default"
codex app-server generate-ts --experimental --out "$root/experimental"
foreach ($kind in 'ClientRequest', 'ServerRequest', 'ServerNotification') {
    $names = @{}
    foreach ($mode in 'default', 'experimental') {
        $matchesByLine = Select-String -Path "$root/$mode/$kind.ts" -Pattern '"method": "[^"]+"' -AllMatches
        $names[$mode] = @($matchesByLine.Matches.Value | Sort-Object -Unique)
        "$mode $kind $($names[$mode].Count)"
    }
    Compare-Object $names.default $names.experimental
}
```

Compare the actual fields in `Thread.ts`, `ThreadStartParams.ts`, `ThreadStartResponse.ts`, `TurnStartParams.ts`, `ThreadListParams.ts`, `ReviewStartParams.ts`, `ThreadRevertParams.ts`, `GetAccountResponse.ts` and `SandboxPolicy.ts` under each generated `v2` directory. Check the host's native tool descriptions separately. A generated App Server schema cannot establish a desktop control, a live account entitlement or native tool availability.

[agents]: https://learn.chatgpt.com/docs/agent-configuration/subagents
[config]: https://learn.chatgpt.com/docs/config-file/config-reference
[skills]: https://learn.chatgpt.com/docs/build-skills
[server]: https://learn.chatgpt.com/docs/app-server
[upstream]: https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md
[sdk]: https://learn.chatgpt.com/docs/codex-sdk
[external]: https://learn.chatgpt.com/docs/codex-sdk#pass-content-from-another-system
[python]: https://github.com/openai/codex/blob/main/sdk/python/README.md
[batch]: https://learn.chatgpt.com/docs/non-interactive-mode
[worktree]: https://learn.chatgpt.com/docs/environments/git-worktrees
[review]: https://learn.chatgpt.com/docs/code-review?surface=app
[git]: https://git-scm.com/docs/git-worktree
[merge]: https://git-scm.com/docs/git-merge
[patch]: https://github.com/openai/codex/blob/main/codex-rs/apply-patch/src/file_update.rs#L63-L145
