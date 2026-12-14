# <Project> roster

Use Codex `gpt-6-luna` for every review pass, including initial, parallel
and follow-up reviews as well as meta-reviews. Use Codex `gpt-6.3-astra`
for all other work at every depth, including orchestration, implementation
and fixes. Design and coordination also use Astra. Both models use
`reasoningEffort=high` and `serviceTier=default` (normal tier). Preserve
permissions. No unasked fallback.
If a selection is unavailable, stop and report it unless the owner explicitly
overrides it for that scope. Include these rules in every child, reviewer
and handoff brief.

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
| 0: MMA | <link> | gpt-6.3-astra | System matters, cross-project work and escalated approvals. |
| 1: <Project> manager | <link> | gpt-6.3-astra | Approves specs, gives go, merges. |
| 2: PR review manager | <link> | gpt-6.3-astra | Send every PR here. Instructions: <path>. |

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
