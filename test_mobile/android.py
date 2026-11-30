"""Exercise the installed web handler in an Android browser using its normal HTTP policies."""

import json
import subprocess
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from mcp_contract_review.web import ASSETS, FIELDS, Handler, page

completed = threading.Event()
results = []


class BrowserProbe(Handler):
    initial_page = page(
        {k: ASSETS.joinpath(f).read_text(encoding="utf-8") for k, f in FIELDS.items()}
    )

    def send_content(self, code, kind, content):
        if kind == "text/html":
            content = content.replace(b"</html>", b'<script src="/_probe.js"></script></html>')
        super().send_content(code, kind, content)

    def do_GET(self):
        route = urlsplit(self.path)
        if route.path == "/_probe.js":
            self.send_content(
                200, "text/javascript", Path(__file__).with_name("probe.js").read_bytes()
            )
        elif route.path == "/_result":
            results.append(json.loads(parse_qs(route.query)["data"][0]))
            self.send_content(200, "text/plain", b"Done")
            completed.set()
        else:
            super().do_GET()


def adb(*args):
    return subprocess.check_output(["adb", *args], text=True, encoding="utf-8", timeout=40)


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), BrowserProbe) as server:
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
