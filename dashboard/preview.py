"""Serve the read-only UI prototype and the local profile library on loopback."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent))
import build

ASSETS = {
    "text/javascript": ["icons.js", "art.js", "activity.js", "charts.js", "app.js"],
    "text/css": ["styles.css"],
    "image/svg+xml": ["orbit.svg", "aurora.svg"],
}


def profiles():
    """Reuse the repository validator and renderer without writing any distributions."""
    template = build.SOURCE / "_template.toml"
    markers = set(re.findall(r"<[^<>\n]+>", template.read_text(encoding="utf-8")))
    records = []
    names = set()
    for source in sorted(build.SOURCE.glob("*.toml")):
        if source == template:
            continue
        name = source.stem
        names.add(name)
        record = {"name": name, "description": "", "files": {}}
        records.append(record)
        try:
            text = source.read_text(encoding="utf-8-sig")
            agent = build.read_agent(source, markers)
            record["description"] = agent["description"]
            status = "Valid"
        except (ValueError, OSError) as error:
            agent = None
            text = source.read_text(encoding="utf-8", errors="replace") if source.is_file() else ""
            record["description"] = str(error)
            status = "Incomplete"
        record["files"]["codex"] = {"text": text, "status": status}
        for target in build.TARGETS:
            path = build.DATES / target / f"{name}.md"
            extra = build.SOURCE / f"{name}.{target}.md"
            file = {"text": "", "status": "Missing"}
            if extra.is_file():
                file["extra"] = extra.read_text(encoding="utf-8-sig")
            if path.is_file():
                file["text"] = path.read_text(encoding="utf-8")
                file["status"] = "Unchecked"
                if agent:
                    file["status"] = "Current" if file["text"] == build.render(target, agent) else "Outdated"
            record["files"][target] = file
    unexpected = [
        str(path.relative_to(build.ROOT).as_posix())
        for target in build.TARGETS for path in (build.DATES / target).glob("*.md")
        if path.name != "README.md" and path.stem not in names
    ]
    return {"records": records, "unexpected": unexpected}


class Preview(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/profiles.json":
            try:
                self.send_content("application/json", json.dumps(profiles()))
            except (OSError, ValueError):
                self.send_error(500, "Could not read profile files")
        elif re.fullmatch(r"/(index\.html|projects|sessions|library|(?:session|project|library)/[^/]+)?", path):
            html = (HERE / "index.html").read_text(encoding="utf-8")
            self.send_content("text/html", html.replace("<head>", '<head><base href="/">'))
        else:
            for mime, files in ASSETS.items():
                if path[1:] in files:
                    self.send_content(mime, (HERE / path[1:]).read_text(encoding="utf-8"))
                    return
            self.send_error(404)

    def send_content(self, mime, text):
        body = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Preview) as server:
        print(f"Orbit preview on http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()
