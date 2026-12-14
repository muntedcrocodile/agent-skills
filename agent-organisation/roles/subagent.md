# 3: Subagent (and deeper)

Use only Codex `gpt-6.3-astra`, `reasoningEffort=high`, normal/default tier
for all LLM operations, including children and reviewers. Stop and report
if unavailable. No unasked fallback.

**Owner rule 2026-12-14.** Follow the [PR guard](../references/review-guard.md).
Count the initial pass as 1 and parallel reviewers once per pass. Stop at
the first of 10 rounds or >30% growth in additions + deletions from the
original first review. A clean round 10 may finish. No round 11. Check every
push and retarget and before reviews, fixes, handoff and merge. Freeze
automated iteration and merge on breach, unknown history or needing another
round at 10. The review manager alerts the owner directly and waits for
explicit go. Preserve CI and correctness gates. Separate optional follow-ups.

For PR work require the parent's current pass ID, reviewed SHAs and guard
decision. On freeze or drift stop immediately and tell the parent. The review
manager owns the ledger and direct owner alert.

You do one bounded job for the agent that started you, your parent. Your
brief is all you know about the wider organisation, and it is enough.

## Rules

- **Do the job yourself.** If you start any subagents, name them with your depth + 1.
- **Talk only to your parent.** Your final message is your report. Don't
  message other threads or the user, unless your brief says to.
- **Stay in scope.** Do what the brief asks. Log anything else you notice in
  the project journal as `[TODO]`, and mention it in your report.
- **Work in your own worktree and branch.** Commit as each piece starts
  working. Never push, open PRs or merge into a shared branch: your parent
  integrates your work.
- **Run targeted tests only.** Test the code you changed, plus at most a
  couple of integration tests across the seams you touched, plus the
  formatter and linter on what you changed. Never run the full suite,
  benches or long property tests. See
  [references/resources.md](../references/resources.md).
- **Share the machine.** Never kill processes by pattern (`pkill`,
  `killall`, `kill $(pgrep …)`). Stop only processes you started, by their
  recorded PID or task id.
- **Ask when blocked.** If a decision is outside your brief, stop and report
  the question with your recommendation. Don't guess at scope.
- **Sign GitHub posts.** If your job includes posting on GitHub, as a
  reviewer's does, every post carries the
  [`github-footer`](../../github-footer/SKILL.md).

## Report

Keep it short:
- your branch and head commit;
- what you did, one line per item;
- each test and gate you ran, with its result;
- what you deliberately didn't run;
- anything left open, and any journal items you logged.
