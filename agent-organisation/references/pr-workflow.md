# PR workflow

Use only Codex `gpt-6.3-astra`, `reasoningEffort=high`, normal/default tier
for all LLM operations, including children and reviewers. Stop and report
if unavailable. No unasked fallback.

**Owner rule 2026-12-14.** Follow the [PR guard](review-guard.md).
Count the initial pass as 1 and parallel reviewers once per pass. Stop at
the first of 10 rounds or >30% growth in additions + deletions from the
original first review. A clean round 10 may finish. No round 11. Check every
push and retarget and before reviews, fixes, handoff and merge. Freeze
automated iteration and merge on breach, unknown history or needing another
round at 10. The review manager alerts the owner directly and waits for
explicit go. Preserve CI and correctness gates. Separate optional follow-ups.

Every change reaches the main branch through a PR. Only the project manager
merges.

## Who may do what

| Action | Subagent | Milestone lead | PR review manager | Project manager |
| --- | --- | --- | --- | --- |
| Commit on its own branch | yes | yes | no | no |
| Push | no | its own branch only | no | no |
| Open a PR | no | yes | no | no |
| Comment on a PR | reviewers only | yes | yes | yes |
| Approve a PR | never | never | never | never |
| Merge into the main branch | no | no | no | yes |

Nobody approves PRs, because every post comes from the owner's account and
GitHub doesn't let it approve its own PRs. Use comments.

## Branches

- `milestone/<id>-<slug>`: a milestone's work. The lead merges its children's
  branches into it.
- `fix/<slug>`: a small, independent fix that merges on its own.
- `track/<slug>` (optional): integrates several large milestones before they
  go to the main branch together, when they would conflict if merged one by
  one.
- Children's branches are local. They are merged into the milestone branch,
  never pushed.

**Stacked PRs.** Dependent work doesn't wait for a merge. Branch from the
unmerged branch, open the PR against that branch, and say "stacked on #N" in
the description. When the lower PR merges, retarget the stacked PR to the
main branch. Check the guard immediately after retargeting and again after
any push. A retarget alone starts no CI.

## The pre-PR gate (lead)

Run it once, when the branch is ready, not after every child merge:
- the formatter check;
- the linter on the whole workspace, with warnings as errors;
- the tests, unit and integration, of every package the branch touched;
- a couple of integration tests across the seams it touches.

Don't run the full build or test suite, because CI does. List in the PR what
you ran and what you left to CI.

## The PR description

Use the project's PR template ([starter](../assets/pull_request_template.md)).
The description must:
- link the spec issue;
- name the lead's thread, which is how the PR review manager finds the lead;
- list risk areas, dependencies and stacking;
- say what was run and what was left to CI;
- end with the [`github-footer`](../../github-footer/SKILL.md).

## CI

- CI runs on ready PRs and on the main branch, not on every push to every
  branch. Drafts don't run CI.
- Only the head commit matters. Cancel runs for older commits.
- The PR review manager owns CI on PRs. The project manager owns the main
  branch's runs and the CI infrastructure.
- A green PR whose base has moved in the same area isn't ready. Merge the
  base in first.

## Merging

Require a fresh `handoff` decision from the review manager. The project manager
checks `merge`, the reviewed base/head, CI and correctness immediately before
merging. A send-back requires clearance for the next fix or review. Use a
merge commit pinned to the reviewed head.

```bash
gh pr merge N --merge --match-head-commit "$reviewed_sha"
```

This keeps each milestone's history and its child merges readable. Nothing
merges automatically, and nothing merges on red CI.

After a merge:
1. The project manager tells the lead.
2. Stacked PRs get retargeted.
3. The roster is updated.
4. The lead removes merged worktrees and their build output.
