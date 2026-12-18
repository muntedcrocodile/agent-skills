# Images and Box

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

Offline format reference only. Do not submit requests or run inference.

Put a base64 data URL in `state`, preferably a top-level array alongside plain strings:

```python
import base64
from pathlib import Path
image = base64.b64encode(Path("scene.png").read_bytes()).decode("ascii")
request = {
    "model": "typesafe/jev-1.14",
    "state": [
        "Current screenshot; identify the search field, including its border.",
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + image}}
    ],
    "questions": {
        "present": {"type": "noul", "instructions": "Is a search field visible in the screenshot?"},
        "target": {"type": "box", "instructions": "the search field, including its outer border"}
    }
}
```

Remote image URLs are not fetched. A filesystem name, raw base64 string or Responses API `input_image` part is not this image format. Normalize orientation and check dimensions/size against the format requirements; embedding base64 expands the request. The helper's local byte bounds do not validate image dimensions or prove provider acceptance.

Box returns `top`, `bottom`, `left`, `right` in `[0,1]`, relative to image height/width from the upper-left corner. Scale x values by the original image width and y by height. Box always returns bounds, even if the target is absent; use the accompanying presence judgment and inspect the image. A box is a candidate location, not proof that a click succeeded. Recheck the live state before acting if the screenshot or viewport changed. [Box behavior](https://openrouter.ai/blog/insights/what-is-jev/).
