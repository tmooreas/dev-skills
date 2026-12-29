"""The merge gate as code: merge a PR, or refuse it by name.

A refusal is one of CLOSED, STACKED, UNAPPROVED, CHANGED, CHECKS, CONFLICT, GITHUB."""
import json
import re
import subprocess
import time


class Refused(Exception):
    """str() is '<NAME>: <what is wrong>'."""


def gh(*args):
    out = subprocess.run(["gh", *args], capture_output=True, text=True)
    if out.returncode:
        raise Refused(f"GITHUB: gh {' '.join(args[:3])}: {out.stderr.strip()}")
    return out.stdout


def changed_lines(diff):
    """{file header: its changed lines, in order}. Line numbers and the unchanged lines around a change are left out,
    since main moving under a PR alters them, and so are blank ones. A binary file has no lines, so its index line (content hash) is kept."""
    found = {}
    for part in re.split(r"(?m)^(?=diff --git )", diff)[1:]:
        lines = part.splitlines()
        binary = any(line.startswith(("Binary files ", "GIT binary patch")) for line in lines)
        found[lines[0]] = [line for line in lines[1:] if line not in ("", "+", "-") and not line.startswith((" ", "@@", "\\"))
                           and (binary or not line.startswith("index "))]
    return found


def within(approved, now):
    """Whether every changed line of `now` is in `approved`, file by file and in the same order (added and removed lines
    each in their own order, since git interleaves the two differently once the lines around them move). True after a
    rebase that left the PR's change alone or only dropped lines from it."""
    before = changed_lines(approved)
    for name, lines in changed_lines(now).items():
        if name not in before:
            return False
        for added in (True, False):
            rest = iter([line for line in before[name] if line.startswith("+") == added])
            if not all(line in rest for line in lines if line.startswith("+") == added):
                return False
    return True


def failing(rollup):
    """The checks that are not green, by name: the latest run of each, since a rerun leaves the old one listed."""
    latest = {}
    for c in sorted(rollup, key=lambda c: c.get("startedAt") or ""):
        name = c.get("name") or c.get("context")
        latest[c.get("workflowName"), name] = (name, c.get("conclusion") or c.get("state") or c.get("status"))
    return sorted(f"{name} {result.lower()}" for name, result in latest.values()
                  if result not in ("SUCCESS", "SKIPPED", "NEUTRAL"))


def passed(repo, number, decision, approved_diff):
    """The head sha that may merge, and whether it is a draft; Refused at the first check that fails."""
    view = lambda: json.loads(gh("pr", "view", number, "-R", repo, "--json",
                                 "state,isDraft,headRefOid,baseRefName,mergeable,statusCheckRollup"))
    pr = view()
    head, base = pr["headRefOid"], pr["baseRefName"]
    if pr["state"] != "OPEN":
        raise Refused(f"CLOSED: #{number} is {pr['state'].lower()}")
    main = gh("api", f"repos/{repo}", "--jq", ".default_branch").strip()
    if base != main:
        raise Refused(f"STACKED: #{number} targets {base}, not {main}; retarget it once that branch is merged")
    if not decision or decision["action"] != "approve":
        raise Refused(f"UNAPPROVED: the owner has not approved #{number}")
    if approved_diff is None:
        raise Refused(f"UNAPPROVED: the diff approved at {decision['version'][:8]} was not kept; ask again")
    now = gh("api", f"repos/{repo}/compare/{base}...{head}", "-H", "Accept: application/vnd.github.diff")
    if not within(approved_diff, now):
        raise Refused(f"CHANGED: {head[:8]} has changes the owner did not see at {decision['version'][:8]}")
    bad = failing(pr["statusCheckRollup"])
    if bad or not pr["statusCheckRollup"]:
        raise Refused(f"CHECKS: {', '.join(bad) or 'GitHub shows none for this head'}")
    for _ in range(5):
        if pr["mergeable"] != "UNKNOWN":
            break
        time.sleep(3)  # GitHub works this out only once asked
        pr = view()
        if pr["headRefOid"] != head:
            raise Refused(f"CHANGED: the head moved to {pr['headRefOid'][:8]} while it was being checked")
    if pr["mergeable"] != "MERGEABLE":
        raise Refused(f"CONFLICT: GitHub says {pr['mergeable'].lower()} against {main}")
    return head, pr["isDraft"]


def merge(repo, number, head, draft):
    """Merge exactly `head`; GitHub refuses if the PR has moved since it was checked."""
    if draft:
        gh("pr", "ready", number, "-R", repo)
    gh("api", "-X", "PUT", f"repos/{repo}/pulls/{number}/merge", "-f", f"sha={head}", "-f", "merge_method=merge")


def skipped(repo, rows):
    """Merged PRs, since the first row, whose final head never passed the gate."""
    heads = {(r["pr"], r["head"]) for r in rows}
    merged = json.loads(gh("pr", "list", "-R", repo, "--state", "merged", "--limit", "1000", "--search",
                           f"merged:>={rows[0]['at']}", "--json", "number,headRefOid,mergedAt"))
    return [f"#{p['number']} at {p['headRefOid'][:8]}, merged {p['mergedAt']}" for p in merged
            if (str(p["number"]), p["headRefOid"]) not in heads]
