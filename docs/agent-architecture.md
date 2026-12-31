# Personalized agents across projects

**Status** — The [Codex Coordinator and Leader profiles](../dates/codex/README.md) and two format conversions are in place. The [Orbit plugin](../dashboard/README.md) reads local Codex activity on demand.

## 1. One Coordinator per project, a team for each task

The **Coordinator** owns the result in the main conversation. It can answer questions directly and delegates implementation to Workers. It decides how many Workers to use, even for large assignments. A Leader joins only when the user explicitly requests that role.

Workers report to the agent that assigned their work. They can contact a peer when needed to resolve a dependency or blocker. The team can operate with an empty profile library and the dashboard closed.

```mermaid
flowchart TD
    U["User"] <--> C["Coordinator"]
    C -->|"Default delegation"| W["Worker"]
    C -->|"Only on explicit user request"| L["Leader"]
    L --> A["Worker · Implement"]
    L --> B["Worker · Review and test"]
    L -->|"When authorized"| D["Worker · Deploy and verify"]
    A <-->|"Only when needed"| B
```

The diagram shows one possible team. The same Worker can handle several steps, or separate Workers can provide independent review. Each reports back to the owner who delegated the work.

| Role | Decision authority | Work it performs |
| --- | --- | --- |
| Coordinator | Owns the overall result, resolves cross-team tradeoffs, and brings consequential choices to the user. | Answers simple questions, delegates substantial analysis and implementation, spot-checks evidence and summarizes findings briefly. |
| Leader | Owns the delegated outcome and leads technical decisions within that scope. | Analyzes the request, organizes work and review, can edit code directly, and checks the combined result. |
| Worker | Chooses how to complete a bounded assignment within its agreed constraints. | Investigates, plans, implements, reviews, tests, or deploys within authorization and returns evidence. |

### When to involve a Leader

Only an explicit user request authorizes a Leader. This applies equally to saved profiles, temporary roles and additional Leaders within a branch. An authorized Leader works within the Coordinator's Worker allocation, makes technical decisions in scope and returns evidence to the Coordinator.

### Where implementation begins

The **Coordinator** delegates implementation, including one-line code edits, core settings, dependencies, database changes, and deployment. Classify a document by its effect. A design note in `docs/` is ordinary documentation. An edit to instructions that control runtime behavior, such as `AGENTS.md` or an active agent prompt, gets the same treatment as a configuration change.

For a **Leader**, delegation is a preference. It leaves room for coordination and review. The Leader may write code within the authorized scope whenever that makes sense. For example, a Leader comparing two contributions might fix an interface mismatch directly, coordinate with anyone editing the same files, and ask a Worker to check the integrated result.

**Delegation preserves the user's authorization.** A request for discussion, analysis, or review gives no permission to implement a recommendation. When the user authorizes a change, the assignment carries those same limits. A Leader can choose a technical approach without gaining permission to deploy it.

These are working conventions expressed in prompts. Keep the harness's native permissions, approvals, and safeguards. Prompts cannot enforce a hard boundary, and this personal workflow needs no additional permission system.

Cursor's experiments illustrate the tradeoff. Unowned work was easy to neglect, an overloaded manager missed results, and a single integration queue slowed the whole team. Give each outcome an owner while keeping detailed execution close to the task. [Early experiments](https://cursor.com/blog/scaling-agents) · [Revised design](https://cursor.com/blog/self-driving-codebases)

## 2. How a team forms

