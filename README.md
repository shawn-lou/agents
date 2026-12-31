# Personalized agents

Orbit brings the team dashboard, on-demand Coordinator and shared tasks together in one Codex plugin. The Coordinator can combine native agents with independent App Server sessions for reviews of supplied material.

## Install Orbit on a new computer

Paste this entire prompt into a **local Codex chat** on the new computer. It works from any folder. You can reuse it to refresh an existing Git-based installation.

```text
Install or update Orbit for my current Codex user on this computer.
Use the Git marketplace at https://github.com/shawn-lou/agents.git (main).
Keep coordination opt-in. Do not edit AGENTS.md, install separate roles
or skills, change unrelated settings, start a team or launch a model.

1. Check Git, Codex CLI plugin support, repository access and Python 3.11+.
   Orbit needs python3 on Codex's PATH. On Windows, step 4 can provide it
   from python.exe. Report any missing prerequisite and the fix for this OS.
2. Run codex plugin marketplace list --json and look for personal-agents.
   If absent, run:
   codex plugin marketplace add https://github.com/shawn-lou/agents.git --ref main --json
   For an existing entry, check its source and ref in the personal-agents
   marketplace section of CODEX_HOME/config.toml (default ~/.codex/config.toml).
   If it points to this Git source on main, run:
   codex plugin marketplace upgrade personal-agents --json
   If the source or ref differs, is unclear, or uses a local checkout,
   stop and report the mismatch. Stop on any marketplace errors.
3. Run codex plugin add orbit@personal-agents --json
4. If python3 is missing or needs the SDK, create or reuse a dedicated Orbit
   virtual environment. On Windows, if Scripts\python3.exe is absent, copy
   Scripts\python.exe to Scripts\python3.exe inside that environment.
   Prepend Scripts (bin on Unix) to PATH only for the shell launching Codex.
   Unless ORBIT_SESSIONS=0, check for openai-codex==0.180.0 and install it
   if needed using the activated environment's python:
   python -m pip install openai-codex==0.180.0
   Do not change system Python or global PATH. Verify the plugin's python3
   resolves to the intended environment and give the launch steps for reuse.
   Report a missing python3 as a plugin blocker. A missing SDK only blocks
   independent sessions.
5. Run codex plugin list --marketplace personal-agents --json
   Verify that orbit@personal-agents is installed and enabled. Check that
   the installed Orbit MCP server starts and answers tools/list via stdio.
   Expect 17 tools by default or 11 with ORBIT_SESSIONS=0. Discovery alone
   does not verify SDK readiness. Report SDK and CLI checks separately.
   Report the version, install path, checks and any unresolved problems.
   Tell me how to open the dashboard and invoke Coordinator in a new chat.
```

After installation, start a fresh chat in a project. Ask **“Show the Orbit dashboard for this conversation.”** Opening the dashboard or discovering tools launches no model.

To delegate work, send `$orbit:coordinator Review this project and summarize the test gaps.` Each new Coordinator shows its [delegation settings](dashboard/README.md#delegation-settings) and waits for confirmation. Choose **Keep and continue**, **Change settings**, or reply “Use at most two Workers and proceed.” Leaders require an explicit request. Independent sessions consume model usage when run.

See the [Orbit guide](dashboard/README.md) for local checkout installation, dashboard views and verification.

## Agent sources

Develop each agent in English as a native Codex TOML file. Use that file directly in Codex. The build converts it into two Markdown profiles.

| Directory | Purpose | Project installation path |
| --- | --- | --- |
| [dates/codex/](dates/codex/) | Editable [Codex](https://learn.chatgpt.com/docs/agent-configuration/subagents) source | `.codex/agents/` |
| [dates/antigravity/](dates/antigravity/) | Generated [Antigravity](https://antigravity.google/docs/subagents/) Markdown | `.agents/agents/` |
| [dates/claude-code/](dates/claude-code/) | Generated [Claude Code](https://code.claude.com/docs/en/sub-agents) Markdown | `.claude/agents/` |

## Use the existing agents

The [native project setup](dates/codex/README.md#use-the-coordinator-in-a-project) is an alternative for projects that deliberately enable coordination by default. The Coordinator chooses how many built-in Workers to use. Leaders require an explicit user request.

## Create an agent

Describe the role, preferences, and desired result in a new project session. The assistant will use [AGENTS.md](AGENTS.md) to create and validate the agent. You can also edit the source directly.

1. Copy [the Codex template](dates/codex/_template.toml) to `dates/codex/<agent-name>.toml`. Use lowercase letters, digits, and single hyphens. The name `readme` is reserved.
2. Set `name` to the filename without the extension. Describe when to delegate in `description` and write the full English prompt in `developer_instructions`. Replace all placeholders.
3. Run `python build.py` with Python 3.11 or later. Run `python build.py --check` to detect missing, outdated, or unexpected Markdown without writing files.
4. Review the TOML and both generated files. After a rename or removal, review and remove obsolete outputs reported by the check.

For example, `dates/codex/editor.toml` produces `dates/antigravity/editor.md` and `dates/claude-code/editor.md`. The build never rewrites the Codex file. To install, copy the individual profile for your harness into the destination path above. Leave the template, README files, and optional additions here. Building never installs agents.

## Platform differences

The converter copies `name` and `description` into YAML frontmatter and uses `developer_instructions` as the Markdown body. Keep shared instructions portable. To append guidance for one target, place `editor.antigravity.md` or `editor.claude-code.md` beside `editor.toml`. The build reads these additions only for the matching target.

The Codex template selects GPT-6.3 Astra. Claude Code output selects Claude Opus 5.6. Antigravity output enables both primary and delegated use and inherits the host model. Select Gemini Neon in Antigravity for the intended v1 setup. Review any warnings about Codex-only settings, especially tool restrictions, before using a converted agent.

The build also packages the two role files under the [Coordinator skill](dashboard/plugin/skills/coordinator/). Edit their native sources in `dates/codex/`. See the [agent architecture](docs/agent-architecture.md) and [dashboard design](docs/codex-dashboard.md) for the workflow and data boundaries.
