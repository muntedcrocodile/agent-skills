---
name: handoff
description: Compact the current conversation into a handoff document for another agent to pick up. Invoke when the user says "handoff"
argument-hint: "What will the next session be used for?"
---

Use only Codex `gpt-6.3-astra`, `reasoningEffort=high`, normal/default tier
for every LLM operation including children and reviewers. Stop and report
if unavailable. No unasked fallback.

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

Link the durable ledger and queue in the handoff. Keep their authoritative
state outside temporary files.

Write a handoff document summarising the current conversation so a fresh agent can continue the work. Save to the temporary directory of the user's OS (`$TMPDIR`, else `/tmp`; `%TEMP%` on Windows) - not the current workspace.

Include a "suggested skills" section in the document, naming which skills the next agent should call the Skill tool for.

Do not duplicate content already captured in other artifacts (specs, plans, ADRs, issues, commits, diffs). Reference them by path or URL instead.

Redact any sensitive information, such as API keys, passwords, or personally identifiable information.

If the user passed arguments, treat them as a description of what the next session will focus on and tailor the doc accordingly.

If authorized to start a successor, verify its settings and point it at the
handoff document. Preserve any freeze. Never launch an agent just to retry a
blocked action.
