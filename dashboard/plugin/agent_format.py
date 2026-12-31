"""Shared profile validation and rendering for the repository and Orbit."""

import json
import re
import sys
import tomllib

TARGETS = {
    "antigravity": {"model": "inherit", "subagent": True, "mainAgent": True},
    "claude-code": {"model": "claude-opus-5-6"},
}
REQUIRED = ("name", "description", "developer_instructions")


def yaml_scalar(value):
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def read_agent(path, placeholders):
    try:
        agent = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"{path}: {error}") from error

    for field in REQUIRED:
        value = agent.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{path}: {field} must be a nonempty string")
        if any(marker in value for marker in placeholders):
            raise ValueError(f"{path}: replace the template placeholders in {field}")

    name = agent["name"]
    if name != path.stem:
        raise ValueError(f"{path}: name must match the filename without .toml")
    if name == "readme" or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise ValueError(f"{path}: invalid or reserved agent name: {name}")

    extra = sorted(agent.keys() - set(REQUIRED) - {"model"})
    if extra:
        print(
            f"{path.name}: review Codex-only settings before installation: {', '.join(extra)}",
            file=sys.stderr,
        )
    return agent


def render(target, agent, source):
    # JSON strings and booleans are valid YAML scalars, including quoted descriptions.
    header = {"name": agent["name"], "description": agent["description"], **TARGETS[target]}
    frontmatter = "\n".join(f"{key}: {yaml_scalar(value)}" for key, value in header.items())
    prompt = agent["developer_instructions"].strip("\n")
    addition = source / f"{agent['name']}.{target}.md"
    if addition.is_file():
        prompt += "\n\n" + addition.read_text(encoding="utf-8-sig").strip()
    return f"---\n{frontmatter}\n---\n\n{prompt}\n"
