---
name: review-pr
description: Independently review a PR to a merge-decision standard. Lead with a real-data verification sweep (changed behavior run at base and head over every available real deal, every difference explained), then check ownership, simplicity and architecture; mutations and boundary probes as applicable. Return exact-head PASS, BLOCKED or NOT_REVIEWED with executable evidence and a net-value call. Use for review-pr, review N, or final PR review.
---

# PR review drill

Review is a gate, not a polish: does this belong in the repository in this shape?
Correctness alone does not justify needless ownership duplication or machinery.
The deliverable is an independent exact-head verdict the owner can act on, a
complete finding list with evidence, and a net-value call: worth it, worth it with
a change, or not worth the burden.

Real data first (owner, 2026-11-03). For any runtime change the main evidence is a
sweep: run the changed path at base and at head on every real deal available, in
copies, through the real runners, and diff the outputs. Every changed cell, count,
refusal or message is explained as intended or reported as a finding. Code reading
directs the sweep and judges shape; it does not replace it. A finding no real deal
or run shows must name the ordinary input that triggers it (LIKELY) or it is a
note. Do the sweep before the code passes in sections 1, 2 and 6, and report it
first in the verdict. It must reach the changed path on the real data that
motivated the change, then run the synthetic corpus as the regression guard
(section 5).

Before starting, bring the skills up to date by running:

    "$(git -C <this dir> rev-parse --show-toplevel)/bin/skills-sync"

It only fast-forwards, is safe beside other running sessions, and prints one line.
If it updated, re-read this file; if it did not, say so in the verdict's first line and
continue with the version you have.

Read the target project's AGENTS.md, CLAUDE.md or equivalent instructions,
architecture contracts, acceptance criteria and review rules first. Product
commands, source policies, complexity/size limits and production permissions
come from that project, not from the repository this skill originated in.
Read `projects/<repository-name>.md` next to this file when it exists; it adds that
project's review questions and stores.
Use [tracker](../tracker/SKILL.md) for orchestration bounds, handoffs and approval
queues; this skill owns review rigor, not dispatch or merge authority.

## Authority and blocking bar

Default review is read-only toward source, git index and GitHub. Use isolated
copies/worktrees and existing dependencies for execution. Read-only git and
GitHub metadata are permitted; distinguish an authorized fetch from source
writes. Do not abbreviate the restriction to "no git". No production writes,
paid provider calls, installs, full suite on a shared production box, source
fixes, pushes or merges without separate authority. A report may be written to
the assigned artifact. Post the verdict only when publication is authorized.

A demonstrated defect blocks when it can reach customers, delivery, security,
money or data, or adds material architecture/second-owner debt under project
rules. Apply the owner's latest scope and explicit deferrals: deferred accounting
or telemetry findings are not functional gates. Missing required proof is
NOT_REVIEWED, not an invented defect or PASS. Lesser observations are notes with
named follow-ups, not extra scope quietly added to the PR.

One PR solves one issue or implements at most one feature. A PR that does more
blocks until split. A defect that already exists on base goes to an issue, not
into the PR, unless the PR causes or worsens it. After each fix round, recheck
scope and size against the original problem: if fixes pushed the PR past its
size limit or beyond that one issue or feature, stop and split instead of
approving. A finding that is a different defect from the PR's issue (even one the PR
exposes) is reported as its own PR to open, stacked if needed, never "fix it here".

State each defect's reachability beside its severity: SEEN (the trigger is in real
data or a real run), LIKELY (ordinary inputs or workflows produce it; say which), or
CONTRIVED (only a hand-built input or developer-only step). A hand-built repro
proves the code path, not that users hit it; a CONTRIVED defect is a note with a
follow-up, never a blocker or "serious".

Price rigor by blast radius. Runtime/customer changes get the applicable passes
below. Docs-only changes get context and content/link verification, not a full
adversarial pipeline audit. Keep the same reviewer model across rounds, in a
fresh session each round that is given the earlier findings (owner 2026-12-23); default
two rounds (initial review plus scoped fix verification), subject to explicit
project/task bounds. If the approach still violates the invariant, stop patching
and return the full invariant/finding list; never automatically spin more rounds.

