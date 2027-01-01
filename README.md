# dev-skills

Portable meta skills for evidence-first development across coding-agent runtimes.
This repository is the source of truth; project instructions supply product rules,
architecture contracts, priorities and production permissions.

| Skill | Purpose |
|---|---|
| [dev-philosophy](skills/dev-philosophy/SKILL.md) | The owner's ten engineering principles, each with its reason and the skill that enforces it; read before designing, briefing or adding a rule. |
| [guardrails](skills/guardrails/SKILL.md) | What an agent never does on the owner's machine or network without the owner's yes, what it does when the machine refuses something, and the stop block every worker brief carries. |
| [tracker](skills/tracker/SKILL.md) | Named ownership, bounded async orchestration, compact context, independent review, dependency/CI gates and authorized mechanical execution. |
| [review-pr](skills/review-pr/SKILL.md) | Seven review questions, helper ownership, actual consumer proof, mutations/near misses, historical comparisons and exact-head verdicts. |
| [issue-queue](skills/issue-queue/SKILL.md) | Current-main backlog reconciliation, next-action sequencing and executed proof before issue closure. |
| [pr-walkthrough](skills/pr-walkthrough/SKILL.md) | Owner-facing walkthrough of one PR at its current head: plain language, an ASCII flow diagram, code places, a worked example, proof, whether each test earns its place, and an antipattern check that stops on the first finding. Per-project adapters live in `skills/pr-walkthrough/projects/`. |
| [pr-matrix](skills/pr-matrix/SKILL.md) | Ranks the PRs ready to merge so the owner approves the best ones first. |
| [excel-queue](skills/excel-queue/SKILL.md) | One Excel automation at a time on the shared Windows desktop, in arrival order: wrap any Excel-COM job in its `run`; `status` shows who is using Excel. |

## Use

Clone once and link the skill directories, rather than copy their instructions.
Read only the invoked skill and necessary supporting references. The tracker
[runtime adapters](skills/tracker/runtime-adapters.md) are separate from its core
policy so CLI-specific details do not enter every task's context.

```sh
git clone https://github.com/tmooreas/dev-skills.git
cd dev-skills
mkdir -p "$HOME/.agents/skills"
for skill in dev-philosophy guardrails tracker review-pr issue-queue pr-walkthrough pr-matrix excel-queue; do
  target="$HOME/.agents/skills/$skill"
  if [ -e "$target" ] || [ -L "$target" ]; then
    printf 'Already exists; reconcile before linking: %s\n' "$target" >&2
    exit 1
  fi
  ln -s "$PWD/skills/$skill" "$target"
done
```

`.agents/skills` is omp's native provider-neutral discovery path. For Claude,
use `$HOME/.claude/skills` instead. Do not run both recipes blindly: review any
existing installation before moving/replacing it. Runtime skill roots and command
spelling can differ; omp uses `/skill:tracker`, `/skill:review-pr` and
`/skill:issue-queue`, while Claude uses `/tracker`, `/review-pr` and `/issue-queue`.
If automatic discovery is disabled, explicitly read the desired `SKILL.md`.
Keep the skills together so their sibling references resolve.

Owner approval, reviewer PASS, current-head CI, merge and deployment remain
separate permissions. Invoking a skill grants none of them implicitly. Cheaper
mechanical execution is bounded to a verified allowlist, not conflict resolution
or correctness review. No orchestrator launcher or model dependency is
introduced by this repository; the one service is the optional owner dashboard below, with its approval watcher.

## Owner dashboard

