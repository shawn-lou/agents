# Orbit for Codex

Orbit is a local [Codex plugin](plugin/.codex-plugin/plugin.json) with a read-only dashboard, an explicit Coordinator skill and shared task tools. Codex starts one MCP server entry point over standard input and output. Orbit requires Python 3.11+ on PATH as `python3` and uses only the standard library. It opens no listening port and needs no Docker container, account, API key, global hook or background collector.

## Install Orbit

On a new computer, use the [copyable installation prompt](../README.md#install-orbit-on-a-new-computer). Codex fetches the marketplace from GitHub and manages its own checkout.

### Install from a local checkout

For development, you can register the [repository marketplace](../.agents/plugins/marketplace.json) directly from the repository root instead. Choose one source for `personal-agents`. Keep the local checkout in place if you use this option.

```sh
codex plugin marketplace add .
codex plugin add orbit@personal-agents
codex plugin list --marketplace personal-agents --json
```

After installation, start a fresh Codex conversation. Invoke the **Orbit** skill with “Show the team dashboard for this conversation.” Codex can also use `orbit_get_dashboard` directly with the absolute workspace directory and an optional thread UUID. Use `codex plugin remove orbit@personal-agents` to remove the plugin. [OpenAI plugin packaging guide](https://developers.openai.com/plugins/build/plugins)

## Coordinate a task

Select **Coordinator** under Orbit in the skill picker. For example, send `$orbit:coordinator Fix the export bug and verify the result locally.` The main chat coordinates this task and its direct follow-ups. Asking to stop coordination returns to ordinary work. Opening the dashboard never starts a team.

The [skill](plugin/skills/coordinator/SKILL.md) includes both role instructions. No separate profile installation or global `AGENTS.md` change is required. A standalone `$coordinator` installed before Orbit 0.5 remains separate. Choose the qualified Orbit entry for shared tracking. Remove any earlier always-on guidance if you want manual activation only.

The Coordinator decides how many Workers to use. It delegates directly even on broad tasks. Only an explicit user request activates a Leader. Workers report to their delegator and contact peers only when needed.

Codex carries direct messages. Orbit records brief assignments, dependencies, decisions and optional advisory file reservations under `$CODEX_HOME/orbit/teamwork.db` (normally `~/.codex/orbit/teamwork.db`). Records persist beyond the plugin cache. Only share information suitable for every participant in the team. The local database assumes one trusted operating-system account. Never include private conversations or credentials.

## Views

- **Open manually** from the side panel's new tab menu. Look for **Orbit** under **Open → …** on desktop clients with [thread entrypoints](https://developers.openai.com/plugins/build/extensions). The host decides whether to show the entry or offer pinning. If the conversation cannot be mapped to a local project, enter its absolute directory and choose a session.
- **Switch sessions** from the title in the single-row header. Search by title, project or ID, use the arrow keys to move and Enter to select. The menu also provides project navigation and a copy button for the current session ID. Font and motion preferences follow the system.
- **Team** shows the reporting tree for one session. Click a subagent’s row or card to read its progress and replies inside the live Orbit panel. Select **Team** or press Escape to return without switching chats. Click the small chevron beside its name to inspect usage and communication events. The main thread still expands in place. Select **List** or **Tree** beside the tabs. The default changes at 900 CSS pixels. Zoom with **−** and **+**, select the percentage for 100%, or choose **Fit**.
- **Show inactive** reveals completed, interrupted, failed and closed subagents. It starts off and keeps its setting while the panel is open, including during refreshes. The active count excludes the main thread. A compact parent preserves the path to a visible agent. Unknown statuses stay visible. Messages, usage totals and timeline history always cover the entire team.
- **Subagent icons** match the dark Codex desktop palette when compatible resources are installed locally. The same thread keeps its icon across Team, Messages, Usage and Activity. The main thread retains its role marker. Without matching resources the original generic icons remain available.
- **Messages** filters observed directed exchanges by one participant or a pair. Orbit counts interaction markers that lack direction separately. They cannot establish who sent a message or whether it arrived. This tab omits message bodies.
- **Tasks** shows registered assignments from the latest linked team plus native activity for subagents without a clear assignment match. The count includes both kinds of rows. Native rows use the agent path or display name and show the agent's status. Only registered tasks have a recorded task outcome. The main thread adds no automatic row. Static exports omit this view.
- **Usage** shows cumulative input and output. Cached input and reasoning are subsets. Context displays the percentage and used/available window, for example `50%(500K/1M)`. It uses the last request's token count and the recorded window limit. Missing readings remain unavailable.
- **All sessions** in Messages or Usage covers the selected project. The separate activity chart below uses its own time range.
- **Agent library** validates files from the project's `dates/` directory. Set `ORBIT_LIBRARY` to the agents repository root in the launching environment to use that library from another workspace. Normal tool results exclude profile bodies.

### Attention Center

In the live panel, **Team** and **Tasks** share an **Attention** summary for the selected session. It lists failed and interrupted subagents even when **Show inactive** is off. Each worker appears once. When the owner path identifies a single agent, select an assignment ID to jump to its task. Select **Worker updates** to read the worker’s public progress and replies. Press Escape to return. A reply may cover several assignments.

Select **View task** to inspect a blocked assignment and its dependencies in **Tasks**. Only tasks explicitly marked blocked trigger a task alert. A pending task waiting on another task is normal. A failed turn leaves the registered task status unchanged. The delegator decides whether to retry work or update the assignment.

If the header says **Partial**, check the status indicator for missing history or task data. **Stale** means you are seeing the last successful reading. Static snapshots omit the Attention Center.

## Presentation

The `orbit_open_panel` tool declares a thread entrypoint. It accepts empty arguments and looks up the host-supplied thread ID. Each conversation gets a separate panel. Visible panels and inline components refresh every ten seconds. Updates wait for an open picker or search to close. Failed requests keep the last reading marked stale and retry automatically. Select the status indicator for the version and last capture time. Snapshot files remain static.

On a compatible MCP Apps host, the tool provides an interactive resource. The refresh button calls the same read-only tool again. Codex tool discovery alone does not establish that a particular desktop client renders the component. [OpenAI MCP UI guide](https://developers.openai.com/plugins/build/app-quickstart)

The bundled skill can also generate an interactive file for the Codex right panel. Each snapshot freezes the data at the displayed time. Ask Orbit again to refresh. To test the same path without installing, use a new private output filename.

```sh
python3 -B dashboard/plugin/orbit.py --project "$PWD" --snapshot /path/to/new-orbit.html
```

The command reads `CODEX_THREAD_ID` when available. Pass `--thread UUID` for an explicit session. If there is no match, choose one in the picker. Use `--include-profiles` only when the snapshot should contain the full local profile texts. Keep snapshots private. They include project paths, session names and usage metadata.

For a purely illustrative demo, open [index.html](index.html). [Demo data](demo.js) stays outside the plugin. See [architecture and limits](../docs/codex-dashboard.md) for what the live adapter can read.

## Verify

```sh
python3 -B -m unittest discover -s dashboard/tests -v
node --test dashboard/tests/*.test.cjs
python3 build.py --check
```

The Python tests use disposable local indexes and a copy of the plugin. Node is needed only for the JavaScript tests. The plugin never runs a selected workspace's build script.
