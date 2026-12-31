# Codex dashboard design

**Status** — [Interactive UI prototype](../dashboard/README.md) available in Liquid Glass and Graphite. Activity is simulated. Event collection, persistence and deployment are pending.

## 1. One local service, independent views

Run one dashboard on the user's computer and open it alongside any local Codex conversation. The user can ask the Coordinator to open the current project or session directly. A project switcher remains available for browsing and for cases where the current scope is unclear.

The dashboard observes activity. The [Coordinator and its team](agent-architecture.md#1-one-coordinator-per-project-a-team-for-each-task) own decisions and execution. They can work with the dashboard offline and never need to send progress messages solely to maintain it.

```mermaid
flowchart LR
    subgraph Host["Windows host"]
        C["Local Codex sessions"] --> H["User-level hooks"]
        H --> R["Local event collector"]
        B["Codex browser tab"]
        L["Codex sources and two adaptations"]
    end
    subgraph Docker["One Docker Compose deployment"]
        S["Dashboard web app and API"]
        D[("SQLite on a persistent volume")]
        S <--> D
    end
    R -->|"Selected event metadata"| S
    L -->|"Read-only access"| S
    B <-->|"Loopback HTTP"| S
```

Maintain the dashboard centrally in this agents repository. **No setup is required in target repositories.** The initial design requires no Codex plugin or cloud service.

## 2. Opening the right view

The examples use `http://127.0.0.1:3000` as the local base address. The port is configurable. The [Codex built-in browser](https://learn.chatgpt.com/docs/browser) supports a split view so the user can keep chat and the dashboard side by side.

| User request | Example route | What the user sees |
| --- | --- | --- |
| “Open the global dashboard.” | `/` | Projects with recorded activity, recent sessions, and a link to the shared agent library. |
| “Open this project's dashboard.” | `/project/agents` | Sessions for this project, recent agent activity, and the last update for each session. |
| “Open this session's dashboard.” | `/session/s-42` | This conversation's observed agents, relationships supported by the data, and an activity timeline. |

Each view names its scope in the header. A session links back to its project, and a project links back to Global. Direct links should survive a refresh and be usable as bookmarks. If the Coordinator cannot open the browser directly, it can return the same link in chat.

### Resolving a request

1. **Project** — Resolve the current working directory (`cwd`) to a project root on the host. Use the same lookup for the Coordinator's links and incoming events. Keep a stable local key for each normalized root. A subdirectory maps to its project, and two repositories named `website` receive distinct keys. Only the key appears in the URL.
2. **Session** — Use the current conversation's identifier when the calling context supplies it reliably. Match it to the recorded session and check its project. Where the identifier is missing or ambiguous, open the project view and offer its sessions. The newest event is never sufficient to choose a conversation.
3. **Fallback** — If the project itself is unknown, offer the project picker. Store any mapping in local dashboard preferences. A stale link should explain which record is unavailable and offer navigation back to a known view.

### Concurrent work

Suppose the user is reading Session A in the Agents project while a Worker in the Website project finishes. Global and Website can update their activity. The tab showing Session A stays on Session A. Opening Website in a second tab leaves the first tab unchanged.

**Each tab follows its own URL.** Opening a direct link is the default. Automatic switching when the user changes chats is a possible later enhancement. It requires a reliable signal for the conversation the user is viewing. A background hook only indicates that something happened.

## 3. Local deployment and event collection

- **Windows host** — Configure user-level [Codex Hooks](https://learn.chatgpt.com/docs/hooks) in `$CODEX_HOME/hooks.json` and review them in Codex. On Windows the default path is `%USERPROFILE%\.codex\hooks.json`. A small host-side collector resolves each event's project, filters the payload, and sends selected metadata to the local API.
- **Docker Compose** — Run the web interface and API together. Publish the application port on `127.0.0.1` only. Keep SQLite data in a persistent Docker volume so recreating the container preserves history. [Docker Desktop port publishing](https://docs.docker.com/desktop/features/networking/)
- **Browser** — Read the selected view from the API. The service can keep receiving events while the browser tab is closed. A disconnected view shows its last update and flags potentially stale data.

### What the timeline can say

| Input | Display | Interpretation |
| --- | --- | --- |
| `SessionStart` | Session started or resumed | Reuse the same session record when its identifier repeats. |
| `SubagentStart` and `SubagentStop` | Agent activity with time and type | A stop event alone cannot establish that a task passed review. |
| `Stop` and `SessionEnd` | Turn stopped or session ended | Keep turn completion distinct from closing the conversation. |
| Optional tool or compaction events | Activity markers | Include only when they help the user understand progress. |

Record the project key, event time, and `hook_event_name` with the available `session_id`, `turn_id`, `agent_id`, and `agent_type`. For sub-agent events, `session_id` refers to the parent session. Show a flat list when deeper relationships are uncertain. A generic agent type can cover many assignments. Display a professional role only when reliable data supplies it.

Collect minimal metadata by default. Exclude prompts, transcripts, source code, tool arguments, and tool output from event storage. The activity view covers events received from configured local sessions. It cannot promise earlier history or coverage of remote environments.

If the service is unavailable, the collector should return promptly and let Codex continue. Show missing or uncertain activity honestly. An absent stop event is insufficient evidence that an agent is still running.

## 4. Shared agent library

The read-only library works without activity events. Give the app read-only access to the three directories under [dates/](../dates/). The app does not need to mount every observed project.

- List saved profiles from [dates/codex/](../dates/codex/), counting only TOML files and excluding `_template.toml`. Explain incomplete definitions. Show “No saved agents yet” only when the source library is empty.
- Selecting a profile shows the Codex TOML as the editable source of truth, including its `developer_instructions`. Display optional additions alongside the matching [Antigravity](../dates/antigravity/) and [Claude Code](../dates/claude-code/) adaptations.
- Show source validation for Codex and build status for the two generated profiles. Reuse the comparison logic in [build.py](../build.py) to distinguish current, missing, outdated, unexpected, and unchecked files. A Codex profile can be usable before either conversion. A matching file alone cannot prove installation.
- Offer a copyable request to create or revise a profile through the Coordinator. Temporary agents appear in activity without becoming saved profiles.

## 5. Checks before rollout

First validate the read-only library against the repository. Then add host events and exercise the three dashboard views together. These scenarios describe acceptance criteria for future implementation.

| Scenario | Expected behavior |
| --- | --- |
| Two sessions in one project | The project lists both. Each direct session link shows only its own activity. |
| Two repositories share a name | Their records stay separate, including activity from nested working directories. |
| Another project runs in the background | The visible tab stays on the selected URL. |
| Current session ID is unavailable | The Coordinator opens the project list of sessions and lets the user choose. |
| No saved agents, one temporary Worker | The library is empty and the session still shows the observed Worker. |
| One Codex TOML before its first build | One agent is visible. The source can be inspected and both adaptations show as missing. |
| Dashboard offline or restarted | Codex continues. Existing history survives container recreation with its volume. Gaps remain visible where detectable. |

## 6. Later options

Validate advanced features separately. The [Codex App Server](https://learn.chatgpt.com/docs/app-server) is a candidate for richer thread information. Access to the desktop app's existing conversations, focus changes, complete message history, exact token usage, and agent controls needs verification before any of those features can be promised.

Other candidates include a view for inspecting and correcting project knowledge with source links, prompt editing, selective rebuilds, version history, and a playground. Keep Codex as the first activity source. Antigravity could later feed the same views. Retain the Claude Code distribution while deferring dedicated integration work.
