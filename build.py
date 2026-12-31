"""Build Antigravity, Claude Code and the bundled Orbit role references."""

import argparse
from pathlib import Path
import re

from dashboard.plugin.agent_format import TARGETS, read_agent, render as render_profile

ROOT = Path(__file__).resolve().parent
DATES = ROOT / "dates"
SOURCE = DATES / "codex"
ORBIT_ROLES = ROOT / "dashboard" / "plugin" / "skills" / "coordinator" / "references"


def render(target, agent):
    return render_profile(target, agent, SOURCE)


def distributions():
    template = SOURCE / "_template.toml"
    placeholders = set(re.findall(r"<[^<>\n]+>", template.read_text(encoding="utf-8")))
    for path in sorted(SOURCE.glob("*.toml")):
        if path == template:
            continue
        agent = read_agent(path, placeholders)
        for target in TARGETS:
            yield DATES / target / f"{agent['name']}.md", render(target, agent)
    # Bundle only these roles. A missing source must fail the build.
    for filename in ("coordinator.toml", "leader.toml"):
        yield ORBIT_ROLES / filename, (SOURCE / filename).read_text(encoding="utf-8")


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
    for path in ORBIT_ROLES.glob("*.toml"):
        if path not in outputs:
            issues.append(f"Unexpected output: {path.relative_to(ROOT)}")
    if issues:
        raise SystemExit("\n".join(issues))
    print(f"Verified {len(outputs)} distributions.")


if __name__ == "__main__":
    main()
