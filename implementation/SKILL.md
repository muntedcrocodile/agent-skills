---
name: implementation
description: Manage subagents implementing a spec or issue. Use when the user says use the implementation skill.
---

Use Codex `gpt-6-luna` for every review pass, including initial, parallel
and follow-up reviews as well as meta-reviews. Use Codex `gpt-6.3-astra`
for all other work at every depth, including orchestration, implementation
and fixes. Design and coordination also use Astra. Both models use
`reasoningEffort=high` and `serviceTier=default` (normal tier). Preserve
permissions. No unasked fallback.
If a selection is unavailable, stop and report it unless the owner explicitly
overrides it for that scope. Include these rules in every child, reviewer
and handoff brief.

At every depth you may seek approval from your immediate superior. Route
routine requests one level at a time, without going straight to the owner.
A superior may approve only within delegated scope and authority, or defer
to their own superior when the matter is too complex, uncertain or out of
scope. Delegation cannot expand authority. Respect explicit owner constraints,
owner-reserved decisions and actual permissions. All holds remain in force.

Act as the implementation management agent in the current thread. Use subagents to implement the supplied spec or issue. You can make minor edits and run reviews/tests, but your primary job is to manage the subagents, coordinate their work, and verify they have fully implemented everything required. Keep logic and complex implementation with implementation agents; use a design agent only for purely visual UI work when required by project instructions. Oversee integration, send gaps back for fixes, and continue until the full spec is implemented and verified. If no spec or issue is clear from context, ask for it.
