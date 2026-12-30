"""Tests for the ready-to-approve toast: which PRs it names, and when it stays quiet. Windows, GitHub and the clock are
stood in for; the matrix, walkthroughs, approvals and the memory of what was told are real files."""
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "owner-dash"))
import owner_dash  # noqa: E402


class Ready(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.said, self.idle, self.now, self.state = pathlib.Path(tmp.name), [], False, 1000.0, {}
        self.open = {"7", "8", "9"}
        for name, stand_in in (("ROOT", self.root), ("notify", self.said.append), ("owner_idle", lambda: self.idle),
                               ("open_prs", lambda base: self.open)):
            patch = mock.patch.object(owner_dash, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        clock = mock.patch.object(owner_dash.time, "time", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.post("alpha", 7)
        self.post("alpha", 8)

    def post(self, project, n, head="a" * 40, row=True):
        base = self.root / project
        (base / "walkthroughs").mkdir(parents=True, exist_ok=True)
        (base / "walkthroughs" / f"pr{n}.md").write_text("text")
        (base / "walkthroughs" / f"pr{n}.diff").write_text(f"# head {head} base main\n")
        if row:
            with (base / "matrix.md").open("a") as out:
                out.write(f"| 1 | [#{n}](x) | what |\n")

    def after(self, seconds=10):
        self.now += seconds
        self.said.clear()
        owner_dash.announce(self.state)
        return list(self.said)

    def test_ready_prs_are_told_together_and_once(self):
        self.post("beta", 9)
        self.assertEqual(self.after(), ["Ready to approve: alpha #7, #8; beta #9"])
        self.assertEqual(self.after(5000), [])
        self.state = {}  # the watcher restarted
        self.assertEqual(self.after(), [])

    def test_a_new_head_is_told_again_but_not_within_fifteen_minutes(self):
        self.after()
        self.post("alpha", 7, "b" * 40, row=False)
        self.assertEqual(self.after(800), [])
        self.assertEqual(self.after(200), ["Ready to approve: alpha #7"])

    def test_nothing_is_lost_while_the_owner_is_away(self):
        self.idle = True
        self.assertEqual(self.after(), [])
        self.idle = False
        self.assertEqual(self.after(60), ["Ready to approve: alpha #7, #8"])

    def test_only_open_unapproved_prs_in_the_table(self):
        owner_dash.record("alpha", "pr", "7", "a" * 40, "approve", "dashboard")
        self.open = {"7", "9"}
        self.post("alpha", 9, row=False)
        self.assertEqual(self.after(), [])


if __name__ == "__main__":
    unittest.main()
