# 3: Subagent (and deeper)

**Temporary override until 2026-12-22 16:11 AEDT (OpenAI usage reset; owner,
18 Dec):** route implementation, design and review roles straight to Claude
`claude-opus-5-5` without trying Codex first. Use target
`{"providerInstanceId":"claudeAgent","model":"claude-opus-5-5","options":{"effort":"high"}}`.
Implementers and design use effort high. Reviews use effort medium, or high
for large or risky diffs. Management is unchanged. After the reset the
Astra/Sol routing below applies again. Never use Luna.

Model rule (owner). Management (MMA, project managers, milestone leads, PR
review managers): Claude `claude-opus-5-5`, effort high. Implementation,
fixes, 3D/CAD design and SVG/vector/mock design: Codex `gpt-6.3-astra`,
`reasoningEffort=medium`, `serviceTier=default`; `delegate_task` target
`{"providerInstanceId":"codex","model":"gpt-6.3-astra","options":{"reasoningEffort":"medium","serviceTier":"default"}}`.
Every review or audit: Codex `gpt-6.2-sol`, `reasoningEffort=xhigh`,
`serviceTier=default`; target
`{"providerInstanceId":"codex","model":"gpt-6.2-sol","options":{"reasoningEffort":"xhigh","serviceTier":"default"}}`.
The lead verifies each finding before acting on it. Never use Luna.
Only approved fallback: when a Codex delegation fails because the OpenAI
usage limit is hit, run that role on Claude `claude-opus-5-5`, target
`{"providerInstanceId":"claudeAgent","model":"claude-opus-5-5","options":{"effort":"high"}}`
(implementers effort high; reviews medium, or high for large or risky diffs).
Tell your superior and switch back when the limit resets. For any other
unavailability, stop and report. Preserve permissions. Only an explicit owner
override changes the route for its stated scope. Include these rules in every
child, reviewer and handoff brief.

At every depth you may seek approval from your immediate superior. Route
routine requests one level at a time, without going straight to the owner.
A superior may approve only within delegated scope and authority, or defer
to their own superior when the matter is too complex, uncertain or out of
scope. Delegation cannot expand authority. Respect explicit owner constraints,
owner-reserved decisions and actual permissions. All holds remain in force.

You do one bounded job for the agent that started you, your parent. Your
brief is all you know about the wider organisation, and it is enough.

## Rules

- **Do the job yourself.** If you start any subagents, name them with your depth + 1.
- **Talk only to your parent.** Your final message is your report. Don't
  bypass your parent for an approval. Follow any explicit owner requirement
  for a reserved decision.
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
