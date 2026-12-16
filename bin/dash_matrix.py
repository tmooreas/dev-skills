#!/usr/bin/env python3
"""Owner-dash matrix and re-look helpers.

CLI: dash_matrix.py put [PROJECT]   put rows in merge order (GitHub stacks first, then score), renumber, post
     dash_matrix.py relook N SECTION0_FILE BASE [PROJECT]
Import: from dash_matrix import Matrix, relook
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

OWNER_DASH = str(Path.home() / "dev-skills/bin/owner-dash")
ROW = re.compile(r"\| \d+ \| \[#")
SCORE = re.compile(r"\| ([\d.]+) \([^|]*\) \|\s*$")
BOTTOM = "at the bottom (your call)"


def root(project):
    return Path(os.environ.get("OWNER_DASH_DIR", Path.home() / ".local/share/owner-dash")) / project


def repo(project):
    return (root(project) / "repo.txt").read_text().strip()


class Matrix:
    def __init__(self, project="datapack-agent"):
        self.project, self.path = project, root(project) / "matrix.md"
        self.lines = self.path.read_text().split("\n")

    def link(self, n):
        return f"[#{n}](https://github.com/{repo(self.project)}/pull/{n}/changes)"

    def rows(self):
        return [k for k, line in enumerate(self.lines) if ROW.match(line)]

    def pr(self, k):
        return re.search(r"\[#(\d+)\]", self.lines[k]).group(1)

    def drop(self, *numbers):
        keep = {str(n) for n in numbers}
        self.lines = [line for k, line in enumerate(self.lines) if not (ROW.match(line) and self.pr_of(line) in keep)]

    @staticmethod
    def pr_of(line):
        return re.search(r"\[#(\d+)\]", line).group(1)

    def renumber(self):
        for i, k in enumerate(self.rows(), 1):
            self.lines[k] = re.sub(r"^\| \d+ \|", f"| {i} |", self.lines[k])

    def stacks(self):
        """{PR: the open PR it is stacked on}, from GitHub: a PR whose base branch is another open PR's head."""
        out = subprocess.run(["gh", "pr", "list", "-R", repo(self.project), "--state", "open", "--limit", "300",
                              "--json", "number,headRefName,baseRefName"], capture_output=True, text=True, timeout=60)
        if out.returncode:
            raise RuntimeError(f"dash_matrix: could not read open PRs from GitHub: {out.stderr.strip()}")
        prs = json.loads(out.stdout)
        head = {p["headRefName"]: str(p["number"]) for p in prs}
        return {str(p["number"]): head[p["baseRefName"]] for p in prs if p["baseRefName"] in head}

    def order(self, after=None):
        """Merge order: a PR never sits above one it waits on (its GitHub stack base, or `after`, {PR: PR} for a
        declared order or a conflict fixed in the later PR); among PRs free to go, unscored rows first, then higher
        score, with the owner's bottom rows last."""
        waits = {**self.stacks(), **{str(k): str(v) for k, v in (after or {}).items()}}
        rows = self.rows()
        pending = [self.lines[k] for k in rows]
        here = {self.pr_of(line) for line in pending}
        score = lambda line: float(m.group(1)) if (m := SCORE.search(line)) else 0.0
        rank = lambda line: (bool(SCORE.search(line)), BOTTOM in line, -score(line))
        placed, ordered = set(), []
        while pending:
            free = [line for line in pending if waits.get(self.pr_of(line)) not in here - placed]
            if not free:
                raise RuntimeError(f"dash_matrix: PRs wait on each other in a loop: {[self.pr_of(x) for x in pending]}")
            line = min(free, key=rank)
            pending.remove(line)
            placed.add(self.pr_of(line))
            ordered.append(line)
        for k, line in zip(rows, ordered):
            self.lines[k] = line

    def put(self, after=None):
        self.order(after)
        self.renumber()
        body = [line for line in self.lines if not line.startswith("*Posted")]
        self.path.write_text("\n".join(body))
        out = subprocess.run([OWNER_DASH, "--project", self.project, "put", "matrix", str(self.path)],
                             capture_output=True, text=True, timeout=60)
        self.lines = self.path.read_text().split("\n")
        return "" if out.returncode == 0 else out.stderr or out.stdout


def relook(number, section0, base, project="datapack-agent"):
    """Prepend section 0 to the posted walkthrough and re-post it with its attachments."""
    folder = root(project) / "walkthroughs"
    old = (folder / f"pr{number}.md").read_text().split("\n")
    old = old[1:] if old and old[0].startswith("*Posted") else old
    draft = Path(f"/tmp/relook{number}.md")
    draft.write_text(section0.rstrip() + "\n\n" + "\n".join(old))
    attach = sorted((folder / f"pr{number}.files").glob("*")) if (folder / f"pr{number}.files").is_dir() else []
    cmd = [OWNER_DASH, "--project", project, "--base", base, "put", "walkthrough", str(number), str(draft)]
    for f in attach:
        cmd += ["--attach", str(f)]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    return out.returncode, out.stdout + out.stderr


if __name__ == "__main__":
    command = sys.argv[1:2]
    if command == ["put"]:
        print(Matrix(*sys.argv[2:3]).put() or "posted")
    elif command == ["relook"] and len(sys.argv) >= 5:
        print(relook(sys.argv[2], Path(sys.argv[3]).read_text(), sys.argv[4], *sys.argv[5:6]))
    else:
        sys.exit(__doc__)
