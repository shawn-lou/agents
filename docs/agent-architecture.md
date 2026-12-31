# Personalized agents across projects

**Status** — The [Codex Coordinator and Leader profiles](../dates/codex/README.md) and two format conversions are in place. The [dashboard prototype](../dashboard/README.md) uses sample activity.

## 1. One Coordinator per project, a team for each task

The **Coordinator** is the user's stable point of contact in every project. It understands the request, keeps track of decisions, and delivers the result. It can answer a question directly, assign work to a **Worker**, or ask a **Leader** to own all or part of a request. The team can change as the work unfolds.

**The Coordinator delegates implementation. Leaders usually delegate it and may also edit code themselves.** Peers can communicate directly. The team can operate with an empty profile library and the dashboard closed.

```mermaid
flowchart TD
    U["User"] <--> C["Coordinator"]
    C -->|"Small, clear task"| W["Worker"]
    C -->|"Whole request or broad outcome"| L["Leader"]
    L --> A["Worker · Implement"]
    L --> B["Worker · Review and test"]
    L -->|"When authorized"| D["Worker · Deploy and verify"]
    A <-->|"Questions and evidence"| B
```

The diagram shows one possible team. The same Worker can handle several steps, or separate Workers can provide independent review. Each reports back to the owner who delegated the work.

| Role | Decision authority | Work it performs |
| --- | --- | --- |
| Coordinator | Owns the overall result, resolves cross-team tradeoffs, and brings consequential choices to the user. | Reads, researches, analyzes, answers, plans, reviews, verifies, and writes ordinary documentation when appropriate. |
| Leader | Owns the delegated outcome and leads technical decisions within that scope. | Analyzes the request, organizes work and review, can edit code directly, and checks the combined result. |
| Worker | Chooses how to complete a bounded assignment within its agreed constraints. | Investigates, plans, implements, reviews, tests, or deploys within authorization and returns evidence. |

### Why involve a Leader?

A Leader gives a domain a decision maker, coordinates work across contributors, takes responsibility for quality, and keeps detailed investigations out of the Coordinator's context. Which benefits matter depends on the task.

Once the goal and authorization are clear, the Coordinator can pass the **whole request** to a Leader or outline one or two broad areas for Leaders to own. It can do this before investigating the cause or designing a solution. Each Leader works out the details and sends back a concise result, evidence, remaining risks, and decisions that need the Coordinator's attention.

### Where implementation begins

The **Coordinator** delegates implementation, including one-line code edits, core settings, dependencies, database changes, and deployment. Classify a document by its effect. A design note in `docs/` is ordinary documentation. An edit to instructions that control runtime behavior, such as `AGENTS.md` or an active agent prompt, gets the same treatment as a configuration change.

For a **Leader**, delegation is a preference. It leaves room for coordination and review. The Leader may write code within the authorized scope whenever that makes sense. For example, a Leader comparing two contributions might fix an interface mismatch directly, coordinate with anyone editing the same files, and ask a Worker to check the integrated result.

**Delegation preserves the user's authorization.** A request for discussion, analysis, or review gives no permission to implement a recommendation. When the user authorizes a change, the assignment carries those same limits. A Leader can choose a technical approach without gaining permission to deploy it.

These are working conventions expressed in prompts. Keep the harness's native permissions, approvals, and safeguards. Prompts cannot enforce a hard boundary, and this personal workflow needs no additional permission system.

Cursor's experiments illustrate the tradeoff. Unowned work was easy to neglect, an overloaded manager missed results, and a single integration queue slowed the whole team. Give each outcome an owner while keeping detailed execution close to the task. [Early experiments](https://cursor.com/blog/scaling-agents) · [Revised design](https://cursor.com/blog/self-driving-codebases)

## 2. How a team forms

