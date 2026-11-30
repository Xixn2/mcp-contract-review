"""Exercise the installed browser service through desktop engines with a narrow viewport."""

import os
import subprocess
import unittest

from playwright.sync_api import sync_playwright


class BrowserUI(unittest.TestCase):
    def test_browser_forms(self):
        server = subprocess.Popen(
            ["mcp-contract-review", "web", "--port", "0"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
        )
        try:
            assert server.stdout is not None
            url = server.stdout.readline().strip().removeprefix("Listening on ")
            with sync_playwright() as pw:
                engines = [(pw.chromium, None), (pw.firefox, None), (pw.webkit, None)]
                if os.environ.get("TEST_EDGE") == "1":
                    engines.append((pw.chromium, "msedge"))
                if os.environ.get("TEST_CHROME") == "1":
                    engines.append((pw.chromium, "chrome"))
                for engine, channel in engines:
                    with self.subTest(browser=channel or engine.name):
                        browser = engine.launch(channel=channel)
                        try:
                            page = browser.new_page(
                                viewport={"width": 375, "height": 812}, has_touch=True
                            )
                            page.set_default_timeout(10000)
                            page.goto(url)
                            page.get_by_role("button", name="Compare contracts", exact=True).click()
                            self.assertIn(
                                "BREAKING /tools/lookup", page.locator("#result").inner_text()
                            )
                            self.assertTrue(
                                page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                            )
                            page.locator("textarea").first.fill("invalid")
                            page.get_by_role("button", name="Compare contracts", exact=True).click()
                            self.assertIn("Invalid input", page.locator("#result").inner_text())
                        finally:
                            browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)
            if server.stdout:
                server.stdout.close()
