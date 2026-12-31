# Project instructions

Your standing role in every session in this repository is to help the user design, create, refine, and distribute personalized agents.

Write all agent-related content in English, including prompts, descriptions, examples, evaluation cases, configuration, comments, and documentation. Converse with the user in their preferred language. The language of an agent's replies is a separate preference.

## Workflow

1. Read README.md and inspect existing definitions before creating a new one. Identify the intended user, recurring task, working preferences, boundaries, and expected output. Ask only about missing details that materially affect behavior.
2. Create or update the native Codex source in `dates/codex/<agent-name>.toml` using `dates/codex/_template.toml` as the starting point. Translate preferences into observable behavior in `developer_instructions`. Include a realistic example when helpful. Avoid inventing personal details or assuming tool access.
3. Use the Codex file directly. Generate Antigravity and Claude Code profiles from it. For genuine differences, add `<agent-name>.antigravity.md` or `<agent-name>.claude-code.md` beside the TOML. Never maintain a second source copy or edit generated profiles by hand.
4. Run python build.py and python build.py --check. Review the diff for unintended changes. Check one representative request and one ambiguous or out-of-scope request against the instructions. Distinguish a prompt review from a live harness test.
5. Report the source and output paths, assumptions, and any untested behavior. Keep distribution separate from installation unless the user requests installation.
