# Orbit

Orbit is a dark, read-only UI prototype for the [Codex dashboard](../docs/codex-dashboard.md). Both designs use the same sample activity and support narrow views alongside chat.

## Preview

Open [index.html](index.html) directly for the offline demo. It uses hash links and shows two example library entries with unchecked file status.

For clean URLs and local profile previews, run the following from the repository root with Python 3.11 or later. No packages or installation are required.

```sh
python dashboard/preview.py
```

Open [Liquid Glass](http://127.0.0.1:3000/?style=glass) or [Graphite](http://127.0.0.1:3000/?style=graphite). The preview listens on loopback only. Use `--port` to change the port and Ctrl+C to stop the foreground process.

## Try the prototype

- Choose the current style name to switch designs, preview Windows or macOS conventions, or reduce motion. Auto follows the browser platform. OS motion preferences take priority.
- Search with Ctrl+K or ⌘K. Try [Agents](http://127.0.0.1:3000/project/agents) and [session s-42](http://127.0.0.1:3000/session/s-42). Select an agent to filter the timeline.
- Change the time range and metric. Hover over the chart or focus it and use the arrow keys. The totals count events, distinct sessions and distinct agent instances observed within the selected period.
- In the [library](http://127.0.0.1:3000/library), select a profile to inspect its Codex source and both adaptations. The Python preview reads the repository files on page load and uses [build.py](../build.py) for validation and comparison. Reload after editing a profile.

All project names, sessions, paths, timestamps and events in [activity.js](activity.js) are illustrative. The preview does not connect to Codex, install hooks, edit profiles or start agents. The local server makes profile contents available to local clients for as long as it runs.

The vector icons in [icons.js](icons.js) come from [Lucide](LUCIDE-LICENSE.txt). Project marks, avatars, wallpaper and charts are local SVGs.
