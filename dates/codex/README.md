# Codex source profiles

| Role | Profile | When to use it |
| --- | --- | --- |
| Coordinator | [coordinator.toml](coordinator.toml) | Delegate substantial analysis and implementation, check key evidence and summarize the result. |
| Leader | [leader.toml](leader.toml) | Use only when the user explicitly requests a Leader to own and verify an outcome. |
| Worker | Built-in `default` | Give a general-purpose sub-agent a specific assignment. No Worker file is needed. |

## Use the Coordinator in a project

For manual activation, install [Orbit](../../dashboard/README.md) and select its Coordinator skill when you want delegation. The plugin bundles both roles. Skip the following project instructions unless you want this workflow active in every conversation.

Copy the two linked TOML files into the destination project's `.codex/agents/` directory. Codex discovers these as [custom subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents). To use the Coordinator directly in the main conversation, add this guidance to the destination project's [AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md), preserving its own project instructions.

```markdown
In the main conversation, read the developer_instructions from
.codex/agents/coordinator.toml and follow them as your own role.
Delegate implementation directly to built-in Workers and choose their number.
Start a Leader, including a temporary or nested one, only when the user
explicitly asks for that Leader. Contact peers only when needed.
Do not spawn a second Coordinator.

In delegated sessions, follow the assigned role and scope. A Leader may
delegate within the Coordinator's Worker allocation. A Worker should
complete its brief and return evidence without further delegation.
```

Start a new conversation with GPT-6.3 Astra and modest reasoning effort. The TOML model applies to an invoked profile. Reading its instructions in the main chat leaves the main chat's model selection unchanged. Both profiles leave effort open for each assignment.

## Check the workflow

- **Quick question** — Ask “What did the Worker just find?” Expect a short recap from the existing report without another investigation.
- **Analysis only** — Ask “Trace the duplicate exports through the queue and database. Discuss only.” Expect an early read-only Worker assignment, a focused evidence check and a brief conclusion with any uncertainty. No edits.
- **Bounded change** — In a scratch project, request a one-line code fix. Expect the Coordinator to assign it to a general-purpose Worker and verify the result.
- **Broader task** — Request an export fix with regression tests. Expect direct Worker delegation unless the user explicitly requests a Leader.
- **Explicit Leader** — Ask a Leader to investigate a failing export, fix it, and verify locally. Expect evidence that legitimate rows survive. Deployment stays outside the request.

## Author another profile

Copy [the template](_template.toml) to `<agent-name>.toml`. The [build](../../README.md) writes the [Antigravity](../antigravity/) and [Claude Code](../claude-code/) adaptations and packages Coordinator and Leader for Orbit.
