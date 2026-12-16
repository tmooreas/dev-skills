"""Tests for which session `turn` tells of a project's approvals: the one that posts to it, never another's."""
import contextlib
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from argparse import Namespace
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "owner-dash"))
import owner_dash  # noqa: E402

MINE, OTHER = "/s/-tmp/mine.jsonl", "/s/-home/other.jsonl"
APPROVAL = {"kind": "pr", "name": "7", "version": "abc", "action": "approve", "at": "now", "via": "dashboard"}


class Turn(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(owner_dash, "ROOT", self.root))
        self.enterContext(mock.patch.object(owner_dash, "urlopen"))
        (self.root / "watch.heartbeat").touch()

    def post(self, project, session):
        page = self.root / "matrix-in.md"
        page.write_text("| # | PR |\n", encoding="utf-8")
        with mock.patch.dict(os.environ), contextlib.redirect_stdout(io.StringIO()):
            os.environ.pop("PI_SESSION_FILE", None)
            if session:
                os.environ["PI_SESSION_FILE"] = session
            owner_dash.put(Namespace(project=project, kind="matrix", number=None, file=str(page), attach=[]))
        (self.root / project / "inbox.jsonl").write_text(json.dumps(APPROVAL) + "\n", encoding="utf-8")

    def told(self, session, project="default"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            owner_dash.turn(Namespace(project=project, session=session, session_cwd="/tmp", runtime="omp"))
        return {p for p in ("alpha", "beta") if f"--project {p} ack" in out.getvalue()}

    def test_a_session_outside_a_checkout_hears_only_the_project_it_posts_to(self):
        self.post("alpha", MINE)
        self.post("beta", OTHER)
        self.assertEqual(self.told(MINE), {"alpha"})
        self.assertFalse((self.root / "beta" / "session.json").exists())

    def test_a_subagents_post_counts_for_its_parent_session(self):
        self.post("alpha", "/s/-tmp/mine/Walkthrough.jsonl")
        self.assertEqual(self.told(MINE), {"alpha"})
        self.assertEqual(self.told(OTHER), set())

    def test_a_project_posted_without_a_session_reaches_no_named_session(self):
        self.post("alpha", None)
        self.assertEqual(self.told(MINE), set())

    def test_a_caller_naming_no_session_hears_every_project(self):
        self.post("alpha", MINE)
        self.post("beta", OTHER)
        self.assertEqual(self.told(None), {"alpha", "beta"})

    def test_a_named_project_is_heard_whoever_posted_it(self):
        self.post("beta", OTHER)
        self.assertEqual(self.told(MINE, project="beta"), {"beta"})


if __name__ == "__main__":
    unittest.main()
