---
name: jev
description: Inspect Jev decision formats or validate supplied request JSON offline only. External inference is disabled by policy.
---

# Offline decision formats

Use Codex `gpt-6-luna` for every review pass, including initial, parallel
and follow-up reviews. Use Codex `gpt-6.3-astra` for all other work,
including orchestration, implementation and fixes. For both, set
`reasoningEffort=high` and `serviceTier=default` (normal tier). Preserve
permissions. If the required model or options are unavailable, stop and
report the blocker. No unasked fallback.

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
