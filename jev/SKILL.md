---
name: jev
description: Inspect Jev decision formats or validate supplied request JSON offline only. External inference is disabled by policy.
---

# Offline decision formats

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

Do not call Jev, external inference clients, tools or APIs. Leave credentials
and billing settings alone. If asked specifically for a live Jev result,
report the routing conflict. Never substitute another service or present a
local judgment as a Jev response.

For ordinary semantic work, evaluate supplied evidence directly in Codex
against the requested rubric. Use deterministic code for arithmetic, exact
matching and parsing. Preserve uncertainty and verify decisions before acting.

## Inspect an existing request

The bundled Python client is retained for compatibility. Only local validation
is in scope. Use Python 3.10+ and resolve the script from this skill directory.

```bash
python3 "/path/to/jev/scripts/jev.py" --input request.json --validate-only
```

Validation does not perform inference. The [request schema](references/api.md)
and [image schema](references/images.md) are format references only.

| Primitive | Use | Read |
| --- | --- | --- |
| Choice | One named option from your alternatives | `answers[id].choice` |
| Noul | Probability that a proposition holds | `answers[id].noul` |
| Score | Position on an explicitly ordered rubric | `answers[id].score` (may be fractional) |
| Box | A target's image bounds on a compatible Jev release | `answers[id].box` |
