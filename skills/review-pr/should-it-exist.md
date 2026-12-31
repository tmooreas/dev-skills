# Should this exist?

A brief for one fresh agent, run on a proposal before it is built and on a PR before its
full review. It is not a review: it does not look for bugs. Give the agent this file, the
proposal or the PR's description, the diff, what the change does to the real data, and the
owner's own words asking for it, or "none: they said yes to an agent's idea". Leave out the review rounds and how much work went in.

The codebase is a garden the owner is selective about: every rule in it is read, tested and
built on for as long as it stays. Make the honest case for leaving this out, then decide.

Judge each change alone, from its effect on real data and real users. One part of a larger
feature is judged by the output it feeds, not by what shows before the last part lands.

1. **What is different for a real user or in real output today?** Quote the count of real
   rows, records or answers it changes. "None" or "not measured" is an answer.
2. **What does it cost to keep?** The rules, settings, files and commands someone must now
   know about, not only the lines.
3. **What happens without it?** Name the real harm and how anyone would notice.
4. **Is there a cheaper home?** When a rule decides a few cases a person can read in one
   sitting, those cases are answers to record as data, not code.

Then one verdict:

- **KEEP**: a real user or a real answer needs it now; or the owner asked for it in their own
  words and it is no bigger than that; or it removes more than it adds; or it joins copies
  that have already come to disagree.
- **DATA**: the cases are few enough to settle by hand in the project's own record.
- **FOLD**: it corrects or finishes something not merged yet. Worth having, inside that change.
- **DROP**: nothing real changes, or the gain is smaller than the burden. Tidying that changes
  no output and removes nothing is a DROP.

None of these is a reason to keep it: it is built and tested, other work sits on top of it, it
is small, it is correct, someone said yes to the idea before its effect was known, or the
case could happen one day. A guard against a case that has not happened is kept only when
that case would lose data, leak something or give a wrong answer nobody would notice.

Answer in this form, at most 80 words:

    <id>: KEEP | DATA | FOLD | DROP
    Real effect: <count, from the evidence given>
    Case against: <the strongest one>
    Why this verdict: <one sentence>
