# Orbit dashboard design

Orbit is distributed as a [local Codex plugin](../dashboard/README.md) through the [repository marketplace](../.agents/plugins/marketplace.json). The plugin directory is self-contained and can run from the Codex installation cache. Only Codex has a dashboard implementation. Antigravity and Claude Code remain profile formats.

## Invocation and rendering

1. The [Orbit skill](../dashboard/plugin/skills/orbit/SKILL.md) identifies the requested workspace and thread. The operator can call the read-only MCP tool for a summary or request the visual dashboard.
2. Codex launches [the plugin entry point](../dashboard/plugin/orbit.py) through [stdio](../dashboard/plugin/.mcp.json). It reads metadata on demand. No listener, project setup, outbound request or persistent activity cache is required.
3. The tool gives the host a concise text result, structured details for a matched team, and UI data in result metadata. The [MCP Apps resource](https://developers.openai.com/plugins/build/app-quickstart) is `ui://orbit/dashboard.html`. It contains the scripts and styles and initially contains no user data. An embedding host provides the tool result. Refresh calls the same tool with the original arguments.
4. On clients without MCP Apps rendering, the same plugin can write a private, self-contained HTML snapshot for Codex's file preview. The file contains local navigation and data. It makes no network requests. Each new snapshot requires a new output path.

The [thread entrypoint](https://github.com/openai/mcp-extensions/blob/main/docs/spec.md#thread-entrypoint) registers Orbit for manual opening from the conversation's side panel. The host invokes `orbit_open_panel` with empty arguments. Orbit resolves the workspace using the supplied thread ID or asks for an absolute project path. The panel polls every ten seconds while visible. The host controls entry discovery, pinning and retention. Each conversation has its own panel.

## Workspace and session identity

The absolute project path resolves to its nearest repository root. A stable project key derives from the normalized path, so directories with identical names stay separate. The current adapter includes up to 100 recent, unarchived user threads in that workspace with priority given to an explicitly requested thread. Nested Git repositories are excluded.

The main thread is selected by an explicit UUID or by `CODEX_THREAD_ID` if the launcher provides it. A missing or unrelated identifier leaves a picker. Background events do not select a new conversation. Session links navigate inside the view. Copying a session ID lets the user request the same scope again.

## Metadata boundary

The [collector](../dashboard/plugin/collector.py) is an adapter for the local Codex storage layout observed during development. It expects `state_5.sqlite`, optional `thread_history_1.sqlite`, and local session records under `CODEX_HOME` or the user's `.codex` directory. These are version-dependent implementation details. Other versions, remote sessions and incomplete histories may lack data. Missing history marks the view partial. The plugin never modifies these sources or substitutes sample records on failure.

| View | Evidence and limits |
| --- | --- |
| Team | Explicit spawn edges identify parents. Coordinator labels the main thread by convention when no role is recorded. Missing roles on other agents use a generic label. Unknown relationships in the view are shown separately. |
| Messages | Completed assignment, send and follow-up records with same-team sender and receiver IDs. A lifecycle event alone cannot establish message direction or delivery. Message text, user prompts, tool arguments and tool output are omitted. |
| Usage | The most recent complete token count found in the last 8 MiB of a matching rollout. Input plus output counts each category once. This is cumulative usage, not billing. The context percentage is an estimate from the last request. |
| Activity | Observed thread creation, turn boundaries, tool events, compaction and collaboration markers. A completed turn cannot establish the end of a session or acceptance of an agent's work. |
| Library | Read-only validation against the [shared renderer](../dashboard/plugin/agent_format.py). The plugin reads profile data as files and never executes the target project's code. Profile bodies require local snapshot opt-in. |

## Interface

Orbit uses the subagent thread UUID to select the desktop identicon. The [local adapter](../dashboard/plugin/avatars.py) matches the 28 dark icons observed in desktop build 26.1218.102019 by content digest. It reads only the resource index and matching SVGs from the installed application's `webview.asar`. It never executes desktop code. A future palette or mapping change may require an adapter update. Different threads can share a slot, so identity and filtering always use the thread ID.

The plugin package contains no desktop artwork. Only the UI resource and generated private snapshots contain local icons, with snapshots limited to the team's selected slots. The model-facing tool result carries slot numbers only. The static demo has no local resource access.

The Team tab leads with the organization. A narrow Codex panel starts with the indented list. A wide panel uses a top-down tree with siblings side by side. Both layouts share the same agent IDs and preserve expanded nodes while switching. Messages and Usage can span all included sessions in the project. Instance IDs separate agents with the same role. The activity chart and recent session list below the team honor a separate time range.

## Verification

Test plugin discovery, skill loading, stdio initialization, tool calls and resource reads in an isolated Codex home. Exercise the resource in an MCP Apps host or a test bridge. Verify the private snapshot independently in a local browser. Include missing usage, no thread match, a nested team, cross-session recipients, malformed trailing tokens, retained expanded nodes and unavailable history. Record host-specific rendering limitations separately from protocol tests.
