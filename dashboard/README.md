# Orbit for Codex

Orbit is a local [Codex plugin](plugin/.codex-plugin/plugin.json) with a team dashboard, per-Coordinator delegation settings and shared task tools. The MCP server runs over standard input and output. The dashboard and Native workflow require only Python 3.11+ on PATH as `python3` and its standard library. Independent App Server sessions are off by default and require a compatible Python SDK when enabled.

## Install Orbit

On a new computer, use the [copyable installation prompt](../README.md#install-orbit-on-a-new-computer). Codex fetches the marketplace from GitHub and manages its own checkout.

### Install from a local checkout

For development, you can register the [repository marketplace](../.agents/plugins/marketplace.json) directly from the repository root instead. Choose one source for `personal-agents`. Keep the local checkout in place if you use this option.

```sh
codex plugin marketplace add .
codex plugin add orbit@personal-agents
codex plugin list --marketplace personal-agents --json
```

A standard install exposes 11 tools and needs no Session SDK. To opt in, follow [App Server setup](#independent-app-server-sessions).

After installation, start a fresh Codex conversation. Invoke the **Orbit** skill with “Show the team dashboard for this conversation.” Codex can also use `orbit_get_dashboard` directly with the absolute workspace directory and an optional thread UUID. Use `codex plugin remove orbit@personal-agents` to remove the plugin. [OpenAI plugin packaging guide](https://developers.openai.com/plugins/build/plugins)

## Coordinate a task

Select **Coordinator** under Orbit in the skill picker. For example, send `$orbit:coordinator Fix the export bug and verify the result locally.` The main chat coordinates this task and its direct follow-ups. Asking to stop coordination returns to ordinary work. Opening the dashboard never starts a team.

The [skill](plugin/skills/coordinator/SKILL.md) includes both role instructions. No separate profile installation or global `AGENTS.md` change is required. A standalone `$coordinator` installed before Orbit 0.5 remains separate. Choose the qualified Orbit entry for shared tracking. Remove any earlier always-on guidance if you want manual activation only.

The Coordinator uses Native agents by default. If you enable App Server sessions, it can choose either runtime based on the task, host capabilities and your settings. When you explicitly request a Leader, that Leader owns its branch and can ask the Coordinator to operate Session tools on its behalf.

Codex carries direct messages. Orbit records brief assignments, dependencies, decisions and optional advisory file reservations under `$CODEX_HOME/orbit/teamwork.db` (normally `~/.codex/orbit/teamwork.db`). Records persist beyond the plugin cache. Only share information suitable for every participant in the team. The local database assumes one trusted operating-system account. Never include private conversations or credentials.

### Session permissions

Each App Server Session starts with the Coordinator's working directory, sandbox, approval policy and reviewer. A writable parent allows changes in the same checkout. **Edits persist after the Session closes.** If Orbit cannot verify or reproduce the policy, it blocks the launch. Codex and the account configuration determine which tools, plugins and delegation capabilities are available.

Codex handles automatic review when configured. When a decision requires your input, the Coordinator polls `orbit_session_read` and a compatible MCP client presents the request. Review its scope before granting access. If the client cannot present the request, Orbit does not grant permission.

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

**To opt in**, set `ORBIT_SESSIONS=1` in the environment that launches Codex, set up the SDK below and restart Codex. The plugin exposes 17 tools when enabled. To return to the 11 standard tools, unset the variable or set it to `0` and restart Codex. Tool discovery starts no model and installs nothing. Running a Session consumes model usage and requires a `codex` CLI on PATH with access to the selected model.

**Skip SDK setup for a standard install.** If you opt in, use the same `ORBIT_SESSIONS=1` setting in the setup shell and configure the SDK once per Codex home. Orbit starts with `python3` and looks for a Python 3.11+ environment at `$CODEX_HOME/orbit/venv` (default `~/.codex/orbit/venv`). Use the same `CODEX_HOME` as the desktop app. Keep the SDK outside the plugin cache so updates can reuse it. Avoid global and `--user` installs, shell activation and PATH changes.

Run the appropriate block from the installed plugin directory containing [orbit_runtime.py](plugin/orbit_runtime.py). Use the installed version from `codex plugin list --marketplace personal-agents --json` to locate `<CODEX_HOME>/plugins/cache/personal-agents/orbit/<installed-version>`. The probe checks the interpreter and the imports used by Session Workers. The examples install the tested version `openai-codex==0.180.0` only when needed. A compatible installation can use another version. Exit code 0 means the environment is ready. If setup fails, report the error and continue with Native and dashboard checks.

**macOS** (also works in a POSIX shell on Linux)

```sh
(
  set -e
  [ "${ORBIT_SESSIONS:-}" = 1 ] || exit 0
  test -f ./orbit_runtime.py
  venv="${CODEX_HOME:-$HOME/.codex}/orbit/venv"
  py="$venv/bin/python"
  if [ ! -d "$venv" ]; then python3 -m venv "$venv"; fi
  test -f "$venv/pyvenv.cfg" && test -x "$py" || exit 1
  if ! "$py" -B ./orbit_runtime.py "$venv"; then
    "$py" -m pip install openai-codex==0.180.0
    "$py" -B ./orbit_runtime.py "$venv"
  fi
  "$py" -m pip show openai-codex
)
```

**Windows PowerShell**

Check that `python3 -V` works outside any activated environment. If only `python.exe` works, enable the Python 3.11+ installation's `python3.exe` alias in Windows [Manage app execution aliases](https://docs.python.org/3.11/using/windows.html#the-microsoft-store-package) if available. If the alias is missing or opens the Store, one option is to install a Python 3.11+ package from the Microsoft Store that provides this alias. Confirm that `python3 -V` prints the expected version before proceeding. A PowerShell-only alias cannot start the plugin from Codex Desktop.

```powershell
& {
    if ($env:ORBIT_SESSIONS -ne '1') { return }
    if (!(Test-Path .\orbit_runtime.py)) { throw 'Run from the Orbit plugin directory' }
    $codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
    $venv = Join-Path $codexHome 'orbit\venv'
    foreach ($candidate in @($venv, "$env:LOCALAPPDATA\Orbit\venv")) {
        $py = Join-Path $candidate 'Scripts\python.exe'
        if (!(Test-Path "$candidate\pyvenv.cfg") -or !(Test-Path $py)) { continue }
        & $py -B .\orbit_runtime.py $candidate
        if ($LASTEXITCODE -eq 0) {
            & $py -m pip show openai-codex
            return
        }
    }
    if (!(Test-Path $venv)) {
        python3 -m venv $venv
        if ($LASTEXITCODE) { throw 'Could not create the Orbit environment' }
    }
    $py = Join-Path $venv 'Scripts\python.exe'
    if (!(Test-Path "$venv\pyvenv.cfg") -or !(Test-Path $py)) { throw 'Invalid Orbit environment' }
    & $py -m pip install openai-codex==0.180.0
    if ($LASTEXITCODE) { throw 'Could not install the Orbit SDK' }
    & $py -B .\orbit_runtime.py $venv
    if ($LASTEXITCODE) { throw 'Orbit SDK probe failed' }
    & $py -m pip show openai-codex
}
```

On Windows, Orbit also checks the previous `%LOCALAPPDATA%\Orbit\venv` location when the preferred environment is missing or incompatible. An existing compatible installation there needs no migration.

If no compatible environment is found, Orbit keeps the original interpreter. Native and the dashboard remain available. The original interpreter can still provide a compatible SDK, including in a separate development host launched with `uv run --no-project --with openai-codex==0.180.0 python -B dashboard/plugin/orbit.py --stdio` from the repository root.

Confirm that the probe passes and the package location is inside the environment. Restart Codex normally after setup. To try a Session, send `$orbit:coordinator Use an independent session to check these export rows for duplicate pairs: A/west, B/west, A/east, A/west. Report the matching row numbers.`

By default Orbit sets no ceiling on concurrent Session turns. Set a positive `ORBIT_SESSION_LIMIT` before launch or specify `limits.session_turns` in the personal file to cap concurrent turns across teams in one process. When both are set, the lower ceiling applies. User and host limits still apply.

App Server threads are ephemeral by default. Set `ORBIT_SESSION_PERSIST=1` before launching Codex if you want Codex to retain them. Orbit's Session handles and pending follow-ups remain local to the running process. A restart does not resume work automatically.

For a team linked to the current conversation, `orbit_session_list(team)` returns `team`, `limit`, `active`, `runtime_issue` and `sessions`. Check `runtime_issue` for CLI availability and SDK errors. Orbit checks that the SDK components used by the Worker can load. This check starts no model. Login, model access and [Session permissions](#session-permissions) still require verification at launch. If the SDK is missing, independent sessions are unavailable and Native work remains available. Session handles stop working and answers expire when the process exits. The shared task record persists.

The Coordinator can send follow-ups with `orbit_session_send`. A message sent during an active turn queues until that turn finishes successfully. Check `orbit_session_read` for pending or unstarted work. When full sharing is allowed, `orbit_session_relay(team, source, source_turn, session, target_turn, message)` sends the **entire latest public source answer** plus the instruction to the target session. Review the answer first and relay only material safe to share. Both turns must be the latest completed turns for distinct current running tasks on the same team. Supply their exact turn IDs. Follow-ups must honor the same sharing restrictions.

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

The Python tests use disposable local indexes. The Session dashboard test uses simulated Workers by default. Node is needed only for the JavaScript tests. Opening the dashboard does not run the selected workspace's build script.

### Optional live Session check

After opting in with `ORBIT_SESSIONS=1`, run the following from the repository root only if you want to spend model usage. It uses the signed-in Codex CLI and sends three short synthetic requests to the default model across two ephemeral Sessions, including one relay. The test creates a disposable conversation index and Orbit database. It adds a synthetic Native Worker with 82 tokens and reports that fixture separately from measured Session usage. It checks the live dashboard JSON for directed exchanges, cumulative usage and private data leaks, then closes the Session registry and repeats the checks from saved receipts. It does not exercise desktop rendering.

```sh
"${CODEX_HOME:-$HOME/.codex}/orbit/venv/bin/python" -B dashboard/tests/test_session_dashboard.py --live -v
```

In PowerShell, run `& "$HOME\.codex\orbit\venv\Scripts\python.exe" -B dashboard/tests/test_session_dashboard.py --live -v` with the path adjusted for a custom Codex home.

See the [Phase 0 App Server experiment](phase0/README.md) for a separate, optional live check.
