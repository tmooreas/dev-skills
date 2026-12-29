"""Tests for `owner-dash merge`: the real command over a stand-in `gh`, so every refusal and the merge itself are driven
end to end without GitHub."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "owner-dash" / "owner_dash.py"
SEEN, MOVED = "a" * 40, "b" * 40
GH = """#!/usr/bin/env python3
import json, pathlib, sys
here, args = pathlib.Path(__file__).parent, sys.argv[1:]
with (here / "calls").open("a") as out:
    out.write(" ".join(args) + "\\n")
s = json.loads((here / "state.json").read_text())
if args[:2] == ["pr", "view"]:
    print(json.dumps(s["pr"]))
elif args[:2] == ["pr", "list"]:
    print(json.dumps(s["merged"]))
elif "/compare/" in args[1]:
    print(s["diff"])
elif "--jq" in args:
    print("main")
"""


def diff(*lines, name="rows.py", at="@@ -1,3 +1,3 @@", around=" first = 1"):
    return "\n".join([f"diff --git a/{name} b/{name}", "index 1111111..2222222 100644", f"--- a/{name}", f"+++ b/{name}",
                      at, around, *lines, ""])


def check(conclusion, started="2026-12-29T10:00:00Z", status="COMPLETED"):
    return {"__typename": "CheckRun", "name": "test", "workflowName": "CI", "status": status, "conclusion": conclusion,
            "startedAt": started}


CHANGE = diff("-old = 1", "+new = 2", "+more = 3")


class Merge(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bin, self.base = pathlib.Path(tmp.name) / "bin", pathlib.Path(tmp.name) / "dash" / "p"
        self.bin.mkdir()
        (self.base / "walkthroughs").mkdir(parents=True)
        (self.bin / "gh").write_text(GH)
        (self.bin / "gh").chmod(0o755)
        (self.base / "repo.txt").write_text("o/r")
        self.state = {"pr": {"state": "OPEN", "isDraft": False, "headRefOid": SEEN, "baseRefName": "main",
                             "mergeable": "MERGEABLE", "statusCheckRollup": [check("SUCCESS")]},
                      "diff": CHANGE, "merged": []}
        self.post(SEEN, CHANGE)

    def post(self, head, text):
        (self.base / "walkthroughs" / "pr7.md").write_text("walkthrough")
        (self.base / "walkthroughs" / "pr7.diff").write_text(f"# head {head} base main\n{text}")

    def dash(self, *args):
        (self.bin / "state.json").write_text(json.dumps(self.state))
        env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "OWNER_DASH_DIR": str(self.base.parent)}
        out = subprocess.run([sys.executable, str(TOOL), "--project", "p", *args], capture_output=True, text=True, env=env)
        return out.returncode, out.stdout + out.stderr

    def approve(self):
        self.assertEqual(self.dash("record", "approve", "pr", "7")[0], 0)

    def puts(self):
        return [c for c in (self.bin / "calls").read_text().splitlines() if "PUT" in c]

    def refused(self, name):
        code, said = self.dash("merge", "7")
        self.assertEqual((code, said.split(":")[0], self.puts()), (1, f"REFUSED {name}", []), said)

    def test_an_approved_green_pr_merges_at_its_exact_head(self):
        self.approve()
        code, said = self.dash("merge", "7")
        self.assertEqual((code, said), (0, f"MERGED #7 at {SEEN}\n"))
        self.assertEqual(self.puts(), [f"api -X PUT repos/o/r/pulls/7/merge -f sha={SEEN} -f merge_method=merge"])

    def test_check_never_merges(self):
        self.approve()
        self.assertEqual(self.dash("merge", "7", "--check"), (0, f"OK to merge #7 at {SEEN}\n"))
        self.assertEqual(self.puts(), [])

    def test_no_approval_or_a_withdrawn_one(self):
        self.refused("UNAPPROVED")
        self.approve()
        self.dash("record", "withdraw", "pr", "7")
        self.refused("UNAPPROVED")

    def test_an_approval_carries_over_a_rebase_that_kept_or_only_dropped_the_prs_lines(self):
        self.approve()
        self.state["pr"]["headRefOid"] = MOVED
        for lines in (("-old = 1", "+new = 2", "+more = 3"), ("-old = 1", "+new = 2")):
            self.state["diff"] = diff(*lines, at="@@ -40,3 +52,3 @@", around=" someone_elses = 1")
            self.assertEqual(self.dash("merge", "7", "--check")[0], 0)

    def test_git_interleaving_the_same_lines_differently_is_not_a_change(self):
        self.approve()
        self.state["diff"] = diff("+new = 2", "+", "-old = 1", "+more = 3")
        self.assertEqual(self.dash("merge", "7", "--check")[0], 0)

    def test_the_approved_diff_outlives_a_new_walkthrough(self):
        self.approve()
        self.post(MOVED, CHANGE + diff("+unseen = 1", name="other.py"))
        self.state["pr"]["headRefOid"] = MOVED
        self.assertEqual(self.dash("merge", "7", "--check")[0], 0)
        self.state["diff"] = CHANGE + diff("+unseen = 1", name="other.py")
        self.refused("CHANGED")

    def test_lines_the_owner_did_not_see(self):
        self.approve()
        for text in (diff("-old = 1", "+new = 2", "+more = 4"), diff("-old = 1", "+more = 3", "+new = 2")):
            self.state["diff"] = text
            self.refused("CHANGED")

    def test_a_binary_file_with_other_content(self):
        binary = "diff --git a/t.xlsx b/t.xlsx\nindex 1111111..{} 100644\nBinary files a/t.xlsx and b/t.xlsx differ\n"
        self.post(SEEN, binary.format("2222222"))
        self.approve()
        self.state["diff"] = binary.format("3333333")
        self.refused("CHANGED")

    def test_a_pr_on_another_branch(self):
        self.approve()
        self.state["pr"]["baseRefName"] = "parent"
        self.refused("STACKED")

    def test_checks_red_pending_or_absent(self):
        self.approve()
        for checks in ([check("FAILURE")], [check("", status="IN_PROGRESS")], [],
                       [check("FAILURE", "2026-12-29T11:00:00Z"), check("SUCCESS")]):
            self.state["pr"]["statusCheckRollup"] = checks
            self.refused("CHECKS")

    def test_a_rerun_that_passed_replaces_the_run_that_failed(self):
        self.approve()
        self.state["pr"]["statusCheckRollup"] = [check("SUCCESS", "2026-12-29T11:00:00Z"), check("CANCELLED")]
        self.assertEqual(self.dash("merge", "7", "--check")[0], 0)

    def test_a_conflict_and_a_closed_pr(self):
        self.approve()
        self.state["pr"]["mergeable"] = "CONFLICTING"
        self.refused("CONFLICT")
        self.state["pr"]["state"] = "MERGED"
        self.refused("CLOSED")

    def test_merges_lists_only_what_skipped_the_gate(self):
        self.approve()
        self.dash("merge", "7")
        self.state["merged"] = [{"number": 7, "headRefOid": SEEN, "mergedAt": "t"},
                                {"number": 8, "headRefOid": MOVED, "mergedAt": "t"}]
        self.assertEqual(self.dash("merges"), (0, f"#8 at {MOVED[:8]}, merged t\n"))


if __name__ == "__main__":
    unittest.main()
