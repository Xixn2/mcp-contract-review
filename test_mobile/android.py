"""Run the packaged browser surface in an Android emulator using its installed browser."""

import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

completed = threading.Event()
results = []


class Handler(BaseHTTPRequestHandler):
    def app(self, data=None):
        with urlopen(
            Request(
                origin + self.path,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            ),
            timeout=10,
        ) as response:
            html = response.read()
            kind = response.headers.get_content_type()
        if kind == "text/html":
            html = html.replace(b"</html>", b'<script src="/_probe.js"></script></html>')
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(html)

    def do_GET(self):
        if self.path == "/_probe.js":
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.end_headers()
            self.wfile.write(Path(__file__).with_name("probe.js").read_bytes())
        else:
            self.app()

    def do_POST(self):
        data = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path != "/_result":
            self.app(data)
            return
        results.append(json.loads(data))
        self.send_response(204)
        self.end_headers()
        completed.set()


def adb(*args):
    return subprocess.check_output(["adb", *args], text=True, encoding="utf-8", timeout=40)


if __name__ == "__main__":
    host = subprocess.Popen(
        ["mcp-contract-review", "web", "--port", "0"], stdout=subprocess.PIPE, text=True
    )
    assert host.stdout is not None
    origin = host.stdout.readline().strip().removeprefix("Listening on ").rstrip("/")
    try:
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            port = str(server.server_port)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            adb("reverse", "tcp:" + port, "tcp:" + port)
            try:
                url = "http://127.0.0.1:" + port + "/"
                packages = adb("shell", "pm", "list", "packages").splitlines()
                options = []
                for pkg in (
                    "org.chromium.webview_shell",
                    "com.android.browser",
                    "com.android.chrome",
                ):
                    if "package:" + pkg in packages:
                        options = ["-p", pkg]
                        break
                print(
                    adb(
                        "shell",
                        "am",
                        "start",
                        "-W",
                        "-a",
                        "android.intent.action.VIEW",
                        "-d",
                        url,
                        *options,
                    ),
                    flush=True,
                )
                if not completed.wait(75):
                    raise RuntimeError("Android browser did not report a result")
                print(json.dumps(results, ensure_ascii=False))
                if not results[0]["ok"] or "Android" not in results[0]["userAgent"]:
                    raise RuntimeError("Android browser check failed")
            finally:
                adb("reverse", "--remove", "tcp:" + port)
                server.shutdown()
    finally:
        host.terminate()
        host.wait(timeout=10)
