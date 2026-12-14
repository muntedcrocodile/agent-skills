# PR review guard — owner rule 2026-12-14

Apply to every PR, including small fixes, drafts under review, stacks, reopened
PRs and PRs already in flight. Use Codex `gpt-6.3-astra`,
`reasoningEffort=high`, normal/default tier for every LLM operation including
children and reviewers. Stop and report if unavailable. No unasked fallback.

## Stop at the first limit

- Count the initial pass as round 1. Parallel areas, retries and replacement
  reviewers completing that pass share its ID. A fresh full or delta pass
  counts once even on the same head. A push alone consumes no round.
- Round 10 can finish clean and proceed through the usual gates. If a required
  fix, invalidated review or another pass is needed at 10, freeze immediately.
  Never start round 11. Routine CI observation and the project manager's
  merge decision do not start another review.
- Size is total additions + deletions in the whole PR against its target.
  Keep the original first-review diff forever. Freeze as soon as
  `100 * current > 130 * baseline`. Exactly 30% growth is allowed. For a
  zero baseline zero is allowed and any positive count trips. For example,
  60 added + 40 deleted permits 130 lines and freezes at 131. File count is
  evidence only. Never use net lines, a delta since the last push or a rounded
  percentage.
- Check on **every push and retarget** including rebases, before each review,
  reviewer dispatch, fix (including CI or base updates), handoff and merge.
  Recheck after restart and on base drift. Stop work on an obsolete diff.
  Provider or reviewer changes, retargets, rebases, new sessions, reopenings
  and smaller diffs never reset history or clear a freeze.
- Keep optional improvements in a separate follow-up. Never turn a correctness
  issue into a nit to finish a pass. Required tests, CI, current base, clean
  review and project approval still apply.

## One ledger per project

The PR review manager coordinates writes to one persistent local SQLite file
in the org directory. Use the same absolute path across worktrees and restarts.
Other agents request checks through that manager if they cannot use its ledger.
Serialize work per PR and mirror each event and the returned decision into the
[queue](../assets/review-queue.md), including pass and task IDs, unresolved
issues, evidence and owner decisions. Keep the ledger and queue outside the
source checkout. Never discard closed entries.

The [CLI](../scripts/review_guard.py) uses Python 3.10+ and its standard
library. It reads one fresh GitHub JSON snapshot on stdin per action, verifies
the PR URL, and commits the event before returning. It has no network access,
watcher, merge authority or notification transport. The caller must observe
each event and act on the result. With an authorized metadata source, define
this Bash function using the skill path, project org directory and PR URL:

```bash
guard_script="$skill_dir/scripts/review_guard.py"
ledger="$org_dir/pr-review/reviews.sqlite3"
pr_url="https://github.com/OWNER/REPO/pull/123"
review_gate() (
  set -o pipefail
  gh pr view "$pr_url" --json url,baseRefName,baseRefOid,headRefOid,additions,deletions,changedFiles |
    python3 "$guard_script" --db "$ledger" --pr "$pr_url" "$@"
)
```

For a proven unreviewed PR record any pre-review changes in the queue and
confirm no earlier review exists. Capture the baseline only when review starts.
Verify the snapshot reflects the expected push and target before acting.
Only an `allow` with exit 0 for **that action and diff** passes this guard.
A `hold` or `freeze` exits 1. A hold requires resolving the missing prerequisite
or stale result. Errors including missing metadata or corrupt storage stop
work (exit 2 from the CLI). Reconcile gaps before retrying. If history cannot
be established, mark it unknown and escalate. Never chain work past a failure.

1. **Intake.** Only for a proven first review, run
   `review_gate first --pass-id r1 --evidence 'queue entry 1'`. This captures
   the baseline and starts round 1. Choose a stable ID for each pass.
2. **Dispatch.** Confirm `review_gate verify --pass-id r1` before each
   reviewer or replacement. Supply the same ID and pinned SHAs. Aggregate all
   results for that diff. Record `review_gate clean --pass-id r1` only when no
   required work remains, otherwise `review_gate findings --pass-id r1`.
3. **Changes.** Run `review_gate fix` before each required fix. Record
   `review_gate push` after each push and `review_gate retarget` after each base
   change, even if CI does not start. Use `review_gate check` on other
   observations. A changed snapshot invalidates earlier results. Start the
   next necessary pass with `review_gate review --pass-id r2`, then repeat
   verification and aggregation using that ID. Record a send-back requiring
   edits as a fix before assigning work.
4. **Completion.** Run `review_gate handoff` before marking ready and
   `review_gate merge` immediately before merging. Verify green CI on the
   reviewed head and all other gates independently. Pin the merge to that
   head. If the base or head changes, stop and recheck.

## Restart and existing PRs

Reconcile open PRs, the queue, review summaries, dispatch records, push and
retarget events and historical diff metadata in order. Include the original
base and head SHAs, target name, additions, deletions and file count for each
snapshot. Group parallel comments by pass. Verify intervening sizes even if
the PR later shrank. Never infer the initial diff from the latest head, the
number of comments or the current base.

- Inspect the saved entry with
  `python3 "$guard_script" status --db "$ledger" --pr "$pr_url"`.
  Status is historical only. Resume a confirmed active pass with its existing
  ID. Record any missed events in order using the corresponding snapshots
  on stdin, then run `review_gate check` against fresh metadata.
- For an existing PR with **no** ledger entry, reconstruct from evidence
  **before** calling a live gate. Use
  `review_gate recover --history "$history_file" --evidence 'queue entries 1-6'`.
  The file is an ordered JSON array. Each object has `action`, a complete
  `snapshot` in the same format as stdin and `pass_id` for pass events.
  Begin with `first`, include outcomes, intervening changes and later passes.
  Replay is atomic and retains earlier breaches and actual historical counts.
  The live snapshot is checked last. Recovery cannot replace an existing entry.
  If records prove the PR has never been reviewed, use `first` at its initial
  review and cite that evidence.
- Missing or ambiguous evidence means **unknown history**. Record known facts
  and gaps in the queue, run `review_gate unknown --evidence 'queue gap reference'`
  when metadata is available, and freeze. Missing values stay unknown. Never
  initialize an existing reviewed PR as fresh. If storage fails, preserve
  the evidence and flag the freeze in the queue directly.

## Freeze and ask the owner

Stop automated reviews, fixes, pushes, handoff and merge for this PR. Withdraw
readiness, halt pending work and notify the lead and project manager. The PR
review manager alerts the **owner directly** in its own thread using the
question tool. If unavailable, the responsible manager alerts the owner
directly. A child stops and reports to its parent immediately. The CLI returns
an `owner_alert` draft on freeze. Fill in the actual unresolved issues from the
queue before sending it. Ensure delivery and record the owner's response.

> <PR link> is frozen for <reason>. First review <base/head>, +A/−D = L lines,
> F files. Current <base/head>, +A/−D = L lines, F files. Rounds <n>/10.
> Unresolved <required issues, CI state, evidence gaps>. Split (Recommended),
> stop, or continue under an explicit scope?

Use unknown for missing facts. Wait for explicit owner go. Record the decision,
its scope and evidence in the queue. Neither a manager's approval nor green CI
can clear a freeze. The CLI has no automatic reset or override. Carry out only
the specific owner-directed next step under manual supervision, keeping the
original ledger and logging any further work. No automatic round 11, silent
restart, CI waiver or correctness waiver.