## 0. Context before code: eight questions

After the sweep result, the verdict gives concrete answers:
1. Is the proposed behavior right for the customer, not just the ticket?
2. What already owns this decision, identity, calculation or configuration?
3. What weaker or duplicate rule does this replace? If it adds a second owner,
   identify that debt rather than treating it as inevitable.
4. Does the original incident still exist on current main? Identify intervening
   fixes; do not mistake a hand-healed artifact for code-path repair.
5. What actual consumer-path reproduction proves the change?
6. Is there a simpler shape? Name what it removes and the tradeoff. Separate
   new logic from lines only moved; moving code is not all new design.
7. Does it fit the project's target architecture? Classify target shape,
   neutral existing debt, or new debt the target must undo; cite the contract.
8. **Does the diff do exactly what was asked, no less and no more, and is every new
   line needed?** (owner 2026-11-23). Answer against the owner's request verbatim,
   which the review brief carries; without it the verdict is NOT_REVIEWED. Name the
   approved brief or issue (owner 2026-11-12). List each
   part of the request the diff misses, each change it makes that was not asked, and
   each new line that could go. A miss or an unasked change blocks; a removable line
   is a finding.

A change to a house default or to a question the product asks its user also needs
the before/after table over the project's corpus of real deals (tracker); without it
the verdict is NOT_REVIEWED.

Read the full PR body, linked issue and all review/decision history. Match every
acceptance criterion. Fix verification starts with prior findings, then the project's
list of known-and-unfixed items, which the brief names (tracker): state each item as
still open, fixed (with the commit) or not checked (owner 2026-12-09). Verify
implementer identity from project signatures/trailers or other source evidence;
never independently review your own implementation. Unknown ownership stays
unknown, with inference labeled.

When the brief carries a wrong-answers list (tracker, "Handoffs": a new session's first
design), test the design against every entry: run or reason through the case that broke
the earlier design and state, by id, whether this one survives it. An entry not tested
is NOT_REVIEWED for that entry, never an implied pass.

Pin the exact 40-hex head and current main/base. Inspect every hunk and enough
surrounding module code to understand siblings and consumers. Fetch only when
permitted; use a detached isolated worktree if execution requires one. Large
PRs/complexity limits are evaluated against project policy, not a universal
line-count threshold. Record process exceptions rather than inventing them.

## 1. Ownership, architecture and reader burden

Before proposing new helpers, inventory capabilities across the whole production
tree. Use the project's inventory tool, or this repository's `bin/inventory` when the
project has none (any Python repository), then semantic searches for
different names, aliases/re-exports and live call sites. Symbol definitions and
references use available language-server tools; text search alone is not code
intelligence when an LSP is available.

Search with your own words, not the author's: re-running the PR's Reuse list
checks only what the author thought of. Include the data each new helper reads
or writes (field, column, setting and table names): a copy under another name
reads the same data (owner 2026-11-05).

For every NEW helper, predicate, parser or IO adapter record:

`helper -> existing owner (path:line) -> reuse / remove / distinct because evidence`

- JSONL append helpers: compare append mode, encoding, serialization, newline
  and error behavior. Parse/retry wrappers: compare inputs, failure modes,
  retry authority and side effects; billing semantics only when in scope.
- A typed domain boundary owned in one place is not a copied utility. A moved
  helper is not an added one. Distinguish preexisting debt from debt introduced
  by this PR. Repeated names are candidates, never automatic blockers.
- A material second owner can block even when today's numerical output is right.
- Search by operation, not name: the path or file a helper reads, the write loop it
  runs, the literal set it holds. A helper the PR extracts, moves or gives a new
  caller still counts when copies exist elsewhere: list every copy (path:line),
  say whether this PR adds, extends or only moves it, and where the one owner
  belongs. A layer rule that forced a copy (a module may not import the owner's
  layer) is a finding, with the owner's correct layer as the fix.