`bin/owner-dash serve` serves posted PR walkthroughs, reviews, proposals, reports and the PR matrix at
`http://localhost:8765`; `bin/owner-dash put walkthrough N -`, `put review N file`,
`put brief <name> file`, `put report <name> file` and `put matrix -` post them, and `show` prints one back. The
Briefs and Walkthroughs lists mark each entry approved, approved an older version, or not approved. Reports
(eval scorecards, comparisons) have no approval. A posted walkthrough stores the
PR's diff (`--base <branch>` for stacked PRs), shows each hunk beside the sentence that
names it, serves `--attach` files for download, and fails until every changed line is
placed and every touched name is named; `check N` re-runs that at the current head.
It creates its own venv (`tools/owner-dash/requirements.txt`) under `~/.cache/owner-dash/` on first run and stores
posts under `~/.local/share/owner-dash/<project>/`.
Each walkthrough and brief page has an Approve button (and Withdraw once approved). A
click appends to `<project>/approvals.jsonl`, pinned to the walkthrough's diffed head or
the brief's text; a new head or an edited brief shows the old approval as earlier and
offers a fresh one. The click updates the page in place through the vendored
`tools/owner-dash/static/htmx.min.js` (htmx 2.0.11, served locally): it shows the new state at once,
and puts the old one back with the server's reason if the click is refused. Without JavaScript the
form posts and reloads. `owner-dash approvals` prints each latest decision and whether it is
still current; `owner-dash record approve pr|proposal <N|name>` records one given in chat, so
the page shows it. Approving a PR keeps the diff that was approved, in `<project>/approved/`.
`owner-dash merge N` merges a PR or refuses it by name: UNAPPROVED, CHANGED (lines the owner did not see),
CHECKS, CONFLICT, STACKED, CLOSED or GITHUB (a call to GitHub failed). An approval carries over a rebase when
every changed line, file by file and in order, was in the approved diff. `--check` checks without merging.
`owner-dash merges` lists PRs merged without it.
The matrix page asks the server every 10 s, only while the tab is visible, whether the matrix, a
walkthrough, an approval or the set of open PRs changed (a 204 when nothing did), and redraws in place,
keeping open sections and the scroll; it waits while an approval is being saved. Rows new to this browser
or at a new head, and walkthroughs newly ready to approve, are marked until hovered, clicked or on screen
for 4 s; what was seen is kept in the browser's localStorage per PR and head.
`bin/owner-dash install --port <port>` runs the dashboard (`serve`) and the approval watcher (`watch`) as systemd
user services that start at boot and restart on failure (WSL needs `systemd=true` in `/etc/wsl.conf`; `install` turns
linger on itself, no sudo where polkit allows it, and works from a shell with no user bus), and installs an omp hook in `~/.omp/agent/hooks/pre/`. The watcher copies each new dashboard
approval into `<project>/inbox.jsonl`. `owner-dash turn` prints one line per thing the orchestrator must act on
first, a service down or an inbox approval, and nothing when all is well; the hook runs it before every main-session
prompt and every minute, and starts a turn when something appears; outside a project's checkout a session is told of
the projects it posts to (the last `put` came from it or one of its subagents), never another session's.
The hook passes its session file, which leaves a heartbeat and makes that session the one the watcher
wakes: an approval waiting over 3 minutes while that session has no heartbeat resumes it headless
(`omp --resume <file> -p`, 90-minute cap) with the approvals as its prompt, at most every 30 minutes until all are
acked, and shows the owner a Windows toast; with no known session, the toast alone says to start one.
The watcher also shows one Windows toast when PRs become ready to approve (a matrix table row with a posted walkthrough
and no approval): grouped, each head once, at most every 15 minutes, and held while `owner-presence` says the owner is away.
`owner-dash ack pr|proposal <N|name>` clears an inbox approval once acted on.

It also shows a toast when C: falls below 50 GB free, again below 20 and below 5 (held while the owner is away), with what compacting WSL's disk file would
give back (deleting files inside WSL does not shrink that file). **Disk** (`/<project>/disk`) shows the same numbers and every
`~/scratch` item on the machine with nothing changed inside for 14 days, biggest first, measured once a day by the watcher.
It deletes nothing; the owner tells a session what can go.

Numbered sections of a posted page (`**3. Title**` or `## 3. Title`) fold under their title. They start open, and the browser
remembers which ones the owner closed.

**Brief** (`/<project>/brief`) shows what the owner asked the project's sessions in the last two weeks with every answer in
full, by session, latest answer first. A session belongs to the project named by the folder it started in, else by the folder
it worked in most; `/brief` has those that belong to none. Each question folds to its number, the time of its latest answer and
the answer's first line. Messages from other agents, skill text and program-started sessions are left out. It is read from
the transcripts Claude Code and omp write for the user the dashboard runs as, so nothing has to be posted and no hook is needed.

`owner-dash notice "<line>"` leaves one line for the session of every project (`--to <project>` for one): `turn` prints
it until that session runs `owner-dash ack notice <id>`. It is for telling running sessions that a skill or tool changed
under them. A notice is kept apart from the approvals inbox, so it never wakes or resumes a session.

## Owner presence

`bin/owner-presence` prints whether the owner is at the keyboard, as one line of JSON: `{"state": "active",
"idle_seconds": 12}`, `{"state": "idle", "idle_seconds": 1840}` or `{"state": "unknown", "reason": "..."}`. It asks
Windows for the time since the last keyboard or mouse input (`GetLastInputInfo`, through `powershell.exe` from WSL)
and reads or stores nothing else; `--idle-after SECONDS` moves the line from the default 900 (15 minutes). The tracker skill
("Owner approvals") says what an orchestrator does with each state. Tests: `python3 tools/tests/test_owner_presence.py`.

## Agent sessions

`bin/agent-sessions` reopens the agent sessions that were open when the machine went down. `record` writes the
interactive Claude Code and omp sessions open now to this boot's file under `~/.local/state/agent-sessions/`.
`restore` opens one WSL window per session in the newest file from an earlier boot, in the session's folder,
running `claude --resume <id>` or `omp --restore <file>`; it skips a session that is open again, and
`restore --dry-run` prints the command and changes nothing. `install` enables a systemd user timer that runs
`record` every minute and writes `agent-sessions.cmd` to the Windows Startup folder, which runs `restore` at logon, up to five times until it
succeeds, and appends what each attempt printed to `%LOCALAPPDATA%\agent-sessions-restore.log`.
Both are lasting changes to the machine, so the owner says yes before `install` runs (guardrails). To remove them:
`systemctl --user disable --now agent-sessions-record.timer` and delete the Startup file.

