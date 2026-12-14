---
name: openai-ui-design
description: Use before UI/UX or frontend visual design work to keep design and verification in Codex.
license: AGPL-3.0-only
---

# UI design in Codex

Use Codex `gpt-6-luna` for every review pass, including initial, parallel
and follow-up reviews. Use Codex `gpt-6.3-astra` for all other work,
including orchestration, implementation and fixes. For both, set
`reasoningEffort=high` and `serviceTier=default` (normal tier). Preserve
permissions. If the required model or options are unavailable, stop and
report the blocker. No unasked fallback.

Verify the active settings before making design decisions. Work directly with
[frontend-design](../frontend-design/SKILL.md). Do not route design to an
external model, service or CLI. This skill requires no additional agent.

Inspect the user's goal, affected files, framework, existing design tokens,
components, constraints and acceptance criteria. Preserve the scope of the
request. Verify layout, interactions and responsive behaviour in the resulting
interface and report any unverified states. Pure implementation without visual
decisions needs no separate design step.
