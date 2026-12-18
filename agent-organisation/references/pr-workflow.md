# PR workflow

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

Every change reaches a shared branch through a PR: the project's integration
branch (`dev`) when it has one, otherwise the main branch. Only the project
manager merges, into either branch.

## Who may do what

| Action | Subagent | Milestone lead | PR review manager | Project manager |
| --- | --- | --- | --- | --- |
| Commit on its own branch | yes | yes | no | no |
| Push | no | its own branch only | no | no |
| Open a PR | no | yes | no | no |
| Comment on a PR | reviewers only | yes | yes | yes |
| Approve a PR | never | never | never | never |
| Merge into `dev` or the main branch | no | no | no | yes |
| Push `dev` or the main branch | no | no | no | no |

Nobody approves PRs, because every post comes from the owner's account and
GitHub doesn't let it approve its own PRs. Use comments.

## Branches

- `dev` (when the project runs one): the integration branch. Milestone, fix
  and track PRs target it. It moves fast; stability is checked on the way
  from `dev` to the main branch (see [Integration branch](#integration-branch-and-promotion)).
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
main branch and push. A retarget alone starts no CI.

## Integration branch and promotion

Projects that want speed run a `dev` branch between the milestones and the
main branch. The owner sets this up per project; record it in the project's
`decisions.md` and `AGENTS.md`.

- **Into `dev`: fast.** PRs into `dev` get the normal review (several rounds
  are fine) and the project manager's meta-review, but no long CI run and no
  build on merge.
- **Interim dev builds.** When a batch of owner-facing fixes has landed, the
  project manager asks a lead to build `dev`'s head with a light check (see
  below) and hands the owner a command to run it. The owner tests it and
  sends feedback, which becomes the next round of work.
- **Promotion to the main branch.** Only after the owner approves an interim
  dev build does the project manager open a `dev` → main PR. That PR runs the
  full gate: full CI and the long run (UI smoke, packaging, benches, long
  property tests). Fixes it needs land on `dev` by PR first; then the
  promotion PR is updated.
- Without a `dev` branch, PRs go straight to the main branch with full CI.

**Light check for an interim build** (one lead, once per build, not per
merge): formatter; build; linter and tests of the packages changed since the
last build; the root package's integration tests only if it or a package
split from it changed; one default UI-smoke mode; then the owner-profile
build itself. A failure here goes back to the owning lead as a fix PR into
`dev`.

**Freeze gate scripts.** Run each gate from a copy of the gate script frozen
for that commit (for example `<org-dir>/<lead>/gates/<sha>/gate.sh`). Editing
a script while it runs can crash the gate halfway.

## The pre-PR gate (lead)

Run it once, when the branch is ready, not after every child merge:
- the formatter check;
- the linter, with warnings as errors, on the packages the branch touched;
- the tests, unit and integration, of every package the branch touched;
- a couple of integration tests across the seams it touches.

Don't run the full build or test suite, because CI does. List in the PR what
you ran and what you left to CI. For a PR into `dev` this gate is the whole
check; nothing runs after it until the next interim build.

## Review findings

- Reviewers raise two kinds of finding, both posted on the PR in the same
  review, inline where possible and signed with the
  [`github-footer`](../../github-footer/SKILL.md):
  - `must-fix:` blocks the PR until it is fixed, or the PR review manager
    accepts the lead's "won't fix, because …";
  - `nit:` a minor issue that doesn't block. The lead may fix it in the PR or
    leave it.
- Several review rounds are normal, for PRs into `dev` too. Delta rounds
  re-check the new commits.
- At hand-off, the PR review manager logs every nit still unfixed in the
  project journal as a `[TODO]` linking its PR comment, so nothing raised is
  lost.

## The PR description

Use the project's PR template ([starter](../assets/pull_request_template.md)).
The description must:
- link the spec issue;
- name the lead's thread, which is how the PR review manager finds the lead;
- list risk areas, dependencies and stacking;
- say what was run and what was left to CI;
- end with the [`github-footer`](../../github-footer/SKILL.md).

## CI

- CI runs on ready PRs into the main branch and on the main branch, not on
  every push to every branch. Drafts and PRs into `dev` don't run it.
- Only the head commit matters. Cancel runs for older commits.
- The PR review manager owns CI on PRs. The project manager owns the main
  branch's runs and the CI infrastructure.
- A green PR whose base has moved in the same area isn't ready. Merge the
  base in first.

## Merging

The project manager merges with a merge commit, not a squash or rebase:

```bash
gh pr merge N --merge
```

This keeps each milestone's history and its child merges readable. Nothing
merges automatically, and nothing merges on red CI. Leads never merge, even
into `dev`, and nobody pushes `dev` or the main branch directly.

After a merge:
1. The project manager tells the lead.
2. Stacked PRs get retargeted.
3. The roster is updated.
4. The lead removes merged worktrees and their build output.
