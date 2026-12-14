---
name: implementation
description: Manage subagents implementing a spec or issue. Use when the user says use the implementation skill.
---

Use only Codex `gpt-6.3-astra`, `reasoningEffort=high`, normal/default tier
for every LLM operation including children and reviewers. Stop and report
if unavailable. No unasked fallback.

Manage implementation of the supplied spec or issue. Ask for it if unclear.
Give authorized subagents bounded work packages with acceptance criteria.
Keep complex implementation with those agents. Integrate their changes, run
targeted tests and check each criterion. Resolve gaps within scope. Use
`openai-ui-design` for visual decisions in Codex.

For PR work apply [owner rule 2026-12-14](../agent-organisation/references/review-guard.md).
Keep the durable per-PR ledger across restarts, reviewer and provider changes
and rebases. Reconstruct from evidence or freeze on unknown history. Check on
every push and retarget and before reviews, fixes, handoff and merge. Initial
review counts as 1, parallel reviewers count once. A clean round 10 can finish.
Freeze automated iteration and merge if another round is needed at 10 or if
`100 * current > 130 * baseline` using additions + deletions from the original
first review. No round 11. Alert the owner directly with the PR link, sizes,
rounds, unresolved issues and split/stop/continue options. Wait for explicit
owner go. Keep optional improvements separate and preserve CI and correctness.
