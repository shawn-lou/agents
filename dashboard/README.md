# Orbit for Codex

Orbit is a local [Codex plugin](plugin/.codex-plugin/plugin.json) with a team dashboard, per-Coordinator delegation settings and shared task tools. The MCP server runs over standard input and output. The dashboard and Native workflow require only Python 3.11+ on PATH as `python3` and its standard library. Independent App Server sessions additionally require the pinned Python SDK.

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

The Coordinator chooses how many Workers to use and routes each assignment independently. Native Workers can inspect the checkout, edit files and use plugins. Independent sessions review supplied material in temporary read-only workspaces with plugins disabled. If you explicitly request a Leader, that Leader owns its branch and asks the Coordinator to operate any independent sessions on its behalf.

Codex carries direct messages. Orbit records brief assignments, dependencies, decisions and optional advisory file reservations under `$CODEX_HOME/orbit/teamwork.db` (normally `~/.codex/orbit/teamwork.db`). Records persist beyond the plugin cache. Only share information suitable for every participant in the team. The local database assumes one trusted operating-system account. Never include private conversations or credentials.

### Delegation settings

Each new Coordinator shows the eligible runtimes, model and effort choices, Worker limits and shared Session capacity. Choose **Keep and continue**, **Change settings**, or type “Limit this Coordinator to two Workers and proceed.” Confirmation applies to the settings you saw. Orbit keeps your task and waits for confirmation before creating a team or delegating. If you invoked the skill alone, include your task in the reply. Direct follow-ups reuse that Coordinator.

On the live dashboard, open **Overview → Team** and click **Delegation** to expand settings. Select the Coordinator, review the proposed changes and save. Collapsing the panel keeps your draft while the dashboard stays open. A save takes effect when you next message that Coordinator. Saving during startup still requires confirmation of the revised settings. Selecting a different Coordinator in the panel leaves the chat target unchanged. Address the intended Coordinator by reference in chat. You can also change settings directly in that message before dispatch. Running turns keep their settings. Existing Workers retain their model and effort.

To seed new Coordinators, create `$CODEX_HOME/orbit/settings.toml` (normally `~/.codex/orbit/settings.toml`). For example, allow four distinct Workers across all branches, with two working at once.

```toml
version = 1

[limits]
workers = 4
parallel_workers = 2

[defaults]
effort = "medium"
```

Zero for either Worker limit disables dispatch. Completed Workers still count toward the total. A requested Leader shares the team's Worker allocation. Native limits rely on the delegator and host. Model and effort availability depends on the runtime and account. See [delegation settings](../docs/orbit-delegation-settings.md) for model lists, role preferences and sharing controls.

**Recovery.** Resume the exact Coordinator in the same chat. If a save conflicts with a newer revision, reload and review the changes. Use chat when the panel cannot verify the conversation or save settings. Static snapshots are read-only. Fix invalid personal defaults before creating or resetting a Coordinator.

For teams linked to a Coordinator, task records and Session receipts survive a process restart. Receipts store assignment metadata, turn events and available token readings. They omit prompts and answers. After a restart, **Session unavailable locally** means the panel can show the receipt, but this process cannot continue the Session. Older receipts may lack usage and event history. Unconfirmed active work still consumes team capacity, so reconcile outstanding assignments and never replay an uncertain request.

### Independent App Server sessions

Orbit exposes 17 MCP tools by default, including `orbit_coordinator`, the app's `orbit_settings_save` and six session tools. Discovery starts no model and installs nothing. Running an independent session consumes model usage and requires a signed-in `codex` on PATH with access to the selected model (default `gpt-6.3-astra`). Use a trusted local account.

Set up the SDK once per Codex home. The plugin starts with `python3`, then looks for a Python 3.11+ virtual environment with `openai-codex==0.180.0` under `$CODEX_HOME/orbit/venv` (default `~/.codex/orbit/venv`). Keep it outside the plugin cache so updates can reuse it. No activation, shell-specific PATH change or extra launcher inside the environment is needed. Use the same Codex home as the desktop app.

**macOS** (also works in a POSIX shell on Linux)

