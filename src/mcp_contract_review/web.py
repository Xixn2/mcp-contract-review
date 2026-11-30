"""Browser interface for local or explicitly shared snapshot analysis."""

from __future__ import annotations

import argparse
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from urllib.parse import parse_qs, urlsplit

from .core import compare, load_json

ASSETS = files(__package__).joinpath("assets")
FIELDS = {"before": "baseline.json", "after": "candidate.json"}
MAX_BODY = 4 * 1024 * 1024


def analyze(values: dict[str, str]) -> tuple[str, str]:
    changes = compare(load_json(values["before"]), load_json(values["after"]))
    if not changes:
        return "Unchanged", "The two catalogs describe the same tools."
    return f"{len(changes)} contract changes", "\n".join(
        f"{c.severity.upper()} {c.path} — {c.reason}" for c in changes
    )


def page(values: dict[str, str], heading: str = "", text: str = "") -> bytes:
    report = ""
    if heading:
        report = f'<section class="result" id="result"><h2>{escape(heading)}</h2><pre>{escape(text)}</pre></section>'
    html = ASSETS.joinpath("form.html").read_text(encoding="utf-8")
    return html.format(report=report, **{k: escape(v) for k, v in values.items()}).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    initial_page: bytes

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def send_content(self, code: int, kind: str, content: bytes):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        # Browsers retain the origin on same-origin form submissions under this policy.
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'self'; script-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        if self.path == "/":
            self.send_content(200, "text/html", self.initial_page)
        elif self.path in ("/ui.css", "/files.js"):
            kind = "text/css" if self.path == "/ui.css" else "text/javascript"
            self.send_content(200, kind, ASSETS.joinpath(self.path[1:]).read_bytes())
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/":
            self.send_error(404)
            return
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc != self.headers.get("Host"):
            self.send_error(403)
            return
        if self.headers.get_content_type() != "application/x-www-form-urlencoded":
            self.send_error(415)
            return
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self.send_error(411)
            return
        if not 0 <= size <= MAX_BODY:
            self.send_error(413)
            return
        values = dict.fromkeys(FIELDS, "")
        try:
            form = parse_qs(
                self.rfile.read(size).decode("utf-8"),
                strict_parsing=True,
                keep_blank_values=True,
                max_num_fields=len(FIELDS),
                errors="strict",
            )
            if form.keys() != FIELDS.keys() or any(len(v) != 1 for v in form.values()):
                raise ValueError("submit one JSON document per field")
            values = {k: v[0] for k, v in form.items()}
            heading, result = analyze(values)
            self.send_content(200, "text/html", page(values, heading, result))
        except (ValueError, TypeError, RecursionError) as error:
            self.send_content(400, "text/html", page(values, "Invalid input", str(error)))


def serve(bind: str, port: int, initial: dict[str, str] | None = None) -> None:
    if not 0 <= port <= 65535:
        raise ValueError("port must be between 0 and 65535")
    values = {k: ASSETS.joinpath(f).read_text(encoding="utf-8") for k, f in FIELDS.items()}
    if initial:
        values.update(initial)

    class BrowserHandler(Handler):
        initial_page = page(values, *analyze(values)) if initial else page(values)

    with ThreadingHTTPServer((bind, port), BrowserHandler) as server:
        print(f"Listening on http://{bind}:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def add_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--bind", default="127.0.0.1", help="IPv4 address or interface hostname")
    parser.add_argument("--port", type=int, default=8766)
