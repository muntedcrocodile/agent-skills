# PR review queue

Use Codex `gpt-6.3-astra`, `reasoningEffort=high`, normal/default tier for all
LLM operations including children and reviewers. No unasked fallback.

Follow [owner rule 2026-12-14](../references/review-guard.md). Keep the
ledger at `<org-dir>/pr-review/reviews.sqlite3`. Reconcile open PRs against
evidence on intake and restart. Flag unknown history and freeze. Never reset
on provider, reviewer, rebase, retarget, restart or reopen.

| PR link | Lead | Stage | Pass ID / reviewers | Rounds | CI on head | Decision |
| --- | --- | --- | --- | --- | --- | --- |
| <URL> | <link> | <stage> | <ID / task IDs> | <n>/10 | <run, SHA> | <allow/hold/freeze, reason> |

Use stages queued, reviewing, findings sent, delta review, waiting for CI,
ready, sent back, frozen, unknown history, merged or closed.

## Per PR — <URL>

| Snapshot | Base name and SHA | Head SHA | Additions | Deletions | Total lines | File count | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Original first review (immutable) | | | | | | | |
| Current | | | | | | | |

- Log in sequence, retaining earlier snapshots and decisions. Record each push
  and retarget and check before reviews, fixes, handoff and merge.
- First pass = 1, parallel reviewers count once. Stop at the first limit.
  Clean round 10 can finish, no round 11. Freeze if another pass is needed at
  10 or `100 * current > 130 * baseline` using additions + deletions.
  Exactly 30% allowed, zero to positive trips.
- Required issues / evidence gaps / CI / dependencies / stacking — <links>.
- Optional follow-ups kept separate — <links>.
- Freeze — <reason, work halted, readiness withdrawn>. No automated iteration
  or merge. Direct owner alert — <PR link, both sizes, rounds, unresolved
  issues, split/stop/continue options, delivery evidence>. Wait for explicit
  owner go — <decision, scope, evidence>. Never bypass CI or correctness.

### Event log

- <sequence> <action, pass ID, task IDs, snapshot, rounds, decision, reason, evidence>
