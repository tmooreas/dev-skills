"""Tests for the word "proposal": commands and pages say it, and what is stored stays readable by an older checkout."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock
from urllib.request import urlopen

TOOL = pathlib.Path(__file__).resolve().parents[1] / "owner-dash"
sys.path.insert(0, str(TOOL))
import owner_dash  # noqa: E402


class Proposals(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        (self.root / "text.md").write_text("# One cache\n\nBuild it.")

    def dash(self, *args):
        out = subprocess.run([sys.executable, str(TOOL / "owner_dash.py"), "--project", "p", *args], text=True,
                             capture_output=True, env={**os.environ, "OWNER_DASH_DIR": str(self.root)})
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout

    def test_both_words_work_and_the_store_is_unchanged(self):
        self.dash("put", "proposal", "one-cache", str(self.root / "text.md"))
        self.dash("put", "brief", "two-cache", str(self.root / "text.md"))
        self.assertEqual(sorted(f.name for f in (self.root / "p" / "briefs").iterdir()), ["one-cache.md", "two-cache.md"])
        self.assertIn("proposal one-cache approve", self.dash("record", "approve", "proposal", "one-cache"))
        self.assertEqual(json.loads((self.root / "p" / "approvals.jsonl").read_text())["kind"], "brief")
        self.assertIn("proposal one-cache approve", self.dash("approvals"))

    def test_the_page_says_proposals_and_an_old_link_still_opens(self):
        self.dash("put", "proposal", "one-cache", str(self.root / "text.md"))
        with mock.patch.object(owner_dash, "ROOT", self.root):
            server = ThreadingHTTPServer(("127.0.0.1", 0), owner_dash.Handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            get = lambda path: urlopen(f"http://127.0.0.1:{server.server_port}{path}").read().decode()
            listing = get("/p/proposals/")
            self.assertIn("<h1>Proposals</h1>", listing)
            self.assertIn('href="/p/proposals/one-cache.md"', listing)
            self.assertNotIn("/p/briefs/", listing)
            for path in ("/p/proposals/one-cache.md", "/p/briefs/one-cache.md"):
                self.assertIn("Build it.", get(path))
                self.assertIn("Approve one-cache", get(path))


if __name__ == "__main__":
    unittest.main()
