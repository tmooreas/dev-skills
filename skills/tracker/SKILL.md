---
name: tracker
description: Track and, when authorized, orchestrate repository work across any coding-agent runtime. Maintain named ownership, bounded implementer/reviewer jobs, current-head evidence and CI, dependency order, and the owner's PASS-only review queue. Use for tracker, sweep, status, claim checking, critical path, agent dispatch, review coordination, or authorized merge coordination.
---

# Tracker

**Fresh skills.** Before running this skill, and before launching any worker that
loads skills, run `"$(git -C <this dir> rev-parse --show-toplevel)/bin/skills-sync"`.
It only fast-forwards (never merges, stashes or discards), takes a lock so parallel
sessions don't collide, and prints one line; if it did not update, say so and keep the
current version. Pulling is safe for running workers (each read its skills when it
started); a worker launched afterwards gets the new text.

## Source of truth and authority

This skill is the canonical orchestration policy, independent of provider,
model, messaging tool or CLI. Runtime mechanics live in
[runtime-adapters.md](runtime-adapters.md); adapters must not weaken these gates.
Project instructions own product contracts, review standards and production
safety. Follow higher-priority instructions and the owner's latest explicit
scope, priorities and deferrals; report conflicts, never silently override them.

**Default: observe, do not mutate.** A status/sweep request permits fact gathering,
read-only Git/GitHub inspection, authorized fetches, and local tracker records.
It does not authorize code changes, PR writes, paid extraction, merge or deploy.
An explicit orchestration request permits bounded dispatch and routine handoffs
within its scope; publication permissions must be stated separately.
A skill invocation is not approval of any PR or a production action.

- Owner approval, independent reviewer PASS, exact-head CI, merge readiness and
  deployment permission are separate facts. Never infer one from another.
- Relay approval only for the named PR and covered head. Quote the exact owner
  words, timestamp, source session and transcript entry/path; identify queued
  human messages as queued. A receiver verifies the actual user-authored entry,
  not a pasted quote, keyword hit, tool result or another agent's assertion.
- No authorization to bypass hooks, signatures, required reviews or CI. No
  destructive git cleanup, shared-index manipulation, production writes or
  deployment without the applicable explicit permission.
- One irreversible action per tool call. Approval of a stack tip does not
  approve its dependencies; merge is not deploy.

## Scope and worklist

1. Record every requested PR/task separately, latest priority overrides,
   acceptance criteria, owner approvals and deferrals. Keep one **worklist** (owner
   2026-11-06): the owner's
   asks in arrival order, kept in the runtime's todo list and the ledger. Append each
   new ask; finish the current item or explicitly block it, then advance. A new message
   does not erase outstanding work; an explicit priority override takes effect. The
   owner sees it on the matrix page as "Your decisions" and "In progress" (pr-matrix).
2. Read the project's definition of done and plan of record when applicable.
   Dated measurements are history, not current review or deployment authority.
   A stage-only PR is not a finished customer feature.
3. Resolve shared prerequisites inline. Delegate only genuine independent work,
   not top-level planning, simple cleanup or already-known direct questions.
4. Functional/customer correctness, feature completeness and definition of done
   take priority over spend-number precision unless the owner directs otherwise.
   Explicitly deferred cost/accounting/telemetry work stays deferred; do not
   reintroduce its findings as functional blockers. Operational run bounds still
   apply. A real structural dependency on deferred work must be reported; propose
   a functional-only cutover or wait, never silently drop necessary functionality.