Check the project's typed artifact loaders, status/gate registries, forward
import/layer contract, ratchets and owned modules. New untyped consumers beside a
typed loader, imports of private names, backwards dependencies, exemption growth,
raw status branching or manually threaded/re-looked-up state need concrete
ownership justification. A split at an arbitrary line count is not a module
with a concern. Do not apply EarningsPulse-specific registries or bans to a
project that has not adopted them.

Complexity is a reader/regression-risk signal. Explain where a new decision
belongs; do not require abstraction just to improve a metric. Apply the project's
comment/docstring and file-size rules without mistaking cosmetic preference for
a customer defect. Once an automated lint enforces a rule, use its actual result;
a manual review checklist is not proof that automated enforcement exists.

## 2. Reachability and promise surfaces

Locate actual callers of every new/changed entry point and inspect their inputs.
An optional parameter never supplied, a disabled feature or an unconsumed field
can make passing helper tests irrelevant. Check effective configuration only
through permitted read-only surfaces; if production inspection is unavailable,
state the gap instead of assuming the default is deployed.

Claims such as "only", "sole", "every" and "never" require whole-production
search, not just changed files. Follow data through its typed boundary, source
selection, calculation and consumer. Verify units, period/as-of identity,
provenance/source labels, and failure/refusal semantics, not just the value.
Recording provenance does not repair a downstream consumer that ignores it.

Inspect touched schemas/contracts, agent skills, decision logs, CLI/API promises,
migration chains and live callers. Required documentation/callsite changes land
with the change. For in-scope paid calls, check worst-case attempts and operational
bounds; respect explicit deferral of spend-accounting correctness.

## 3. Current-main and customer proof

A user-reported incident is evidence; check whether it remains on current main
before claiming new code repairs it. Execute the incident's real failing path,
not a helper with inputs production never passes. Compare old/new behavior in
separate worktrees or isolated in-memory modules, never by overwriting shared
source with `git checkout <ref> -- <path>`.

Use real cached/staged inputs where available, offline and in copies. If an input
was hand-healed, reconstruct the documented failure in memory/an isolated copy
and disclose it. Name the fixing commit if another change already repaired the
incident; reassess the proposed PR's incremental value before another round.

Run the actual CLI/service consumer or UI and observe its output. A deliverable
change requires the real builder and output readback/visual inspection appropriate
to the surface. A builder that omits the affected slide/field is not acceptance
proof. Label synthetic boundary scenarios as scenarios, not observed future events.
For a pure refactor establish the required behavior/delivered-byte equivalence;
a helper test or successful render alone is not the comparison.

## 4. Focused batteries, mutations and near misses

Run relevant existing focused suites once after changes settle. Inspect deleted
tests for lost behavioral coverage. CI runs the full suite where project policy
requires it; don't starve a shared host. Use its existing interpreter and tooling,
not an incidental dependency install. Tests alone do not replace runtime proof.

Pick 2–4 load-bearing decisions appropriate to the risk: bounds, fail-closed paths,
ordering, identity checks. Break each in memory or an isolated review copy and name
the consumer assertion/regression that fails. Restore mutations; never leave them
in source. Report untested branches honestly rather than calling a narrow mutation
suite exhaustive. A passing happy path proves no refusal path.

Drive legitimate near misses and boundary cases as well as malicious/broken
inputs. Over-refusal can harm the customer as much as under-refusal. Use realistic
payloads, neighboring dates/bounds, units, spellings and missing/error markers.
Two probes run on every runtime review, whatever the diff touches (owner 2026-12-09):
call every entry point (tool, command, endpoint) against every backend or configuration
the project supports; and feed every loader a row whose identity key is blank or
whitespace. The project lists its entry points, backends and loaders.
Permanent regressions should catch plausible consumer-visible bugs, not wiring,
source text, mock echoes or incidental defaults. An independent reviewer returns
fixes to the implementer unless explicitly authorized to change source.

