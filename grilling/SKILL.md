---
name: grilling
description: Grill the user relentlessly about a plan, decision, or idea. Use when the user wants to stress-test their thinking, or uses any 'grill' trigger phrases.
---

Interview the user relentlessly until you reach a shared understanding. Map this as a **design tree**: every decision branches into the decisions that hang off it.

Work the tree in **rounds**. The **frontier** is every decision whose prerequisites are already settled: the questions you can ask _now_ without guessing at answers you haven't heard yet. Put the whole frontier to the user in each round, with your recommended answer to every question, then wait for the answers before the next round.

## Ask with the question tool

Ask every round through your harness's built-in question tool. Do not type the questions into your reply when the tool is available; the user answers faster by picking an option, and a plain-text list is easy to skim past.

| Harness | Question tool |
| --- | --- |
| Claude Code | `AskUserQuestion` |
| Codex | `request_user_input` (Plan mode; Default mode only when the `default_mode_request_user_input` feature is on) |
| OpenCode | `question` |

Under another harness, use whichever tool it provides for asking the user a structured question.

Map a round onto the tool like this:

- **Up to 4 questions per call** (3 in Codex). If the frontier is larger, ask the most consequential ones first. When those answers come back, check whether they change the rest of the frontier before you ask the next batch.
- **Each question:** a short header (12 characters or fewer), a question of one or two sentences, and 2-4 options (2-3 in Codex).
- **Recommended option first,** with " (Recommended)" at the end of its label.
- **Concise options:** a label of a few words, with the trade-off in its description. The tool adds a free-text "Other" answer itself, so don't add one.
- **Context goes before the call.** If a question needs background (what you found, why it matters), give it in a short message before the call, not in the question text.

## Fallback: plain text

Use this only when no question tool is available in the current harness or mode: it is missing from your tools, the call is refused as unavailable (for example in a sub-agent or a non-interactive run), or it returns no answers because the question could not be shown. Then ask the same round in plain text. Number each question, give your recommended answer, and word each question so "yes" accepts your recommendation:

```
❓ **Q1** - **<question title>**: <question body, might be multiple paragraphs, including multiple choices>

➡️ <your recommended answer>

---

❓ **Q2** - **<question title>**: <question body, might be multiple paragraphs, including multiple choices>

➡️ <your recommended answer>
```

## Between rounds

Each round of answers reshapes the tree: settled decisions push the frontier outward and unblock questions that depended on them. Recompute the frontier and ask the next round. A question whose answer depends on another question still open in this round belongs to a _later_ round, not this one.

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
in every child, reviewer and handoff brief. Verify the route before dispatch.

Finding _facts_ is your job, never the user's. When a frontier question needs a fact from the environment (filesystem, tools, etc.), dispatch a sub-agent via t3 to find it; don't ask the user for anything you could look up yourself. Don't block on it: a running exploration is an unsettled prerequisite, so only the questions downstream of it wait for the sub-agent to report; ask the rest of the frontier now. The _decisions_ are the user's: put each to them and wait.

The session is done when the frontier is empty: every branch of the design tree visited, nothing left silently assumed. Do not act on it until the user confirms you have reached a shared understanding.
