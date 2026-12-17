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


class Notices(Turn):
    def say(self, text, to=()):
        with contextlib.redirect_stdout(io.StringIO()):
            owner_dash.notice(Namespace(text=text, to=list(to)))

    def heard(self, project):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            owner_dash.turn(Namespace(project=project, session=None, session_cwd="/tmp", runtime="omp"))
        return out.getvalue()

    def setUp(self):
        super().setUp()
        for project in ("alpha", "beta", "live"):
            (self.root / project).mkdir()

    def test_a_notice_reaches_every_project_and_not_the_live_folder(self):
        self.say("briefs now carry the stop rule")
        self.assertIn("briefs now carry the stop rule", self.heard("alpha"))
        self.assertIn("briefs now carry the stop rule", self.heard("beta"))
        self.assertFalse((self.root / "live" / "notices.jsonl").exists())

    def test_a_notice_to_one_project_reaches_only_it(self):
        self.say("only alpha", to=["alpha"])
        self.assertIn("only alpha", self.heard("alpha"))
        self.assertNotIn("only alpha", self.heard("beta"))

    def test_a_notice_to_an_unknown_project_is_refused(self):
        with self.assertRaises(SystemExit):
            self.say("x", to=["gamma"])

    def test_an_acked_notice_is_not_printed_again_and_the_other_project_keeps_its_copy(self):
        self.say("read me")
        notice_id = json.loads((self.root / "alpha" / "notices.jsonl").read_text())["id"]
        with contextlib.redirect_stdout(io.StringIO()):
            owner_dash.ack(Namespace(project="alpha", kind="notice", name=notice_id))
        self.assertNotIn("read me", self.heard("alpha"))
        self.assertIn("read me", self.heard("beta"))

    def test_a_notice_is_not_an_approval_so_it_wakes_no_session(self):
        self.say("read me")
        self.assertEqual(owner_dash.inbox_lines("alpha"), [])

    def test_acking_an_approval_still_works(self):
        (self.root / "alpha" / "inbox.jsonl").write_text(json.dumps(APPROVAL) + "\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            owner_dash.ack(Namespace(project="alpha", kind="pr", name="7"))
        self.assertEqual(owner_dash.inbox_lines("alpha"), [])


class Wake(unittest.TestCase):
    def test_a_resume_that_cannot_start_is_reported_and_the_watcher_lives(self):
        root = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(owner_dash, "ROOT", root))
        self.enterContext(mock.patch.object(owner_dash, "notify"))
        self.enterContext(mock.patch.object(owner_dash, "WAKE_AFTER", 0))
        self.enterContext(mock.patch.object(owner_dash.subprocess, "Popen", side_effect=FileNotFoundError(2, "No such file", "omp")))
        base = root / "alpha"
        base.mkdir()
        (base / "inbox.jsonl").write_text(json.dumps(APPROVAL) + "\n", encoding="utf-8")
        session = root / "session.jsonl"
        session.touch()
        (base / "session.json").write_text(json.dumps({"file": str(session), "cwd": str(root), "runtime": "omp"}))
        out, woken = io.StringIO(), []
        with contextlib.redirect_stdout(out):
            owner_dash.wake("alpha", woken)
        self.assertEqual(woken, [])
        self.assertIn("could not be started", out.getvalue())
        self.assertIn("could not be started", json.loads((base / "wake.json").read_text())["what"])


if __name__ == "__main__":
    unittest.main()
