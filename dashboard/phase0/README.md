# Phase 0 · One App Server turn

For this duplicate-row check, a Native Worker and an independent SDK thread reached the same answer. Use Native for this task. The SDK experiment shows that a fresh thread can take its first assignment as external data and return a verifiable result.

## Run the live check

From the repository root, use Python 3.11+, uv and a signed-in Codex CLI on PATH with access to `gpt-6.3-astra`. This uses your Codex account and consumes model usage. The process inherits your environment and reads your Codex configuration. Run it only in a trusted development environment.

```sh
uv run --no-project --script dashboard/phase0/pilot.py
```

uv resolves the SDK pinned in [pilot.py](pilot.py) outside the Orbit plugin. The script starts an ephemeral thread in an empty temporary directory. It checks the returned policy and sends four synthetic rows as an [ExternalMessage](https://learn.chatgpt.com/docs/codex-sdk#pass-content-from-another-system). After 90 seconds it requests interruption. This timer does not guarantee process exit.

Look for `preflight passed`, exit code zero and this `finding` in the last JSON line. If preflight fails, inspect the reported mismatch before retrying. Keep the policy checks in place.

```json
{"duplicate_rows":[1,4],"record_id":"A","destination":"west"}
```

## Observations on Windows

Only the SDK first turn runs with the command above. The other rows describe separate checks. Timings are individual observations.

| Check | Observed result |
| --- | --- |
| Native baseline | A history-free Worker returned the expected JSON for the same brief without calling tools. No comparable timing was recorded. |
| SDK first turn | `openai-codex 0.180.0` with local CLI `0.180.0-alpha.5.1` completed in 4.78 s after imports. The items were `functionCallOutput` for the supplied fixture and `agentMessage` for the answer. The finding matched, no MCP tools were listed and the temporary directory remained empty. |
| Same-thread follow-up | A separate two-turn run returned the finding in 4.33 s. After `thread.read()` confirmed idle, a second external message asked for row 3’s destination without repeating the rows. A distinct turn returned `east` at 6.69 s total. Both turns preserved external input provenance and left the directory empty. |
| Idle startup | Direct stdio reached an ephemeral thread in 204 ms and exited at 224 ms. The SDK client reached an idle thread in 85 ms and exposed the effective read-only sandbox, disabled sandbox network and `never` approval policy with reviewer `user`. Neither probe ran a model turn. |
| Orbit MCP lifecycle | Two Orbit 0.6.0 processes with synthetic root and child IDs exposed the same nine tools. Both could create teams and read concurrent writes in a disposable Codex home. Both survived one second idle. Closing one input stream left the other process responsive. Both exited cleanly on EOF. |

The feature list still reported `unified_exec` enabled in a separate probe. The absence of tool calls in one turn cannot prove isolation. These checks leave trusted root-only authorization, actual desktop host lifetime, sidebar visibility, parent wake-up and persistent resume unverified.
