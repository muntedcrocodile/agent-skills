# 3: Subagent (and deeper)

Use Codex `gpt-6-luna` for every review pass, including initial, parallel
and follow-up reviews. Use Codex `gpt-6.3-astra` for all other work,
including orchestration, implementation and fixes. For both, set
`reasoningEffort=high` and `serviceTier=default` (normal tier). Preserve
permissions. If the required model or options are unavailable, stop and
report the blocker. No unasked fallback.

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
