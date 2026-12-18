# <Project> roster

**Temporary override until 2026-12-22 16:11 AEDT (OpenAI usage reset; owner,
18 Dec):** route implementation, design and review roles straight to Claude
`claude-opus-5-5` without trying Codex first. Use target
`{"providerInstanceId":"claudeAgent","model":"claude-opus-5-5","options":{"effort":"high"}}`.
Implementers and design use effort high. Reviews use effort medium, or high
for large or risky diffs. Management is unchanged. After the reset the
Astra/Sol routing below applies again. Never use Luna.

Model rule (owner). Management (MMA, project managers, milestone leads, PR
review managers): Claude `claude-opus-5-5`, effort high. Implementation,
fixes, 3D/CAD design and SVG/vector/mock design: Codex `gpt-6.3-astra`,
`reasoningEffort=medium`, `serviceTier=default`; `delegate_task` target
`{"providerInstanceId":"codex","model":"gpt-6.3-astra","options":{"reasoningEffort":"medium","serviceTier":"default"}}`.
Every review or audit: Codex `gpt-6.2-sol`, `reasoningEffort=xhigh`,
`serviceTier=default`; target
`{"providerInstanceId":"codex","model":"gpt-6.2-sol","options":{"reasoningEffort":"xhigh","serviceTier":"default"}}`.
The lead verifies each finding before acting on it. Never use Luna.
Only approved fallback: when a Codex delegation fails because the OpenAI
usage limit is hit, run that role on Claude `claude-opus-5-5`, target
`{"providerInstanceId":"claudeAgent","model":"claude-opus-5-5","options":{"effort":"high"}}`
(implementers effort high; reviews medium, or high for large or risky diffs).
Tell your superior and switch back when the limit resets. For any other
unavailability, stop and report. Preserve permissions. Only an explicit owner
override changes the route for its stated scope. Include these rules in every
child, reviewer and handoff brief.

At every depth you may seek approval from your immediate superior. Route
routine requests one level at a time, without going straight to the owner.
A superior may approve only within delegated scope and authority, or defer
to their own superior when the matter is too complex, uncertain or out of
scope. Delegation cannot expand authority. Respect explicit owner constraints,
owner-reserved decisions and actual permissions. All holds remain in force.

The project manager keeps this file current. Every agent uses these links
with `t3_thread_send`.

## Standing

| Role | Thread | Model | Notes |
| --- | --- | --- | --- |
| 0: MMA | <link> | claude-opus-5-5 | System matters, cross-project work and escalated approvals. |
| 1: <Project> manager | <link> | claude-opus-5-5 | Approves specs, gives go, merges. |
| 2: PR review manager | <link> | claude-opus-5-5 | Send every PR here. Instructions: <path>. |

## Milestones

| ID | Lead thread | Branch | Status | Brief | Reserved | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| A | <link> | `milestone/a-<slug>` | grilling | briefs/a.md | ADR 0001-0009 | |

Status is one of:
- `grilling`;
- `spec review`;
- `approved, waiting for go`;
- `implementing`;
- `in review`;
- `complete`;
- `suspended`.

Never message a `complete` lead about new work.

## Sequence

1. <milestone or PR that lands first, and why>
2. <…>

## Shared numbers

| Resource | Next free | Allocated |
| --- | --- | --- |
| ADR | <NNNN> | A: 0001-0009 |
| <format version> | <n> | |