```sh
venv="${CODEX_HOME:-$HOME/.codex}/orbit/venv"
python3 -m venv "$venv" &&
  "$venv/bin/python" -m pip install openai-codex==0.180.0 &&
  "$venv/bin/python" -m pip show openai-codex
```

**Windows PowerShell**

Check that `python3 -V` works outside any activated environment. If only `python.exe` works, enable the Python 3.11+ installation's `python3.exe` alias in Windows [Manage app execution aliases](https://docs.python.org/3.11/using/windows.html#the-microsoft-store-package) if available. If the alias is missing or opens the Store, one option is to install a Python 3.11+ package from the Microsoft Store that provides this alias. Confirm that `python3 -V` prints the expected version before proceeding. A PowerShell-only alias cannot start the plugin from Codex Desktop.

```powershell
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$venv = Join-Path $codexHome 'orbit\venv'
python3 -m venv $venv
if ($LASTEXITCODE) { throw 'Could not create the Orbit environment' }
& "$venv\Scripts\python.exe" -m pip install openai-codex==0.180.0
if ($LASTEXITCODE) { throw 'Could not install the Orbit SDK' }
& "$venv\Scripts\python.exe" -m pip show openai-codex
```

On Windows, Orbit also checks the previous `%LOCALAPPDATA%\Orbit\venv` location when the preferred environment is missing or incompatible. An existing compatible installation there needs no migration.

If no compatible environment is found, Orbit keeps the original interpreter. Native and the dashboard remain available. The original interpreter can still provide the pinned SDK, including in a separate development host launched with `uv run --no-project --with openai-codex==0.180.0 python -B dashboard/plugin/orbit.py --stdio` from the repository root.

Check that the reported version is `0.180.0` and the package location is inside the environment. Restart Codex normally after setup. To try a Session, send `$orbit:coordinator Use an independent session to check these export rows for duplicate pairs: A/west, B/west, A/east, A/west. Report the matching row numbers.`

To use Native only, skip SDK installation, set `ORBIT_SESSIONS=0` in the environment that launches Codex and restart the host. Orbit skips environment selection and exposes 11 tools. With Sessions enabled, the process shares three active Session turns across teams by default. Set a positive `ORBIT_SESSION_LIMIT` before launch or specify `limits.session_turns` in the personal file. When both are set, the lower ceiling applies.

For a team linked to the current conversation, `orbit_session_list(team)` returns `team`, `limit`, `active`, `runtime_issue` and `sessions`. Check `runtime_issue` for CLI availability and SDK errors. Orbit probes the pinned version and imports the SDK components used by the Worker. This check starts no model. Login, model access and read-only policy checks still depend on a successful Session launch. If the SDK is missing, independent sessions are unavailable and Native work remains available. Session handles stop working and answers expire when the process exits. The shared task record persists.

The Coordinator can continue a completed turn with `orbit_session_send`. When full sharing is allowed, `orbit_session_relay(team, source, source_turn, session, target_turn, message)` sends the **entire latest public source answer** plus the instruction to the target session. Review the answer first and relay only material safe to share. Both turns must be the latest completed turns for distinct current running tasks on the same team. Supply their exact turn IDs. Each target can receive a given source turn only once. Follow-ups must honor the same sharing restrictions.

## Views

The live dashboard combines **Native** threads with **Session** Workers from the latest team linked to each conversation. A Session appears under its matching Native parent or under the Coordinator if the parent is ambiguous or missing. The dashboard shows metadata only for these Workers. It omits their prompts, answers, Session handles and SDK thread and turn IDs. Static HTML snapshots exclude Session Workers and shared tasks.

