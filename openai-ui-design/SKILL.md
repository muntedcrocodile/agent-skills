---
name: openai-ui-design
description: Use before UI/UX or frontend visual design work to keep design and verification in Codex.
license: AGPL-3.0-only
---

# UI design in Codex

**Temporary override until 2026-12-22 16:11 AEDT (OpenAI usage reset; owner,
18 Dec):** route implementation, design and review roles straight to Claude
`claude-opus-5-5` without trying Codex first. Use target
`{"providerInstanceId":"claudeAgent","model":"claude-opus-5-5","options":{"effort":"high"}}`.
Implementers and design use effort high. Reviews use effort medium, or high
for large or risky diffs. Management is unchanged. After the reset the
Astra/Sol routing below applies again. Never use Luna.

Model rule (owner): management roles use Claude `claude-opus-5-5`, effort
high. Implementation, fixes, 3D/CAD design and SVG/vector/mock design use
Codex `gpt-6.3-astra` with `reasoningEffort=medium`; every review or audit
uses Codex `gpt-6.2-sol` with `reasoningEffort=xhigh`, and the lead verifies
each finding before acting on it. Codex work uses `serviceTier=default`.
Never use Luna. Preserve permissions. Only approved fallback: when a Codex
delegation fails because the OpenAI usage limit is hit, run that role on
Claude `claude-opus-5-5`, tell your superior and switch back when the limit
resets. For any other unavailability, stop and report. Include this rule
in every child, reviewer and handoff brief.

Verify the active settings before making design decisions. Work directly with
[frontend-design](../frontend-design/SKILL.md). Do not route design to an
external model, service or CLI. This skill requires no additional agent.

Inspect the user's goal, affected files, framework, existing design tokens,
components, constraints and acceptance criteria. Preserve the scope of the
request. Verify layout, interactions and responsive behaviour in the resulting
interface and report any unverified states. Pure implementation without visual
decisions needs no separate design step.
