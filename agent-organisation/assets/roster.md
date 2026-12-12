# <Project> roster

The project manager keeps this file current. Every agent uses these links
with `t3_thread_send`.

## Standing

| Role | Thread | Model | Notes |
| --- | --- | --- | --- |
| 0: MMA | <link> | | System-level and cross-project matters only. |
| 1: <Project> manager | <link> | | Approves specs, gives go, merges. |
| 2: PR review manager | <link> | | Send every PR here. Instructions: <path>. |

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
