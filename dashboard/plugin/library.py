"""Inspect trusted profile formats without executing code from a selected workspace."""

from pathlib import Path
import re

from agent_format import TARGETS, read_agent, render


def profiles(root, include_text=False):
    dates = Path(root).resolve() / "dates"
    source = dates / "codex"
    template = source / "_template.toml"
    records, unexpected = [], []
    result = {"records": records, "unexpected": unexpected}
    if dates.is_symlink() or source.is_symlink() or template.is_symlink() or not template.is_file():
        result["note"] = "No profile library in this project. Set ORBIT_LIBRARY to the agents repository to use it."
        return result
    markers = set(re.findall(r"<[^<>\n]+>", template.read_text(encoding="utf-8")))
    for path in sorted(source.glob("*.toml")):
        if path == template or path.is_symlink() or not path.is_file():
            continue
        name = path.stem
        if not re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", name):
            continue
        try:
            agent = read_agent(path, markers)
        except (ValueError, OSError):
            agent = None
        files = {"codex": {"status": "Valid" if agent else "Incomplete"}}
        if include_text:
            files["codex"]["text"] = path.read_text(encoding="utf-8-sig", errors="replace")
        for target in TARGETS:
            extra = source / f"{name}.{target}.md"
            output = dates / target / f"{name}.md"
            info = files[target] = {"status": "Missing"}
            if extra.is_symlink() or output.is_symlink() or output.parent.is_symlink():
                info["status"] = "Unchecked"
                continue
            if include_text and extra.is_file():
                info["extra"] = extra.read_text(encoding="utf-8-sig")
            if output.is_file():
                content = output.read_text(encoding="utf-8")
                info["status"] = "Unchecked"
                if agent:
                    info["status"] = "Current" if content == render(target, agent, source) else "Outdated"
                if include_text:
                    info["text"] = content
        records.append({"name": name, "description": agent["description"] if agent else "Incomplete profile.",
                        "files": files})
    names = {r["name"] for r in records}
    for target in TARGETS:
        if not (dates / target).is_symlink():
            unexpected.extend(f"dates/{target}/{p.name}" for p in sorted((dates / target).glob("*.md"))
                              if p.stem not in names and p.name != "README.md")
    return result