For a quick explanation, the Coordinator can answer alone. For a small implementation, it can assign one Worker directly. For an open-ended request, it can bring in a Leader from the outset. Parallelize independent questions and keep tightly coupled reasoning together. [Google Research's comparison of 180 configurations](https://research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/)

**A role describes this assignment. A saved profile describes reusable expertise.** Either manager can use a profile, adapt it, or give an ordinary agent a fresh prompt for any role, including Leader or Planner. A Planner may simply be someone asked to map dependencies before a decision. No registry lookup, fixed hierarchy, or saved file is required. If a pattern proves useful across tasks, the user can choose to save it in [dates/codex/](../dates/codex/).

### Starting roles and profiles

Use three general roles. A reusable prompt describes the working style. The assignment supplies the domain, constraints, and desired result.

| Role | Starting point |
| --- | --- |
| Coordinator | [Coordinator](../dates/codex/coordinator.toml) guides the main conversation alongside the current project's instructions. |
| Leader | [Leader](../dates/codex/leader.toml) owns a delegated outcome, organizes work, resolves disagreements, and verifies the result. |
| Worker | Give the built-in general-purpose agent (`default` in Codex) a task prompt. No custom Worker profile is needed. |

One profile can produce several independent instances. For example, the Coordinator could start two Leaders for the same feature. One owns the export API and the other owns the download experience. Each has its own brief and working context. Either could also be an ordinary agent with a suitable prompt.

Keep planning, research, implementation, and testing as on-demand assignments initially. A **Reviewer** is a candidate for the next preset if the same review criteria recur. Create a domain-specific Leader only when repeated work calls for distinct decisions or procedures that a short brief and existing project notes cannot convey reliably.

### How much to put in a brief

When a small request is self-contained, forward the user's words verbatim. A Worker could receive this request unchanged.

> In the empty-library component, change “No agents” to “No saved agents yet” and update its existing test. Leave the rest of the UI alone.

Add context or constraints the recipient would otherwise miss. For complex work, explain the intended outcome, the relevant decisions and dependencies, what may change, and how to check the result. Let the recipient choose the method within that scope. [Anthropic's delegation lessons](https://www.anthropic.com/research/multi-agent-research-system)

### Example of a whole request delegated to a Leader

> Fix duplicate rows in CSV exports. Deploy the fix to staging and verify it there. Leave production untouched.

The Coordinator can forward this directly. The Leader investigates the cause and plans the work. It might ask one Worker to reproduce and fix the issue, a second to review the diff and test for lost rows, and a Worker with the right access to deploy to staging and check the exported data. If review uncovers a regression, the Leader coordinates the fix and recheck before deployment. The Coordinator receives the outcome and links to the checks. It only needs the debugging history if a decision depends on it.

These are possible assignments. A small task may need one Worker, and a review-only request stops at findings.

### Model choice and reasoning effort

**Version 1 enables one model per harness.** Each distribution accepts a [list of model names](#model-names-at-distribution-time) so the user can add more later. The Coordinator and every Leader pass the same target-specific choices down the team, including to agents created from a fresh prompt.

With one entry, use that model for every role and skip model selection. Keep reasoning effort independent. Start the Coordinator at modest effort. For a Leader or Worker, honor any user-specified effort and otherwise let the delegator choose a supported level for the assignment. For example, the same model might use low effort for a lookup, medium for a release plan, and high for an intermittent failure spanning several services.

| User specifies | Delegation behavior |
| --- | --- |
| Both model and effort | Use the requested combination if enabled and supported. |
| Model only | Keep the requested enabled model and choose effort for the task. |
| Effort only | Preserve the requested effort and use a compatible enabled model. |
| Neither | Use the sole model in v1 and choose effort for the task. |

Apply instructions at the scope the user names. “Use high effort for this Leader” leaves its Workers' effort open. “Use high effort for every review in this project” travels with the assignment to each Leader.

When a list contains several entries, the delegator can choose among them for each task unless the user specifies one. Consider the judgment required, uncertainty, and difficulty of verification. No role is permanently tied to a particular entry. If a request falls outside the enabled list or the harness cannot honor it, surface the conflict before proceeding with a different setting.

## 3. Direct communication and accountable decisions

Use native messages in natural language. Send updates when a finding changes the plan, a dependency clears, work is blocked, or a result is ready. This needs no JSON schema, broadcast feed, periodic heartbeat, or custom messaging service.

| Situation | Who acts |
| --- | --- |
| A factual question, interface detail, or overlapping edit | Peers exchange evidence directly and coordinate within existing assignments. For overlapping changes, agree on one writer or a safe editing order. |
| A new assignment, significant change, blocker, or unresolved disagreement | The appropriate owner decides within scope. Escalate across teams to their nearest common owner. The Coordinator asks the user when more authorization is needed. |
| A peer is unreachable or a direct route is unavailable | Ask the nearest common owner to relay the question or result. Continue independent work while waiting. |
| The user changes direction | The Coordinator alerts affected owners. They redirect or stop obsolete work, identify partial changes, and flag conclusions that need another look. |
| A contribution is ready | Return the outcome, checks, remaining uncertainty, and a reference to the original evidence. The Leader verifies the combined result. The Coordinator checks it against the user's goal. |

If a check fails, send the specific gap back to whoever owns the change. Overlapping edits and premature claims of completion are recurring problems in multi-agent work. [Anthropic's compiler experiment](https://www.anthropic.com/engineering/building-c-compiler) · [Research on multi-agent failure modes](https://arxiv.org/abs/2503.13657)

### Example with an empty profile library

Suppose the user asks for a recommendation about the dashboard's first-use experience and explicitly wants discussion only. The Coordinator could answer directly. For a deeper review, it could brief an ordinary agent as a temporary Leader.

> Recommend what a new user should see before saving any agents. Check how the repository distinguishes saved profiles from generated files. Explain what the user can safely infer and suggest one next action. Keep the review read-only.

The Leader asks one Worker to inspect [the build script](../build.py) and another to consider the wording. Both are ordinary agents with task prompts. An illustrative exchange follows.

| From → To | Message |
| --- | --- |
| Wording Worker → Build Worker | “If there are no generated files, can we say the library is empty?” |
| Build Worker → Wording Worker | “A Codex profile can exist before its first build. Count the source TOML files and exclude `_template.toml`.” |
| Build Worker → Leader | “The check compares files. It cannot confirm installation. See `distributions()` and `main()` in `build.py`.” |
| Wording Worker → Leader | “Use ‘No saved agents yet’ for zero source profiles. Could we offer to build missing files?” |
| Leader → Coordinator | “I recommend a ‘Copy starter prompt’ action. Building files would go beyond this review. Show missing outputs separately.” |

The Coordinator checks the evidence and returns the recommendation. No one implements the feature or saves a new profile.

## 4. Current context and continuity across sessions

### Keep the current conversation focused

Load the smallest relevant set of instructions, decisions, and evidence. Delegate lengthy investigations so raw logs, source dumps, and failed debugging attempts stay with the investigating Worker. The owner can inspect the original diff, log, or test result on demand. If a reference is inaccessible, include the decisive excerpt.

At a milestone, summarize what was decided, what changed, what was verified, and what remains open. A later participant should be able to continue without replaying the investigation. Native context compaction can help during a long session. A prompt cannot guarantee when compaction happens or exactly what survives it. [Codex app commands](https://learn.chatgpt.com/docs/reference/slash-commands?surface=app) · [Antigravity context management](https://antigravity.google/docs/learn/context-and-tokens/)

### Preserve knowledge across sessions

Keep durable personal preferences in the user's own instructions or private notes, separate from project records. Project knowledge belongs to the project or domain and survives the temporary team. Reuse existing Markdown and `docs/` first. Only consider these optional files when the existing notes are hard to navigate.

| Knowledge | Optional location |
| --- | --- |
| Project purpose, constraints, and domain references | `.memory/project.md` |
| Decisions, rationale, and rejected alternatives worth remembering | `.memory/decisions.md` |
| Current state, recent checks, unresolved items, and next steps | `.memory/state.md` |

The project's `AGENTS.md` can point to relevant records. At the start of a session, the Coordinator checks current facts before relying on older notes. Leaders retrieve domain records as needed. Workers receive task context and links to supporting material. There is no required per-agent memory store.

Optional [Codex Memories](https://learn.chatgpt.com/docs/customization/memories) can help recall earlier work. Keep decisions that must be recoverable in shared project files. Prompts cannot guarantee automatic recall, and a remembered plan grants no permission to execute it.

## 5. Local dashboard in Codex

Run one optional dashboard per machine through Docker Compose. Open it beside the conversation in the [Codex built-in browser](https://learn.chatgpt.com/docs/browser). A user-level hook on the host forwards selected activity events to the local service. SQLite keeps the history in a persistent volume. Target repositories require no dashboard files, dependencies, or plugins.

Use **Global** for an overview, **Project** for one workspace and its sessions, and **Session** for one conversation's team and activity. When the user asks to open a dashboard, the Coordinator resolves a direct link for the requested scope. If it cannot identify the session reliably, it offers the project's session list. Each tab keeps its own scope even when another project is busy.

Saved profiles come from this repository. Running instances and their observed activity come from events. A temporary Worker can appear in a session without a library entry. The dashboard never assigns work, and agents can continue when it is offline.

See the [Codex dashboard design](codex-dashboard.md) for routes, project identity, data boundaries, and the distinction between opening a specific view and automatically following chat focus.

## 6. Harness priorities and integration

Develop and use each saved agent directly in [dates/codex/](../dates/codex/) as `<name>.toml`. The [build workflow](../README.md) reads that file and generates only `dates/antigravity/<name>.md` and `dates/claude-code/<name>.md`. Keep shared behavior in `developer_instructions`. Optional `<name>.antigravity.md` and `<name>.claude-code.md` files beside the TOML add instructions to one adaptation. Each destination project controls installation and selection of the main agent.

Focus on **Codex and Antigravity**. Both can read project-level `AGENTS.md`. Scope Coordinator guidance to the main conversation so a child that inherits those instructions still follows its delegated role. [Codex project instructions](https://learn.chatgpt.com/docs/agent-configuration/agents-md) · [Antigravity project instructions](https://antigravity.google/docs/migration/codex/)

- **Codex** — Project instructions can request delegation. The built-in `default` agent can take a fresh brief. [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents)
- **Antigravity** — Use a built-in or saved agent for the task. The `self` agent inherits the caller's instructions and tools, so state its assignment and reporting scope explicitly. [Antigravity subagents](https://antigravity.google/docs/subagents/)
- **Claude Code** — Generate the Markdown profile. Defer deeper runtime integration.

If a Leader cannot launch a Worker, it can ask the Coordinator to arrange the assignment or handle an authorized code change itself. If nobody available can perform the work within the user's authorization and native permissions, report what remains pending.

Start with **zero plugins**. Use prompts, then native configuration and shared files. Consider a shared tool or MCP only for a recurring unmet need. A platform-specific plugin is a later option for a confirmed gap.

### Model names at distribution time

Keep the [selection policy](#model-choice-and-reasoning-effort) in the shared instructions. Maintain one nonempty list per target and include only that target's list in its distribution. Changing the number of entries requires no changes to shared role prompts.

| Target | Version 1 model list | Native mapping |
| --- | --- | --- |
| Codex | `["gpt-6.3-astra"]` | Use the model ID directly. Leave effort open for each assignment. A custom profile's fixed model and effort fields take precedence over invocation values. [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) |
| Antigravity | `["gemini-4-neon"]` | Treat Neon as one model. The CLI exposes effort variants such as `gemini-4-neon-high`. Sub-agent profiles use model tiers, so verify the resolved model before relying on inheritance. [CLI model names](https://antigravity.google/docs/cli/headless/) · [Antigravity subagents](https://antigravity.google/docs/subagents/) |
| Claude Code | `["claude-opus-5.6"]` | Map the requested name to Anthropic's versioned ID `claude-opus-5-6` where full IDs are accepted. Verify the resolved version when an invocation requires an alias. [Opus 5.6](https://platform.claude.com/docs/en/models/opus-5-6/overview) · [Claude Code subagents](https://code.claude.com/docs/en/sub-agents) |

Use native controls where available and authorized. A prompt alone cannot switch a model. If the only configured model is unavailable, report that limitation. Never silently use a different model. Distinguish the requested setting from a verified runtime setting.

The [Codex template](../dates/codex/_template.toml) specifies Astra. The [converter](../build.py) sets the Claude Code model ID and uses `inherit` in Antigravity, where the user selects Neon in the host. Dynamic model lists remain a future capability. Review settings that the converter identifies as Codex-only before installing either adaptation.

## 7. Evidence and design checks

**Verified by the user in their Codex setup** — At least three levels of nesting work, and two sub-agents under the same parent can exchange messages directly in both directions. The sibling test included a request, reply, and acknowledgment without a parent relay. These results leave cross-branch routing, peer discovery, and idle-agent wake-up behavior open.

Use the following scenarios to evaluate the proposed workflow.

| Scenario | What to look for |
| --- | --- |
| Advice or ordinary design notes | The Coordinator can answer or document a decision without triggering implementation. |
| One-line edit assigned to the Coordinator | The Coordinator delegates even this small edit and checks the result. |
| Leader spots an integration mismatch | The Leader can delegate the fix or make the authorized code edit directly, coordinate overlapping work, and verify the result. |
| Whole request, empty library | A temporary Leader can analyze the original request, organize Workers, and return evidence without requiring a saved profile or a detailed plan from the Coordinator. |
| Version 1 delegation | The Coordinator, Leader, and Workers use the sole target model. Effort can vary by assignment, and explicit effort requests take priority. |
| Future multi-model list | Adding a second or third entry enables task-based selection within the list. A user can specify the model, effort, or both. |
| Target changes or a model is unavailable | Each target receives only its own names. An unsupported request or unavailable sole model is surfaced without a silent substitution. |
| Review uncovers a problem | The Leader arranges rework within scope. The Coordinator brings any expansion of the user's authorization back to the user before work proceeds. |
| User switches from execution to discussion | Affected Workers stop making changes and report partial work. |
| New session | A new team can recover the rationale and open questions from project records without loading every past transcript. |
| Concurrent projects | A background event updates the relevant project's activity while the user's open dashboard stays on its chosen scope. |
