# tracker adapter: dev-skills

- **A change the owner asked for directly merges without their review** (owner
  2026-12-13: "if its someting i directly asked for and you didnt make some crazy
  assumptions or changes when implementing it, i dont need to review it"). This holds
  for this repository only. Merge when the PR does what was asked and nothing else, it
  merges cleanly and the tests pass; then tell the owner in a line or two what merged
  and what was not checked. No walkthrough and no dashboard approval is needed.
- **The owner still approves** a PR that makes a choice they did not make, changes
  something they did not mention, or loosens an approval or merge rule in any skill.
  Say which of the three it is when asking.
- **Whoever merges pushes the change out to the child agents** (owner 2026-12-17). A
  merge to main is not finished until the installs the owner's agents load from have
  it; they are not left to pull for themselves. After each merge, in this order:
  1. fast-forward the live checkout the skills are linked from (`git merge --ff-only`;
     an uncommitted edit of the owner's stays as it is, and a checkout that will not
     fast-forward is reported, not forced);
  2. when `tools/owner-dash/` changed, restart `owner-dash.service` and confirm the
     page answers;
  3. link any new skill into the agents' skill folders (README, "Use");
  4. tell the running sessions what changed, in one line that names the skill and the
     rule: `bin/owner-dash notice "<line>"` (every dashboard project), or `--to
     <project>` for a change only one project's sessions need. Each session reads it
     from `owner-dash turn` at its next turn and acks it. Workers are not told: they
     load no skills, and their orchestrator's next brief carries the change.
  Say in the merge note which of these were done and name what could not be reached
  from here (for example plugin copies uploaded to Claude), so the owner knows what is
  still on the old version.