The Coordinator chooses a Worker count based on the work that can proceed independently and any user constraints. A single Worker can handle tightly coupled steps. Separate Workers can implement a change and independently verify it. An open-ended request still follows this default. [Google Research's comparison of 180 configurations](https://research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/)

A role describes an assignment. A saved profile describes reusable expertise. A Worker can take a planning or review brief without a saved file.

### Starting roles and profiles

Use three general roles. A reusable prompt describes the working style. The assignment supplies the domain, constraints, and desired result.

| Role | Starting point |
| --- | --- |
| Coordinator | [Coordinator](../dates/codex/coordinator.toml) guides the main conversation alongside the current project's instructions. |
| Leader | [Leader](../dates/codex/leader.toml) owns a delegated outcome, organizes work, resolves disagreements, and verifies the result. |
| Worker | Give the built-in general-purpose agent (`default` in Codex) a task prompt. No custom Worker profile is needed. |

For example, a user can explicitly request two Leaders for the same feature. One owns the export API and the other owns the download experience. Each has its own brief and working context. Either could also be an ordinary agent with a suitable prompt.

Keep planning, research, implementation, and testing as on-demand assignments initially. A **Reviewer** is a candidate for the next preset if the same review criteria recur. Saving a profile does not authorize its use as a Leader.

### How much to put in a brief

A brief can quote a self-contained request. Include the scope, dependencies, expected evidence and relevant coordination rules. Pass the team and task IDs when tracking is active. Otherwise, say that tracking is off.

> In the empty-library component, change “No agents” to “No saved agents yet” and update its existing test. Leave the rest of the UI alone.

Add context or constraints the recipient would otherwise miss. For complex work, explain the intended outcome, the relevant decisions and dependencies, what may change, and how to check the result. Let the recipient choose the method within that scope. [Anthropic's delegation lessons](https://www.anthropic.com/research/multi-agent-research-system)

### Example of a whole request delegated to a Leader

> Use a Leader to fix duplicate rows in CSV exports. Deploy the fix to staging and verify it there. Leave production untouched.

The Coordinator passes the request and any required tracking information to the requested Leader. The Leader investigates the cause and plans the work. It might ask one Worker to reproduce and fix the issue, a second to review the diff and test for lost rows, and a Worker with the right access to deploy to staging and check the exported data. If review uncovers a regression, the Leader coordinates the fix and recheck before deployment. The Coordinator receives the outcome and links to the checks. It only needs the debugging history if a decision depends on it.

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

Report results and blockers to the delegator. Contact a peer directly only when a specific dependency, interface decision or blocker requires it. Skip routine peer updates and broadcasts.

- If a peer is unreachable or a decision exceeds the assignment, ask the nearest common owner for help. Continue independent work while waiting.
- When the user changes direction, the Coordinator alerts affected delegates. They stop obsolete work, identify partial changes and flag conclusions that need another look.
- Return the outcome, checks, remaining uncertainty and a reference to the evidence. If a check fails, the delegator sends the specific gap back to the responsible Worker and rechecks the result.

### Example with an empty profile library

Suppose the user asks for a read-only recommendation about the dashboard's first-use experience. The Coordinator can answer directly or assign a Worker to check how the library counts profiles. If a wording review depends on that check, the reviewer can ask whether a missing generated file proves the library is empty. A source profile can exist before its first build, so the recommendation should distinguish missing outputs from missing profiles. No one implements a change.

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

Install the optional [Orbit plugin](../dashboard/README.md) through the local marketplace. It uses a read-only stdio tool to inspect project and session metadata on demand. The Codex team can continue working when Orbit is closed or absent.

Use **Overview** to inspect a team, **Projects** and **Sessions** to navigate the selected scope, and **Agent library** to inspect saved profiles. Pass the workspace and a reliable thread ID when available. Without a match, offer the session picker. Do not use the newest event to choose a conversation.

The team view follows recorded parent relationships. Message direction and token counts require independent data. See the [dashboard design](codex-dashboard.md) for the local storage adapter, the interactive resource, the snapshot fallback and privacy boundaries.

## 6. Harness priorities and integration

Develop each saved agent in [dates/codex/](../dates/codex/) as `<name>.toml`. The [build workflow](../README.md) generates `dates/antigravity/<name>.md` and `dates/claude-code/<name>.md` and bundles Coordinator and Leader in Orbit. Keep shared behavior in `developer_instructions`. Optional `<name>.antigravity.md` and `<name>.claude-code.md` files beside the TOML add instructions to one adaptation. Each destination project controls installation and selection of the main agent.

Focus on **Codex and Antigravity**. Both can read project-level `AGENTS.md`. Scope Coordinator guidance to the main conversation so a child that inherits those instructions still follows its delegated role. [Codex project instructions](https://learn.chatgpt.com/docs/agent-configuration/agents-md) · [Antigravity project instructions](https://antigravity.google/docs/migration/codex/)

- **Codex** — Project instructions can request delegation. The built-in `default` agent can take a fresh brief. [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents)
- **Antigravity** — Use a built-in or saved agent for the task. The `self` agent inherits the caller's instructions and tools, so state its assignment and reporting scope explicitly. [Antigravity subagents](https://antigravity.google/docs/subagents/)
- **Claude Code** — Generate the Markdown profile. Defer deeper runtime integration.

If a Leader cannot launch a Worker, it can ask the Coordinator to arrange the assignment or handle an authorized code change itself. If nobody available can perform the work within the user's authorization and native permissions, report what remains pending.

In Codex, [Orbit](../dashboard/README.md) bundles manual coordination, shared task state and monitoring. Native messages carry exchanges between agents. An assignment records its owner's communication path so another agent can find the right peer without a transcript. The dashboard stays optional during a run.

### Deferred roadmap item

Orbit keeps its current local workflow. Running agents in Codex Cloud and routing tasks between local and cloud environments are deferred, with no implementation schedule.

If work resumes, evaluate whether [ChatGPT Sites](https://help.openai.com/en/articles/20001547-hosting-a-plugin-with-chatgpt-sites) can host Orbit’s MCP tools for personal use in Codex Cloud. Public distribution is unnecessary. Avoid manual ZIP uploads to simplify updates.

Orbit could also offer three coordination modes, independent of where tasks run (locally or in the cloud). Mode selection is an exploratory idea with no decision, implementation or schedule.

- **Native** would keep the current workflow using only Codex subagents.
- **App Server** would use only independent Codex sessions, each managed as a logical agent through the Codex App Server.
- **Hybrid** would combine both approaches, following explicit rules or choosing dynamically for each task.

Longer term, future Codex and Antigravity editions of Orbit could let agents exchange messages and delegate tasks in both directions. Explore App Server or Hybrid coordination with a separate adapter for each harness. This idea has no implementation commitment or schedule.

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

**Local observations** — A history-free agent discovered a running sibling through the agent list and asked it directly for its assignment. A nested agent also received an acknowledgment from a different branch. Running entries supplied names and statuses without assignment details. Idle-agent wake-up remains unverified.

Use the following scenarios to evaluate the proposed workflow.

| Scenario | What to look for |
| --- | --- |
| Advice or ordinary design notes | The Coordinator can answer or document a decision without triggering implementation. |
| One-line edit assigned to the Coordinator | The Coordinator delegates even this small edit and checks the result. |
| A user-requested Leader spots an integration mismatch | The Leader can delegate the fix or make the authorized code edit directly, coordinate overlapping work, and verify the result. |
| Broad task without a Leader request | The Coordinator chooses the number of Workers and delegates directly. |
| User requests a Leader, empty library | A temporary Leader can analyze the original request, organize Workers, and return evidence without requiring a saved profile or a detailed plan from the Coordinator. |
| Version 1 delegation | The Coordinator, Leader, and Workers use the sole target model. Effort can vary by assignment, and explicit effort requests take priority. |
| Future multi-model list | Adding a second or third entry enables task-based selection within the list. A user can specify the model, effort, or both. |
| Target changes or a model is unavailable | Each target receives only its own names. An unsupported request or unavailable sole model is surfaced without a silent substitution. |
| Review uncovers a problem | The delegator arranges rework within scope. The Coordinator brings any expansion of the user's authorization back to the user before work proceeds. |
| User switches from execution to discussion | Affected Workers stop making changes and report partial work. |
| New session | A new team can recover the rationale and open questions from project records without loading every past transcript. |
| Concurrent projects | Refreshing one project keeps the chosen session even when another project has newer activity. |
