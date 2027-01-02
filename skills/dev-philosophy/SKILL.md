---
name: dev-philosophy
description: The owner's engineering principles, each with its reason and where it is enforced. Read before designing a change, writing a brief, offering the owner options, or deciding where a new rule goes. Use for "dev philosophy", "how do we build things here", "why is this a rule".
---

# Dev philosophy

Before starting, bring the skills up to date by running
`"$(git -C <this dir> rev-parse --show-toplevel)/bin/skills-sync"`.

These are the reasons behind the other skills. They hold no procedure: review-pr,
pr-walkthrough, tracker and the project adapters hold the rules, and each principle names
where. When a rule and its principle seem to disagree, say so to the owner; do not pick.

Who reads this: the orchestrator, and anyone designing or writing a brief. Workers do not
load it; a brief quotes the one or two principles that bear on its task.

## 1. Code decides what code can decide

Push judgment into determinism: types, lint rules, checks, tests, CI. A rule a program can
decide is a check, and the prose rule is deleted once the check exists. Prompts, rules and
skills are for what no tool can decide, and those are measured with evals, not assumed
(adopted 2026-12-07). Never work a number out by hand that code can compute (2026-11-09:
the hand-worked scores were wrong).

A scratch script run twice becomes a command (owner 2026-12-16). The second time an
agent needs the same throwaway script or pasted snippet, it is added to the project's
dev CLI (`esr-dev`, `ep-dev`, or the project's equivalent) with a test, in its own PR,
and the scratch copy is deleted. A scratch script is rewritten slightly differently each
time and nobody reviews it; a command is written once, tested, and gives every session
the same answer. A brief that needs such a step names the command, never the script.

Enforced by: the project's CI and lint; `tools/ccount.py`; `owner-dash check`. Nothing
counts scratch-script reuse yet: the orchestrator watches for it in worker reports.

## 2. The model judges meaning; code validates typed values

Code never decides what data means from how it looks: no regex over prose, no keyword
lists, no thresholds that guess a unit, no custom parsers (2026-10-07, 2026-10-08). Where
words must be read, a model reads them. Where a fact is needed later, the component that
knows it writes it as typed data and the consumer reads that. Structure is carried
through, never flattened and parsed back.

Enforced by: `review-pr/red-flags.md` (blocking rows).

## 3. Unknown stays unknown

Missing, unreadable or unsourced input is a refusal or NA, with a typed reason. It is
never a default, a zero, a plug or a PASS. No number enters a deliverable without a
source or a human sign-off.

Enforced by: red flags "Fail-open"; project adapters (esr rule 8, DPA "Unknown becomes zero").

## 4. One owner per decision

Every rule, list, calculation and helper has one home. Search for the existing owner
before writing anything, by what it does and the data it touches, not by its name
(2026-10-12, 2026-11-05). Change the owner; never add a second rule beside it. This
applies to these skills too: one statement of a rule, and pointers to it.

Enforced by: review-pr section 1; red flags "Duplicate owner"; tracker "Context discipline" (the reuse
step every implementer brief carries); `bin/inventory`, which lists what a repository already has.

## 5. Extreme simplicity

Question every abstraction. Fewer branches, fewer lines, fewer modules; strict types and
tagged unions so illegal states cannot be written (adopted 2026-12-07). Build exactly
what was asked, no less and no more (2026-11-23). One issue per PR, small enough to read.
Delete instead of keeping: no backward compatibility on a greenfield project
(2026-10-08), no dead code, no comment where a name would do (2026-10-26). Nothing is
built for a caller that does not exist yet.

Enforced by: review-pr section 0 question 8 and the one-issue rule; red flags
"Overengineering", "Unneeded backward compatibility", "Built what nobody asked for";
project size limits.

## 6. An adopted source is followed as written

When we adopt someone else's template, spec or reference implementation, we do what it
does (2026-10-08). Unclear intent goes to the owner. A wrong implementation is fixed,
keeping its intent. "Better" is not a reason.

Enforced by: red flags "Departing from an adopted source".

## 7. Proof is a real run, checked against an independent answer

The evidence for a change is the changed behaviour run on real data, at base and at head,
with every difference explained (2026-11-03). The main customer scenario is run end to
end by whoever recommends the merge (2026-10-09). A test earns its place only if it can
fail, and its expected value comes from somewhere other than the code under test. A
finding is real when ordinary inputs reach it; a hand-built repro alone is a note
(2026-11-02).

Enforced by: review-pr sections 3 to 5; pr-walkthrough sections 5, 7 and 8; tracker
"Smoke before the owner sees it".

## 8. Facts are read live and kept apart

Owner approval, reviewer PASS, green CI, mergeability and deploy permission are five
facts. None implies another, each holds at one exact head, and none is repeated from
memory.

Enforced by: tracker "Source of truth and authority" and the merge gate.

## 9. The owner's attention is the scarce resource

Name things with the usual word, one fact per sentence, length in proportion to the
change ([writing.md](writing.md), 2027-01-02).
Screen every option against the red flags before the owner sees it (2026-10-08). Ask a
short decision in chat and put a long one in a brief (2026-11-09). Never ask again what
was decided or parked. Explain every changed piece: a change the text skips reads as
hidden, and trust goes with it (2026-10-29). Keep decisions flowing so nothing waits on a
question nobody asked.

Enforced by: pr-walkthrough "Output" and "Rules"; pr-matrix; tracker "Talking to the owner".

## 10. Context and compute are costs

Each job goes to the cheapest model that can do it; the reviewer is never the
implementer's model family (2026-10-23). A worker gets a small packet, not the
conversation. A long context is replaced by a fresh agent with a handoff. On a shared
machine, measure headroom before launching, and stop only what you started.

Enforced by: tracker "Pairing, bounds and async execution", "Shared machine", "Context discipline".

## When the owner gives a new ruling

1. Can code decide it? Then it becomes a check (principle 1), and the skill says only how
   to run the check.
2. Otherwise it becomes one rule in one home (principle 4): the generic skill if it holds
   for every project, the project adapter if not. Record the date.
3. If it changes one of the ten above, change it here in the same commit.
