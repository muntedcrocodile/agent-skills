---
name: github-footer
description: Sign what an agent posts on GitHub (a PR, issue, comment or review) with a footer naming its thread, model creator, model and thinking level. Use whenever you create a post on GitHub.
license: AGPL-3.0-only
---

# GitHub footer

End each post you create on GitHub with [`assets/footer.md`](assets/footer.md),
filled in.

example:

```markdown

---
<sub>🤖 2: PR review manager · Anthropic Claude Opus 5.5 · thinking high</sub>
```

- **Fields:**
  - your thread title;
  - the model's creator, such as Anthropic or OpenAI;
  - the model;
  - your thinking level, or `default` if nothing states it.
- **One footer per post.** It goes once, at the bottom of the PR, issue, comment or review you made. The inline comments of a review share the footer on the review summary.
- **Blank line before `---`.** Without it, the line above becomes a heading.