5. Task packets, implementations and reviews follow review-pr's red flags
   (`../review-pr/red-flags.md`). Two of them shape every packet: a greenfield project
   keeps no backward compatibility with its own past, and an adopted source (someone
   else's template, spec or reference implementation) is followed as written.

## Facts, ownership and ledger

Use live GitHub metadata, exact git refs, signed bodies/trailers, reviewed
comments and saved runtime results. Never invent ownership or repeat a claim
from memory. A title can change; retain stable session/job IDs and source paths.
Unsigned ownership stays unsigned; label transcript linkage as inference.

Maintain one local per-repository/task ledger with:
- task/PR, purpose, dependencies, implementer and independent reviewer identities;
- checkout/worktree and scratch folders, base and exact 40-hex head, model/runtime and role;
- requested permissions, bounds, active job handles and completion state;
- review verdict/head/source, evidence paths, commands/results, CI head and
  required-check outcomes, conflicts and outstanding proof;
- owner approval words/source/covered head, merge/deploy permission separately;
- deferred items, handoffs, delivery/acceptance/refusal, actual usage when reported.

Refresh the ledger on launch, completion, head change, handoff and before delivery.
Store UNKNOWN, NOT_REVIEWED, BLOCKED, PASS and USER_DEFERRED distinctly; a successful
process exit is not a PASS. Report every named PR even when no run was launched.

The existing `scripts/tracker.py` gathers structured facts, not verdict meanings.
Its CLI and Claude-specific storage/session limits are documented in the adapter.
Read actual review text before recording it; an author fix note or simulation
saying "pass" is not an independent verdict. `UNCLEAR` in the legacy script is
not PASS; its inability to store a local verdict does not make that verdict absent.
For non-comment reviews retain the signed/identified report and compare its head
with live metadata. Do not export unrelated/private payloads.

## Pairing, bounds and async execution

- One implementer and one independent reviewer per task/PR. An existing signed
  author supplies the implementer role for unchanged PRs: no paid no-op author.
  Keep the same reviewer model across rounds, in a fresh session each round that is given
  the earlier findings (owner 2026-12-23). A separately requested additional review
  is explicit, not an automatic extra model call. Independent means not the
  implementer and not the implementer's model family (owner 2026-12-23).
- **Route by kind of work** (owner 2026-10-23, 2026-11-09). The project adapter names one model per role:
  - **mechanical executor**, a cheaper model (e.g. Sonnet): work with a fixed spec and
    no design choice: syncs and merges from main, rebases with a stated conflict rule,
    test and CI reruns, golden rebakes to a stated spec, screenshots, walkthroughs of
    a reviewed head, relabels to wording the owner approved, PR body edits, worktree
    cleanup;
  - **implementer**, the strongest model (e.g. Opus): design, and fixes whose cause is
    still open;
  - **reviewer**, a model family other than the implementer's (e.g. GPT): every
    independent review.
  A mechanical task that meets a design choice or an unexplained failure stops and
  hands back to an implementer; it does not decide.
- The orchestrator scopes and integrates; it does not quietly become a second
  code implementer. Disclose any integration-only edit and include it in the
  independent final-head review.
- Reuse existing sessions when useful, not indefinitely growing history. Start a
  bounded CLI job when no suitable live session exists and dispatch is authorized.
- Default maximum **two simultaneous model jobs**, including implementers,
  reviewers, meta-auditors and mechanical executors. Tool-only/CI watchers do not
  count. No worker starts nested agents or model calls. Change bounds only with
  explicit task authority; where the owner lifts the count, dispatch by measured
  headroom ("Shared machine").
- Define role, input/read set, allowed writes, exact checkout/head, observable
  acceptance, wall-time limit, output path and stop behavior before launch.
  Pair runtime time limits with an outer process timeout where available.
- Every CLI worker brief says: never end your turn while any job of yours is
  still running; if the tool backgrounds a command, call wait until it completes.
  Every worker launch with a tool allowlist includes the runtime's wait tool (a
  worker without it exits "waiting" with nothing committed).
- Launch workers detached from the orchestrator (a terminal multiplexer window
  or a detached session), so an orchestrator restart does not kill them. Before
  saying a worker is running or dead, check its process by its session file and
  that file's last write, never a grep of process output; never resume a session
  that may still be live (two workers on one worktree corrupt it).
- Every brief that commits states the commit identity (author and committer);
  rebases never run under a different repo-local user.
- **Every brief whose worker can run commands carries the security stop rule** (owner
  2026-12-15): the block in guardrails section 4, word for word. Workers load no
  skills, so the brief is the only way the rule reaches them.
- **Every implementer brief carries the project's pre-push checks**, run before each
  push with their output in the result file (DPA: the `dpa-impl` agent's list). At
  least: one issue or feature per PR (review-pr), within the project's size limit; the
  project's comment rule, counted with `python3 tools/ccount.py <merge-base> HEAD`; a stacked
  branch rebased onto its base's current head, keeping both behaviours; deliberate
  stops as the project's typed refusal, with tests asserting its reason and facts, not
  message text; each boundary (zero, negative, blank, NaN, missing, partial period,
  explicit null vs omitted) run to its refusal or NA; each new test fails on the base
  commit, checks a value worked out independently, and kills a mutant of the decision
  it guards; review-pr's red flags (no parsers, no shims); the real smoke at the
  pushed head.
- **A change to a house default or to a question the product asks its user is proven
  against the project's corpus of real deals before the PR goes out** (owner
  2026-11-23, after esr #94 was reversed by #100). Its brief says: "re-run the
  deal-team files and show the before/after table". The table (each corpus file, the
  result at base and at head, and why each one moved) goes in the PR body, or on the
  owner dashboard as a report when the project's figures are confidential. The project
  adapter names the corpus and how to run it.
