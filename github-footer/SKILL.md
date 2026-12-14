---
name: github-footer
description: Sign what an agent posts on GitHub (a PR, issue, comment or review) with a footer naming its thread, model creator, model and thinking level. Use whenever you create a post on GitHub.
license: AGPL-3.0-only
---

# GitHub footer

End each post you create on GitHub with [`assets/footer.md`](assets/footer.md),
filled in.

Use Codex `gpt-6-luna` for every review pass, including initial, parallel
and follow-up reviews. Use Codex `gpt-6.3-astra` for all other work,
including orchestration, implementation and fixes. For both, set
`reasoningEffort=high` and `serviceTier=default` (normal tier). Preserve
permissions. If the required model or options are unavailable, stop and
report the blocker. No unasked fallback. Report the actual identity and never guess.

Example

```markdown

---
<sub>🤖 2: PR review manager · OpenAI gpt-6.3-astra · thinking high</sub>
```

- **Fields:**
  - your thread title;
  - the model's creator (OpenAI for the required Codex route);
  - the model;
  - your verified thinking level (`high`).
- **One footer per post.** It goes once, at the bottom of the PR, issue, comment or review you made. The inline comments of a review share the footer on the review summary.
- **Blank line before `---`.** Without it, the line above becomes a heading.
