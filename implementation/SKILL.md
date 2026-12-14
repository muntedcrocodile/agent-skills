---
name: implementation
description: Manage subagents implementing a spec or issue. Use when the user says use the implementation skill.
---

Use Codex `gpt-6-luna` for every review pass, including initial, parallel
and follow-up reviews. Use Codex `gpt-6.3-astra` for all other work,
including orchestration, implementation and fixes. For both, set
`reasoningEffort=high` and `serviceTier=default` (normal tier). Preserve
permissions. If the required model or options are unavailable, stop and
report the blocker. No unasked fallback.

Act as the implementation management agent in the current thread. Use subagents to implement the supplied spec or issue. You can make minor edits and run reviews/tests, but your primary job is to manage the subagents, coordinate their work, and verify they have fully implemented everything required. Keep logic and complex implementation with implementation agents; use a design agent only for purely visual UI work when required by project instructions. Oversee integration, send gaps back for fixes, and continue until the full spec is implemented and verified. If no spec or issue is clear from context, ask for it.