- **Every handoff brief is approved by the owner before launch** (owner
  2026-10-06). Show the brief itself: the owner's words it serves, the existing
  code it extends or replaces (file:line), the concrete design, what is out of
  scope, how it is checked, and a line **"Judgments in code:"** listing each place
  the code decides what data means and who should decide it instead ("none" only
  after checking). A BLOCKED review is reported and stops; the next brief waits.
- **Ask whether it should exist before building it** (owner 2026-12-31: 9 of 25 finished PRs
  were dropped the day someone asked). A brief that adds a rule, guard, setting, file or
  command says what it changes in the real data, as a count and a few real rows, measured
  with a query or a throwaway script. A fresh agent then judges the brief with
  `../review-pr/should-it-exist.md`, and judges the PR the same way before its full review.
  - KEEP goes on. DATA: show the owner the cases to settle, and build nothing. FOLD: put it
    in the change it belongs to.
  - DROP is not built. A finished PR that gets DROP goes to the owner with that verdict,
    never with a recommendation to approve.
- **Work likely to pass 200 changed lines is settled in the brief** (owner 2026-12-29:
  most approvals they later regretted were large PRs, over design). The brief adds:
  - the expected size, and the split into PRs of 200 lines or fewer, or why it cannot
    be split;
  - **"Design choices:"** each decision that could reasonably go another way, the main
    alternative and what it costs, and your recommendation. The owner settles these
    before launch. "None" needs a reason.

  A worker that meets a choice the brief does not settle stops and asks. If other work
  passes 200 lines while it is being written, its choices go to the owner then, before
  review.
