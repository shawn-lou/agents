"""Convert native Codex agents to Antigravity and Claude Code Markdown."""

import argparse
import json
from pathlib import Path
import re
import sys
import tomllib

ROOT = Path(__file__).resolve().parent
DATES = ROOT / "dates"
SOURCE = DATES / "codex"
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


def render(target, agent):
    # JSON strings and booleans are valid YAML scalars, including quoted descriptions.
    header = {"name": agent["name"], "description": agent["description"], **TARGETS[target]}
    frontmatter = "\n".join(f"{key}: {yaml_scalar(value)}" for key, value in header.items())
    prompt = agent["developer_instructions"].strip("\n")
    addition = SOURCE / f"{agent['name']}.{target}.md"
    if addition.is_file():
        prompt += "\n\n" + addition.read_text(encoding="utf-8-sig").strip()
    return f"---\n{frontmatter}\n---\n\n{prompt}\n"


def distributions():
    template = SOURCE / "_template.toml"
    placeholders = set(re.findall(r"<[^<>\n]+>", template.read_text(encoding="utf-8")))
    for path in sorted(SOURCE.glob("*.toml")):
        if path == template:
            continue
        agent = read_agent(path, placeholders)
        for target in TARGETS:
            yield DATES / target / f"{agent['name']}.md", render(target, agent)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Report drift without writing")
    args = parser.parse_args()
    try:
        outputs = dict(distributions())
    except (ValueError, OSError) as error:
        parser.error(str(error))

    issues = []
    for path, content in outputs.items():
        if path.is_file() and path.read_text(encoding="utf-8") == content:
            continue
        if args.check:
            issues.append(f"Missing or outdated: {path.relative_to(ROOT)}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
            print(f"Updated {path.relative_to(ROOT)}")
    for target in TARGETS:
        for path in (DATES / target).glob("*.md"):
            if path.name != "README.md" and path not in outputs:
                issues.append(f"Unexpected output: {path.relative_to(ROOT)}")
    if issues:
        raise SystemExit("\n".join(issues))
    print(f"Verified {len(outputs)} distributions.")


if __name__ == "__main__":
    main()