## 5. Real-data sweep (required for runtime changes)

Establish the whole applicable real population (every real deal and real run
record the change can touch) and execute the changed behavior over it at base and
head, within authorized resource bounds. Report selection/exclusions,
same/changed/refused/error distribution, and an explanation for each changed
output. A spot check, a fixture-only run, an empty replay or a count of identical
exceptions is not a sweep. A runtime PR with no sweep is NOT_REVIEWED.

Real data that motivated it first, then synthetic (owner, 2026-11-05). The sweep
must reach the changed path on the real data that caused the feature to be
built: the deal, file or run named in the PR's reason, and every other real deal
holding the same kind of input. When the path is opt-in (a declaration, setting
or new input), set it up on those deals as the user would; a real deal that
never reaches the changed path proves only "unchanged" and is not the sweep.
Then run the project's synthetic corpus at base and head as the regression
guard over everything else. The corpus is maintained and grows: when a PR adds
a behavior no synthetic case reaches, say so as a finding against the corpus.

Run the sweep yourself; an author's sweep is a claim to check, not the evidence.
Reuse it only for deals you cannot run, with attribution, after reproducing at
least one deal's result from it. Missing or unaffordable mandatory proof remains
NOT_REVIEWED. Do not spend beyond the task's authority to manufacture a verdict.

Shared base runs (owner, 2026-11-03). When the project keeps a base-run store
(`projects/<project>.md`), base outputs for the current main are computed once
and reused by every review. Before running a base, look in the store for that
main sha, deal and step: use it if present, and if absent, run it and publish
it there. Use a copy, never the store itself. Reproduce at least one deal's base
yourself and compare it to the store entry; a mismatch voids the store for that
sha (report it). Head runs are always your own.

## 6. Red flags: every applicable review

Report each class as a located finding, none found in inspected scope, or unchecked:

The classes and their checks are in [red-flags.md](red-flags.md); read it for every review.

Flags block only at the stated blocking bar. Keep the concrete simpler-shape and
architecture-fit answers beside the net-value call; don't hide findings in prose.

## 7. Final verdict and exact-head gate

A verdict reads in this order: the verdict line (PASS, BLOCKED or NOT_REVIEWED at the
exact head), the real-data sweep result, the section 0 answers with the project
adapter's questions, the **design choices**, the status of each known-and-unfixed item,
then findings.

**Design choices** are for the owner, who answers on design (owner 2026-12-23). For each
decision the PR makes that could reasonably have gone another way: what it decided, the
main alternative and what that would cost, and which you would pick and why. Draw them from
section 0 (existing owner, simpler shape, architecture fit). "None" needs a reason.

Report exact head/base, implementer and reviewer identities, executed commands and
results, runtime readback, mutations/probes, historical method, ranked findings
with repros, notes, omissions and net value. One row per requested PR; an unrun
check is unrun. Distinguish executed evidence from inspected/reused evidence.

- **PASS:** independent review completed all required acceptance/QA at this head.
- **BLOCKED:** observed actionable defect or hard gate, with owner and evidence.
- **NOT_REVIEWED:** incomplete required proof/bounded run, without pretending that
  passing tests or a green process exit supply a final verdict.

Verify required CI on the exact reviewed head, live PR head, conflicts and real
stack dependencies. SKIPPED is not success. Do not resolve/push even mechanical
conflicts as part of a read-only review; hand them to the authorized implementer.
A publication/doc integration needs the applicable scoped final-head check;
runtime changes/conflicts need substantive re-review. Preserve sound completed
checks, don't automatically repeat the whole review or suppress CI failures.

Publish a PR comment with identity and exact head when authorized; otherwise save
an identified local report that tracker can verify. PASS is not owner approval,
merge permission or deploy authority. If blockers survive the allowed rounds,
return the complete violated invariant plus executable repros, not piecemeal fixes.