- **Screen every option before the owner sees it** (owner 2026-10-08). Check each option, brief and recommendation against
  review-pr's blocking red flags first (custom parsers, code deciding meaning,
  structure dropped then re-parsed, fail-open, duplicate owners). An option that
  violates one is not offered, not even as the alternative; redesign it or drop it.
  Name the mechanism plainly ("a model with a Python tool checks it", "the producer
  writes a typed field"), never a vague verb ("the grader verifies") that hides
  whether code or a model does the work.
- **Exempt from approval** (owner 2026-10-07): mechanical git with no behaviour
  change (rebases, restacks, their scoped checks, pushes of approved work,
  retargets, CI reruns, closing what the owner already dropped). Do it and report;
  ask only when a conflict needs a behaviour choice. Whether a PR approval survives
  it is decided under "Owner approvals". A cheaper model may execute it
  and hands back to an implementer when a conflict touches logic or tests.
- **Smoke before the owner sees it** (owner 2026-10-07): before calling a PR
  ready, the orchestrator runs the changed behaviour on the exact head through
  the project's real entry points, including one refusal or failure path, reads
  the produced artifacts and shows that output. A reviewer PASS and green CI are
  not a substitute. For a PR over 200 lines, attach the real output to the walkthrough
  (`put walkthrough --attach`) so the owner can open it before approving; when there is
  none to open, say so. The smoke runs the feature's MAIN customer scenario end to end, as
  a user would hit it (e.g. carry forward: polish a workbook, drop new data, carry
  forward, check the polish survived), not only a refusal path or the narrow property
  the tests pin. If the orchestrator cannot run it (needs Excel, a desktop, a real
  deal), say so and do not recommend merging until someone has (owner 2026-10-09,
  after recommending carry forward on others' tests: it rewrote the polished tabs).
- Launch independent work asynchronously and continue useful work. Use completion
  notifications/job results, not repeated polling. Wait only when otherwise blocked.
  At a limit, preserve evidence and mark unfinished review NOT_REVIEWED. No
  automatic exhausted-run retry or full re-review of unchanged evidence. A later
  explicitly authorized delta check must state what new evidence it covers.

## Shared machine

Lanes, test suites and other projects' agents share one machine's memory (DPA: a WSL
box that crashed out of memory on 2026-10-08).

- **Dispatch by measured headroom and job weight**, not a fixed count (owner 2026-11-05). Read available memory before each
  launch. Review, text and mechanical lanes are light; builds, ingests and real-data
  runs are heavy. The project adapter gives the sizes and the margin.
- **Heavy runs go through a lock wrapper** that holds one of a few slots and starts the
  command only while available memory is above a threshold (DPA `~/scratch/bigjob`:
  two slots, 6 GB). One heavy run per lane at a time. Small runs may skip the lock when
  memory allows, under `prlimit --as=<cap>` with `MALLOC_ARENA_MAX=2` (the suite
  contract says why).
- Temp files and worktrees go under a disk-backed scratch directory (`TMPDIR`), never a
  RAM-disk /tmp; cap test workers.
- **A lane leaves nothing behind** (owner 2027-01-01: hundreds of finished lanes' checkouts were left).
  When its PR merges or closes, the orchestrator removes the checkouts, environments and
  scratch the lane made, its files under `TMPDIR` included, and only those: the ledger row
  names them. Before removing one:
  - after `git fetch --prune`, `git status --short --ignored`, `git stash list` and
    `git log HEAD --not --remotes` (`--branches HEAD` for a full clone, which takes every
    branch with it) show nothing that exists only there; caches do not count. Otherwise
    keep it and say so in the ledger. Git removes ignored result files without asking.
  - a clone that `git worktree list` shows other checkouts of stays: they live on its data.
  - a folder outside git goes only when everything in it can be made again; otherwise the
    ledger lists it for the owner.
  - evidence that a PR, review or report points to stays, or moves to the project's record
    with the pointer updated;
  - use `git worktree remove` without `--force`. A refusal means keep it and report it.
- **Stop only the PIDs you started.** Never pattern kills (`pkill -f pytest`,
  `pkill -f soffice`, `killall python`): on DPA 2026-10-29 one stopped two merge-gate
  suites.
- **Checkpoint every lane before a planned restart** (DPA 2026-11-09: a WSL shutdown to
  compact its disk). Each lane commits locally (pushing drafts it may push) and writes a
  RESUME section in its result file: branch, head, worktree, done, left, the next
  command. The orchestrator ledgers a RESUME entry: main's sha, lanes in flight,
  approvals awaited, open owner questions, background jobs to restart. After boot,
  run `owner-dash turn` first (the dashboard and its watcher are services and restart
  themselves), then relaunch lanes from their RESUME sections.

## Context discipline

- Send a small task packet: goal, relevant decisions, head/base, permissions,
  acceptance, known evidence/blockers and exact paths. Workers start without the
  parent's conversation; include required context, not the whole conversation.
- **Workers do not load orchestration policy** (owner 2026-12-07). Only the orchestrator
  loads this skill. An implementer or mechanical worker loads no skills: its brief carries
  its checks and stop rules and names `../review-pr/red-flags.md` to read. A reviewer loads
  review-pr only.
- **Every implementer brief carries the reuse step** (owner 2026-12-21), word for word,
  with the inventory command filled in: the project's own tool when its adapter names
  one, else this repository's `bin/inventory` by its full path (any Python repository).

  > **Reuse first.** Before you write a new function, class, constant, list or writer,
  > look for one that already does it. Run `<inventory command> --grep <word>` once for
  > each thing the change needs (what it reads or does), over the whole repository, and
  > `git grep` for the data it reads or writes (field, column, setting and table names):
  > a copy under another name reads the same data. Change the existing owner; add a new
  > one only when there is none. In the PR body, under **Reuse**, list each new name with
  > the commands you ran, the hits (`path:line`) and "reused" or "distinct because". A
  > new name with no Reuse line is unfinished.

  Every reviewer brief says to check that list with the reviewer's own search words
  (review-pr section 1). A project that has no inventory tool of its own is no reason
  to skip either.
- **Every implementer brief carries the dependency rule** (owner 2026-12-23), word for word:

  > **Dependencies.** When you add or change a dependency, look up its current versions and
  > known vulnerabilities; don't pick one from memory. Use the newest stable version that
  > works with the project and has no known serious vulnerability. If you can't, say why in
  > the PR. Pin it in the project's lockfile and run the tests. If you notice an existing
  > dependency is vulnerable, report it as its own PR.
- No giant transcript/JSON bundle in a prompt and no private reasoning, encrypted provider data, credentials or
  unrelated tool output in audit exports.
- Prefer the least ambient context compatible with working authentication and required safety rules.
- No credential/config changes or broken isolated-mode fallback disguised as
  optimization. Avoid environment setup, installs, full suites and paid provider
  calls unless required and authorized. Use the existing interpreter/dependencies.
- Do not repeat sound completed tests/sweeps just to rebuild a report. Read and
  retain their executable method/results, exact revisions and population limits.

## Review and definition-of-done gates

Apply the project's review drill; do not replace it with this orchestration skill.
Before planning new code, run review-pr section 1's inventory of existing owners.

Require observable behavior: reproduce the reported defect before a fix; execute
the changed consumer path after it, then read the actual CLI/UI/artifact output.

- PASS requires all named acceptance and required QA, independently reviewed at
  the exact current head. Read the final verdict, signer, time and head.
- **The reviewer's brief carries the owner's request verbatim**, the words as given,
  never a paraphrase, and asks review-pr's scope question: does the diff do exactly
  what was asked, no less and no more, and is every new line needed? (owner
  2026-11-23; the question aims their time at what the orchestrator caught by hand.)
- **Known-and-unfixed items live in the repository, not the chat** (owner 2026-12-09).
  The project keeps one tracked list of them, a file or an issue per item, named in its
  adapter. A finding that is deferred goes on the list in the same turn; the ledger and
  the chat are not the list. Every reviewer brief names the list and says "confirm each
  open item is still open or fixed"; the verdict reports each one. A known defect once
  survived a re-cut and two reviews because neither brief carried it.
- **A reviewer whose provider refuses a kind of probe keeps the rest** (owner
  2026-12-09). The brief says up front which probes are outside that reviewer's scope and
  which other reviewer runs them at the same head; the adapter records the split. Never
  reword a refused brief to get it through. The round is complete when both parts report.
- On publication, compare reviewed head with live PR head and check required CI
  against that SHA. SKIPPED is not success.
  A head change invalidates the current-head claim until independently checked.
  Never apply labels or narrow tests merely to suppress CI.
- **Which findings become fixes** (owner 2026-11-02, DPA): before a finding becomes a fix, try its trigger on real data
  and ordinary workflows and class it SEEN, LIKELY or CONTRIVED (review-pr). SEEN and
  LIKELY are fixed. CONTRIVED goes on the backlog, unless it sits in code the PR itself
  adds: that is fixed in the PR (DPA #505: unknown-cost rows that cancel). Never call a
  finding serious from a hand-built repro alone. A finding that is a different defect
  from the PR's issue is its own PR (review-pr).

## Handoffs and mechanical git

Use the runtime's supported transport: a verified live message address, a scoped
CLI continuation/job, or a saved handoff packet. Include
recipient identity, task/PR purpose, exact head/base, verdict and evidence, one requested action, permissions and stop conditions.
Record sent versus accepted/held/refused; a file or PR comment is a handoff record,
not proof that a live worker is fixing it. Report "no fix running" when true.

Routine fixes/rebases/rechecks within authorized scope go to the existing owner,
not back to the human as a review request. Material product tradeoffs and changes
to owner choices go to the owner, batched. Never invent an approval or broaden it.
Prefer direct author/reviewer evidence exchange where available; otherwise share
small artifacts, not full transcripts through the orchestrator.

**A new session's first design goes to the reviewer before the owner** (owner
2026-12-17). When a session takes over a line of work, the orchestrator sends its
first design to the independent reviewer together with the wrong-answers list: every
design already tried on this problem and the concrete case that broke it. The reviewer
tests the new design against each entry, by id, as well as its usual checks, and the
owner sees the design only after that verdict. The list is a file in the project's
repository, next to its open items, added to when a design is rejected.

The **mechanical executor** (see "Route by kind of work") takes only explicitly
permitted tasks. It is not a reviewer or substitute implementer. Normally
the author merges; the owner may explicitly delegate mechanical execution.
Run that executor asynchronously, bounded and isolated; a single serial batch
avoids a third persistent per-PR session. Supply an exact PR/head allowlist,
verified approval sources, required PASS/CI evidence, merge order and repository
commands/hooks. The executor rechecks every gate immediately before each action.
Stop on head drift, conflicts the stated rule does not cover, failed/missing checks
or authorization ambiguity;
return evidence to the owner/reviewer. No conflict decisions beyond the stated rule,
code edits beyond the spec,
force pushes, stash/reset/cleanup, bypasses, auto-merge waiting on future gates or
production actions. Serialize merges; refresh main/dependencies after each and
verify the resulting merge state/SHA.

## Independent orchestration audit

When requested, run a bounded read-only auditor at meaningful intervals: initial
plan, after a batch (default three completed reviews), and before the owner queue.
Do not pay for duplicate checkpoints with no changed evidence. Supply only new
visible user/assistant decisions, a compact current ledger and prior unresolved
concerns; no entire transcript. The auditor is independent, cannot fix code,
launch agents, change authority or grant PR PASS. Surface every concern with its
resolution/status, including withdrawn claims; disclose its evidence limits.
An exhausted audit is incomplete even if partial feedback was recovered. No
automatic audit retry.

## Owner approvals

The owner approves on the owner dashboard (`bin/owner-dash`, see the README) or in
chat. Run `owner-dash --project <p> approvals` before every launch and every merge,
and ledger every approval you act on.

- **New work needs an approved proposal or a chat "yes"** to the stated change. A
  proposal is a brief the owner approves (owner 2026-12-29: use that word with them). Post
  each with `owner-dash --project <p> put proposal <name> <file>` when it is first shown
  and again on every change (owner 2026-11-02); its first line under the title states
  awaiting approval, approved (date) or done (PR links). Record a chat approval at once
  with `owner-dash --project <p> record approve proposal <name>` (or `pr <N>`), so the
  page agrees. A proposal approval approves the scope, never a PR (owner 2026-11-06).
- **A PR approval holds at one exact head** (`approvals` shows it as `current`). Ask
  for it only after a full pr-walkthrough of that head (owner 2026-10-08). Once given,
  merge when the gate passes; do not ask again.
- **After a rebase or merge from main** the approval carries when the PR's own diff
  against main is unchanged (`git range-diff` shows every commit `=`), or the diff of
  the PR's own diff only removes lines (owner 2026-11-05), or every conflict was
  resolved by keeping both sides and the full suite still passes (owner 2026-11-12).
  Check it, don't assume it. Merge through the gate and send a one-line note. A
  resolution that changes the PR's own logic needs a new approval: show those lines to
  the owner as before/after text, or as a delta walkthrough (e.g. DPA #507: one
  hand-merged paragraph). This is the one statement of the rule; pr-matrix follows it.
- **An approved PR gets no new commits** beyond that carry-over. A follow-up change,
  even one the owner asks for while approving, is its own PR, stacked if it needs the
  first (e.g. DPA #503 approved, its relabel became #518).
- **Check the dashboard and approvals at the start of every turn** (owner 2026-11-23;
  the post-restart pings go away). The dashboard
  (`owner-dash serve`) and the approval watcher (`owner-dash watch`) run as systemd
  user services that start at boot and restart on failure, installed once with
  `bin/owner-dash install --port <port>` (README). The watcher copies each new
  dashboard approval into the project's inbox; `owner-dash turn` prints one line per
  thing to act on first: a service down (with the restart command) or an inbox
  approval. On omp the installed hook runs `turn` before every prompt and every minute
  while the session is open, and starts a turn when something appears; elsewhere, run
  `owner-dash --project <p> turn` as the turn's first command. Act on each approval (a
  PR approved at `current`: run the merge gate; a proposal: launch it), then
  `owner-dash --project <p> ack pr <N>` (or `proposal <name>`). `turn` also prints
  notices: one line saying a skill or tool this session uses has changed. Read the
  rule it names again before the next brief or merge, then
  `owner-dash --project <p> ack notice <id>`. Never start a session
  watcher loop in its place.
- **Ask the owner when they are at the keyboard** (owner 2026-12-13). Before a question
  that only the owner can answer, run `bin/owner-presence`. `active`: ask now, in chat.
  `idle`: do not ask in chat, and do not stop or slow down (owner 2026-12-13). Put the question under the
  matrix's "Your decisions", keep working on everything that does not depend on the
  answer, and ask in chat once the command says `active` again. `unknown`: ask and
  carry on, as if the command did not exist. It reads how long since the last keyboard or mouse input and nothing else, and
  it changes when a question is asked, never what needs the owner's approval.

## Reporting and merge queue

Lead with customer/definition-of-done movement and critical path, then the
**owner's review queue: only current independent PASS PRs with green required CI
and satisfied dependencies, not already owner-approved**. Give purpose, exact
head, reviewer and brief proof. Reconfirm earlier PASS heads before reusing them.
Already owner-approved PASS PRs belong in the authorized merge queue, not another
review request (they leave the matrix table for its "Approved, merging" line:
pr-matrix). NOT_REVIEWED/BLOCKED/deferred PRs appear only as status/holds.

Talking to the owner:
- Write to `../dev-philosophy/writing.md`, in chat and on the dashboard. Link each PR by its changes page
  (pr-walkthrough Rules).
- After each merge, say what merged and what is next: the next PR in matrix order and
  what the merge unblocked.
- Ask a short decision in chat; put anything longer in a brief (owner 2026-11-09). Do not ask again what the owner parked.
- What does not fit the chat (eval scorecards, comparisons, system diagrams) goes on
  the dashboard: `owner-dash --project <p> put report <name> <file>`, reposted on every
  rerun (owner 2026-11-02). Post the result the owner reads, not working notes. The
  dashboard renders CommonMark with tables only: no mermaid (owner 2026-11-09); draw diagrams in ASCII inside a code block.

For every requested item report actual checks, omissions, CI/conflicts,
dependencies, named owner and next action. Missing proof stays visible. Record
unpushed/local work and source-signature uncertainty. Correct wrong earlier claims plainly.
Never draft approval for work the owner has not reviewed unless asked. Check for
approval already given elsewhere before drafting; verified preapproval persists
within its scope, but never substitutes for a required final reviewer gate.

Merge only the intersection of explicit owner authorization, current independent
PASS, exact-head green required CI, clean merge and landed/satisfied dependencies.
Scope an executor only after that intersection is nonempty. No eligible PR means
report the holds without launching a no-op agent.

**The merge gate**, per PR, in this order; stop at the first failure:

1. Once the owner has approved it: the project's local full suite on that head merged
   with current main, where the project has one (contract below).
2. Overlap: compare the files changed on main since the suite's merge base with the
   PR's files. Any overlap means rerunning the overlapping tests on the new merge: a
   clean merge is not a working one (DPA 2026-10-29: two PRs merged clean, and the
   suite caught a NameError).
3. `owner-dash --project <p> merge <N>`. It checks the owner's approval, that the PR's
   changes are the ones they approved, CI at the head and conflicts with main, then merges
   that exact head. Otherwise it prints `REFUSED <NAME>: <why>`: fix what it names, or ask
   the owner; never merge another way. Where the project has its own merge command, run
   `merge <N> --check` first and merge only on `OK to merge`. A PR that needs no owner
   approval (`projects/dev-skills.md`) does not go through it.
4. After the merge: ledger it; `owner-dash --project <p> merges` lists any PR merged
   without the command, and each one is reported to the owner; repost the matrix;
   retarget PRs stacked on it to its base; run merge-tree for every open PR against the new main and send each new
   conflict to its lane; clean up after the lane ("A lane leaves nothing behind"); tell
   the owner what merged and what is next.

Merge top-down in matrix order (pr-matrix).

**Local full suite contract** (DPA's `local_suite_v2.sh PR SHA` is one implementation):
- a fresh detached worktree of the head, merged with origin/main; a merge conflict
  exits before any test runs;
- every test file in its own process under an address-space cap (`prlimit --as`), with
  `MALLOC_ARENA_MAX=2`: glibc reserves an arena per thread and the reservations count
  against the cap, so without it a process under 1 GB resident fails with MemoryError,
  cannot start threads, or hangs;
- longest files first, by the durations of the previous run;
- parallel lanes sized by free memory (DPA: three, a fourth only while 6 GB is free);
- per file: log, exit code, and peak resident memory (`/usr/bin/time -f %M`);
- temp files are kept only for tests that fail (pytest: `tmp_path_retention_policy = "failed"`), in
  any project's runs (owner 2027-01-01: one project's gate runs had left 118 GB);
- failures rerun alone without the cap; a resume flag skips files already done;
- done means a final line with one result per test file and an empty list of reruns
  that still fail. A file that failed first and passed alone is reported as a flake.

## Maintaining this skill

Keep reusable policy here and runtime details in the adapter. Keep existing
tracker.py structural. For script changes use its behavioral tests/mutants.

Project adapters: before applying this skill in a repository, look for
`projects/<repository-name>.md` next to this file and read it. It holds only that
project's specifics (its commands, bounds, model choices, owner rules and
launch recipe); it adds to this skill and overrides it where it says so. Check it
for drift each run (rules here it contradicts without saying so, commands that no
longer exist) and report drift in one line. Generic improvements go in this file,
never in an adapter.