Not reopened: headless runs (`-p`), background commands, and a session closed more than a minute before the restart.
omp goes on with the turn that was interrupted; a Claude Code session comes back waiting for the next message. A Claude
Code session is read from Claude Code's own per-process record (`~/.claude/sessions/<pid>.json`), which is not a
documented format: a record the tool cannot read is named on stderr and left out.
Tests: `python3 tools/tests/test_agent_sessions.py`.

## Inventory

`bin/inventory` lists every function, class and constant a Python repository already has, with file and line, so an
agent can look for an existing owner before writing a new one. Run it from inside any repository:
`--grep <word>` keeps entries whose name or first docstring line contains the word, `--repeats` lists top-level names
defined in more than one file, and paths narrow it to folders or files. It reads the files git tracks or would
track and parses them with `ast`; nothing is imported. The tracker skill ("Context discipline") holds the reuse step
every implementer brief carries, and review-pr section 1 the reviewer's side. A project with its own inventory
command keeps using it. Tests: `python3 tools/tests/test_inventory.py`.

## Check

`bin/check` runs every test file in the repository and the tracker's mutation harness. It prints one line per step
and exits 0 only when all pass. Agents run it before a merge; nothing runs it automatically.

## Tracker collector and local verification

The bundled stdlib Python collector is read-only toward GitHub and watched source:

```sh
python3 skills/tracker/scripts/tracker.py --help
python3 skills/tracker/scripts/tracker.py --checkout /path/to/watched/repo pr 123
python3 skills/tracker/tests/test_tracker.py
python3 skills/tracker/tests/mutants.py
```

The collector's session/signature adapters and local storage are still
Claude-specific; it does not discover omp jobs or implement all orchestration
states. The policy is runtime-agnostic, not a claim that this legacy collector
was rewritten. Its behavioral tests use temporary git fixtures and need no
EarningsPulse checkout, GitHub credentials or model calls. The mutation harness
removes its own temporary generated source.

The Excel queue's tests are stdlib unittest; sessions are threads on a temporary queue
folder, with no Excel and no Windows process:

```sh
python3 skills/excel-queue/tests/test_excel_queue.py
```

Verify skill edits with the installed runtime's loader/prompt builder and CLI
help without paying for a model call. A loading skill is not automated enforcement
of its prose rules; runtime permission controls, project CI and merge hooks remain
separate. Respect project resource limits and explicit cost/telemetry deferrals.

`python3 tools/ccount.py BASE HEAD`, run inside the watched repository, prints the `#`
comment lines and docstring lines of each changed `.py` file at BASE and at HEAD, then
`TOTAL comments a -> b  docstring lines c -> d  net N`. Projects with a comment rule
(e.g. DPA: net < 0 per PR) read the net.

## Origins and maintenance

Initial publication, 2026-10-05:
- Tracker: the canonical Claude-side skill plus this session's provider-neutral
  CLI orchestration, context discipline, independent delta audits and mechanical
  executor policy.
- Review-pr: EarningsPulse's latest helper-to-owner review drill, including the
  changes independently reviewed in PR #1371.
- Issue-queue: EarningsPulse's current-main triage and strong closure-proof rules.

Added 2026-10-08:
- Pr-walkthrough: the Datapack Agent walkthrough, plus an ASCII flow diagram in every
  walkthrough, a "Structure dropped, then re-parsed" antipattern, a section asking
  whether each test proves the wanted behaviour, adds anything or codifies a bug, and
  project adapters. `projects/early-stage-returns.md` is the first adapter. An adapter
  holds one repository's commands, proof sources, safety limits and extra antipatterns.
  It adds to the portable skill and never forks it: change the shared method in
  `SKILL.md` and project specifics in the adapter.

Added 2026-11-09, from orchestrating Datapack Agent (owner: "update the dev skills repo
with our new stuff"):
- Tracker: the worklist; routing work by kind (cheaper model for fixed-spec mechanical
  work, strongest for design, another model family for review); shared-machine memory
  discipline; owner approvals at one head with range-diff carry-over; the ordered merge
  gate with the local suite contract; implementer pre-push checks; which findings
  become fixes; talking to the owner.
- Pr-walkthrough: LibreOffice render rules. Pr-matrix: decision, parked, in-progress and
  merged-today sections. `tools/ccount.py` counts comment and docstring lines.

The shared versions retain those methods but resolve repository-specific commands,
paths, issue IDs, numeric limits and production policies from the target project.
They do not export tracker state, transcripts, credentials or cached dependencies.
Existing project installations are not overwritten by publication. Update this
repository first and deliberately reconcile any local specialization; do not
maintain another independent orchestration policy in a launch prompt.

## Keeping installs current

Every skill starts by running `bin/skills-sync`, which fast-forwards this checkout to its
upstream. It takes a lock so parallel sessions don't collide, never merges, rebases,
stashes or discards, refuses when there are uncommitted edits or local commits, and
always exits 0 with one status line. Before that line it asks agents to file an issue here for
anything in these skills or commands that is wrong, unclear or in their way (owner 2026-12-29). Running sessions keep the text they already read;
the next invocation reads the new version. New skills appear only in sessions started
after the pull.