- **Open manually** from the side panel's new tab menu. Look for **Orbit** under **Open → …** on desktop clients with [thread entrypoints](https://developers.openai.com/plugins/build/extensions). The host decides whether to show the entry or offer pinning. If the conversation cannot be mapped to a local project, enter its absolute directory and choose a session.
- **Switch sessions** from the title in the single-row header. Search by title, project or ID, use the arrow keys to move and Enter to select. The menu also provides project navigation and a copy button for the current session ID. Font and motion preferences follow the system.
- **Team** shows the reporting tree for one session. Click a Native subagent’s row or card to read its progress and replies inside the live Orbit panel. Select **Team** or press Escape to return without switching chats. Click the small chevron beside its name to inspect usage and communication events. Session Workers and the main thread expand in place. A model or effort marked **requested** awaits confirmation from the runtime. Select **List** or **Tree** beside the tabs. The default changes at 900 CSS pixels. Zoom with **−** and **+**, select the percentage for 100%, or choose **Fit**.
- **Show inactive** reveals completed, interrupted, failed and closed subagents. It starts off and keeps its setting while the panel is open, including during refreshes. The active count excludes the main thread. A compact parent preserves the path to a visible agent. Unknown statuses stay visible. Messages, usage totals and timeline history always cover the entire team.
- **Subagent icons** match the dark Codex desktop palette when compatible resources are installed locally. The same thread keeps its icon across Team, Messages, Usage and Activity. The main thread retains its role marker. Without matching resources the original generic icons remain available.
- **Messages** filters observed directed exchanges by one participant or a pair. For Sessions, **Assignment** and **Follow-up** point toward the Worker. **Result** points back to its parent. **Relay** connects the source Worker to the target Worker. Orbit counts interaction markers that lack direction separately. They cannot establish who sent a message or whether it arrived. This tab omits message bodies.
- **Tasks** shows registered assignments from the latest linked team plus native activity for subagents without a clear assignment match. The count includes both kinds of rows. Native rows use the agent path or display name and show the agent's status. Only registered tasks have a recorded task outcome. The main thread adds no automatic row. Static exports omit this view.
- **Usage** shows cumulative input and output. Each Session contributes its latest cumulative reading once, including follow-ups and received relays. Cached input and reasoning are subsets. Context displays the percentage and used/available window, for example `50%(500K/1M)`. It uses the last request's token count and the recorded window limit. Missing readings remain unavailable.
- **All sessions** in Messages or Usage covers the selected project. The separate activity chart below uses its own time range.
- **Agent library** validates files from the project's `dates/` directory. Set `ORBIT_LIBRARY` to the agents repository root in the launching environment to use that library from another workspace. Normal tool results exclude profile bodies.

### Attention Center

In the live panel, **Team** and **Tasks** share an **Attention** summary for the selected session. It lists failed and interrupted subagents even when **Show inactive** is off. Each worker appears once. Select a linked assignment ID to jump to its task. For Sessions, **View messages** shows the recorded exchanges. For Native subagents, **Worker updates** shows public progress and replies. Press Escape to return. A reply may cover several assignments.

Select **View task** to inspect a blocked assignment and its dependencies in **Tasks**. Only tasks explicitly marked blocked trigger a task alert. A pending task waiting on another task is normal. A failed turn leaves the registered task status unchanged. The delegator decides whether to retry work or update the assignment.

If the header says **Partial**, check the status indicator for missing history, tasks or Session data. **Stale** means you are seeing the last successful reading. Static snapshots omit the Attention Center.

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

The Python tests use disposable local indexes. The Session dashboard test uses simulated Workers by default. Node is needed only for the JavaScript tests. The plugin never runs a selected workspace's build script.

### Optional live Session check

From the repository root, run the following only if you want to spend model usage. It uses the signed-in Codex CLI and sends three short synthetic requests to the default model across two ephemeral Sessions, including one relay. The test creates a disposable conversation index and Orbit database. It adds a synthetic Native Worker with 82 tokens and reports that fixture separately from measured Session usage. It checks the live dashboard JSON for directed exchanges, cumulative usage and private data leaks, then closes the Session registry and repeats the checks from saved receipts. It does not exercise desktop rendering.

```sh
"${CODEX_HOME:-$HOME/.codex}/orbit/venv/bin/python" -B dashboard/tests/test_session_dashboard.py --live -v
```

In PowerShell, with `$venv` from the setup steps above, run `& "$venv\Scripts\python.exe" -B dashboard/tests/test_session_dashboard.py --live -v`.

See the [Phase 0 App Server experiment](phase0/README.md) for a separate, optional live check.
