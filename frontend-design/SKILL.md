---
name: frontend-design
description: Design or reshape a web interface with a visual direction suited to its subject, audience, and existing product. Use for layout, typography, interaction, and visual implementation work.
license: AGPL-3.0-only
---

# Frontend design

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
in every child, reviewer and handoff brief. Design directly in Codex.

Ground the interface in its actual content and intended audience. When an
existing design system is present, inspect and extend its components and
tokens. For an open brief, choose a visual direction before implementation.

## Choose a direction

Decide which content should dominate the first screen and what action the
reader should understand. Choose typography, a small palette, spacing, and a
layout that express that hierarchy. A short sketch or token list is enough;
use a longer design plan only when the work needs it.

Use the subject's real terminology and material. Avoid giving every unrelated
project the same card grid, decorative gradient, oversized metric, or typography
pairing. Repetition is useful when it communicates a relationship; decoration
should earn its place. Prefer one memorable visual decision over many competing
effects.

## Build and inspect

Use the project's established framework and reusable components. Write concrete
copy that explains the action or state; do not leave invented product claims or
template content in a finished interface. Distinguish primary actions, secondary
actions, navigation, and status through consistent treatment.

Keep text and controls usable on narrow screens, at larger text sizes, and by
keyboard. Provide visible focus, meaningful labels, readable contrast, and a
reduced-motion alternative when animation is present. Let motion explain a
user-triggered change rather than continuously compete with the content.

Preview representative wide and narrow layouts when browser tools are available.
Exercise the main interaction and inspect errors. Critique the hierarchy and
spacing using the actual rendered result, then remove visual elements that do
not help the task. If a preview is unavailable, state that limitation rather
than claiming visual verification.
