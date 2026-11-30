import subprocess
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from mcp_contract_review.web import FIELDS


class BrowserService(unittest.TestCase):
    def test_installed_service_serves_forms_assets_and_validation(self):
        proc = subprocess.Popen(
            ["mcp-contract-review", "web", "--port", "0"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
        )
        try:
            assert proc.stdout is not None
            url = proc.stdout.readline().strip().removeprefix("Listening on ")
            self.assertTrue(url.startswith("http://127.0.0.1:"))
            with urlopen(url, timeout=10) as response:
                self.assertEqual(response.headers["Referrer-Policy"], "same-origin")
                self.assertIn('method="post"', response.read().decode())
            with urlopen(url + "files.js", timeout=5) as response:
                self.assertIn(b"FileReader", response.read())
            fields = {k: Path("examples", f).read_text(encoding="utf-8") for k, f in FIELDS.items()}

            def post(values):
                request = Request(url, data=urlencode(values).encode("ascii"))
                return urlopen(request, timeout=10)

            with post(fields) as response:
                self.assertIn("BREAKING /tools/lookup", response.read().decode())
            fields[next(iter(fields))] = "invalid"
            with self.assertRaises(HTTPError) as err:
                post(fields)
            self.assertEqual(err.exception.code, 400)
            self.assertIn(b"Invalid input", err.exception.read())
            err.exception.close()
        finally:
            proc.terminate()
            proc.wait(timeout=10)
            if proc.stdout:
                proc.stdout.close()
