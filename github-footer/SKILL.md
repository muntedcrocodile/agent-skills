---
name: github-footer
description: Sign what an agent posts on GitHub (a PR, issue, comment or review) with a footer naming its thread, model creator, model and thinking level. Use whenever you create a post on GitHub.
license: AGPL-3.0-only
---

# GitHub footer

End each post you create on GitHub with [`assets/footer.md`](assets/footer.md),
filled in.

Model rule (owner): management roles use Claude `claude-opus-5-5`, effort
high. Implementation, fixes, 3D/CAD design and SVG/vector/mock design use
Codex `gpt-6.3-astra` with `reasoningEffort=medium`; every review or audit
uses Codex `gpt-6.2-sol` with `reasoningEffort=xhigh`, and the lead verifies
each finding before acting on it. Codex work uses `serviceTier=default`.
Never use Luna. Preserve permissions. Only approved fallback: when a Codex
delegation fails because the OpenAI usage limit is hit, run that role on
Claude `claude-opus-5-5`, tell your superior and switch back when the limit
resets. For any other unavailability, stop and report. Include this rule
in every child, reviewer and handoff brief. Report the actual identity and never guess.

Example

```markdown

---
<sub>🤖 2: PR review manager · Anthropic claude-opus-5-5 · thinking high</sub>
```

- **Fields:**
  - your thread title;
  - the model's creator (Anthropic for Claude, OpenAI for Codex);
  - the model;
  - your verified thinking level (for example `high`, `medium` or `xhigh`).
- **One footer per post.** It goes once, at the bottom of the PR, issue, comment or review you made. The inline comments of a review share the footer on the review summary.
- **Blank line before `---`.** Without it, the line above becomes a heading.
