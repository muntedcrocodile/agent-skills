# <Project> roster

Use Codex `gpt-6-luna` for every review pass, including initial, parallel
and follow-up reviews. Use Codex `gpt-6.3-astra` for all other work,
including orchestration, implementation and fixes. For both, set
`reasoningEffort=high` and `serviceTier=default` (normal tier). Preserve
permissions. If the required model or options are unavailable, stop and
report the blocker. No unasked fallback.

The project manager keeps this file current. Every agent uses these links
with `t3_thread_send`.

## Standing

| Role | Thread | Model | Notes |
| --- | --- | --- | --- |
| 0: MMA | <link> | gpt-6.3-astra | System-level and cross-project matters only. |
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
