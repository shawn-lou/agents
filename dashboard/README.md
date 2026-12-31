# Orbit for Codex

Orbit is a local [Codex plugin](plugin/.codex-plugin/plugin.json) for inspecting the current project's agent teams. Codex starts the tool over standard input and output. Orbit requires Python 3.11+ on PATH as `python3` and uses only the standard library. It opens no listening port and needs no Docker container, account, API key, global hook or background collector.

## Install separately

The [repository marketplace](../.agents/plugins/marketplace.json) exposes `orbit@personal-agents`. To install it deliberately, run the following from the repository root.

```sh
codex plugin marketplace add .
codex plugin add orbit@personal-agents
codex plugin list --marketplace personal-agents --json
```

After installation, start a fresh Codex conversation. Invoke the **Orbit** skill with “Show the team dashboard for this conversation.” Codex can also use `orbit_get_dashboard` directly with the absolute workspace directory and an optional thread UUID. Use `codex plugin remove orbit@personal-agents` to remove the plugin. [OpenAI plugin packaging guide](https://developers.openai.com/plugins/build/plugins)

## Views

- **Open manually** from the side panel's new tab menu. Look for **Orbit** under **Open → …** on desktop clients with [thread entrypoints](https://developers.openai.com/plugins/build/extensions). The host decides whether to show the entry or offer pinning. If the conversation cannot be mapped to a local project, enter its absolute directory and choose a session.
- **Team** shows the reporting tree for one session. Select **List** or **Tree** beside the tabs. The default changes at 900 CSS pixels. Zoom with **−** and **+**, select the percentage for 100%, or choose **Fit**. Expand a node to inspect usage and jump to its communication events.
- **Subagent icons** match the dark Codex desktop palette when compatible resources are installed locally. The same thread keeps its icon across Team, Messages, Usage and Activity. The main thread retains its role marker. Without matching resources the original generic icons remain available.
- **Messages** filters observed directed exchanges by one participant or a pair. The plugin omits bodies. An interaction without recorded direction appears only in the timeline.
- **Usage** shows cumulative input and output. Cached input and reasoning are subsets. Context displays the percentage and used/available window, for example `50%(500K/1M)`. It uses the last request's token count and the recorded window limit. Missing readings remain unavailable.
- **All sessions** in Messages or Usage covers the selected project. The separate activity chart below uses its own time range.
- **Agent library** validates files from the project's `dates/` directory. Set `ORBIT_LIBRARY` to the agents repository root in the launching environment to use that library from another workspace. Normal tool results exclude profile bodies.

## Presentation

The `orbit_open_panel` tool declares a thread entrypoint. It accepts empty arguments and looks up the host-supplied thread ID. Each conversation gets a separate panel. Visible thread panels request fresh data every ten seconds. A failed refresh keeps the previous data marked stale and pauses polling until a manual retry. Snapshot files remain static.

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
node --test dashboard/tests/team.test.cjs
python3 build.py --check
```

The Python tests use disposable local indexes and a copy of the plugin. Node is needed only for the JavaScript tests. The plugin never runs a selected workspace's build script.
