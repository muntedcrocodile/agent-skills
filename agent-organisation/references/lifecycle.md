# Milestone lifecycle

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

One piece of work, from the user's words to merged code. Each step names who
acts and who is told.

| # | Step | Who acts | Hands to |
| --- | --- | --- | --- |
| 1 | Trigger | user | project manager |
| 2 | Launch | project manager | new milestone lead |
| 3 | Discovery (optional) | lead and its research subagents | user, as a report |
| 4 | Grill with docs | lead and user | ADRs and glossary in the repo |
| 5 | Spec | lead | project manager, as an issue |
| 6 | Approval and go | project manager | lead |
| 7 | Implementation | lead and its subagents | lead's branch |
| 8 | PR | lead | PR review manager |
| 9 | Review and CI | PR review manager and reviewers | lead (findings), project manager (ready PR) |
| 10 | Meta-review and merge | project manager | lead |
| 11 | Final report and close | lead, then project manager | project manager, then user |

## 1. Trigger

The user asks for something, reports a bug or gives feedback. If it reaches
MMA first, MMA routes it to the project manager. The project manager logs it
in the journal, tagging high-severity items, and decides where it goes:

- **Small and in an active milestone's area:** send it to that lead.
- **Small and independent:** a `fix/*` branch with a lead or subagent.
- **New area or large:** a new milestone.

## 2. Launch

The project manager:
1. writes the brief from
   [`assets/briefs/milestone-lead.md`](../assets/briefs/milestone-lead.md);
2. reserves numbers;
3. picks the branch;
4. starts the lead as a top-level thread on its own worktree;
5. adds it to the roster.

The brief states whether the milestone may only produce a spec for now, or
may go straight through to implementation once its spec is approved.

## 3. Discovery (optional)

Use discovery when the problem itself is unclear: "where is our tech debt?",
"what confuses new users?". The lead collects evidence from:
- journal items, issues and TODOs;
- the code and its history;
- the real app, driven by hand;
- measurements.

Research subagents do the reading, read-only. The lead publishes the findings
as an HTML report (`to-report`) for the user to read before grilling.

## 4. Grill with docs

The lead runs `grill-with-docs` with the user in its own thread, one decision
at a time, using the question tool. It:
- writes ADRs as decisions settle, using its reserved numbers;
- adds terms to the glossary;
- asks only what it can't settle itself: the user owns taste, and the lead
  owns technical calls.

Grilling ends when the user confirms the shared understanding and the testing
seams.

## 5. Spec

The lead runs `to-spec`. The result is one GitHub issue, labelled
`ready-for-agent`, with:
- user stories;
- implementation decisions;
- testing decisions;
- ordered work packages, each landable on its own and each with acceptance
  criteria;
- which other milestones each package waits for.

The lead sends the issue link to the project manager.

## 6. Approval and go

The project manager checks the spec against:
- the brief;
- the architecture;
- the other milestones.

It approves the spec or asks for changes. Approval and go are separate: a
spec may be approved now and implemented after other work lands. Until the
go, the lead changes no code. While waiting, it may finish ADRs and docs, or
stand by.

## 7. Implementation

The lead runs the `implementation` skill:
1. It hands work packages to up to 5 subagents, each in its own lane
   worktree with a self-contained brief.
2. It merges each finished branch into the milestone branch and runs the
   targeted tests.
3. It sends gaps back to the subagent that owns them.
4. It continues until every acceptance criterion is met.

## 8. PR

1. The lead runs the pre-PR gate (see [pr-workflow.md](pr-workflow.md)).
2. It pushes the milestone branch and opens a PR with the project's template.
3. It marks the PR ready, and sends the PR review manager the number, scope
   and areas of risk.

A large milestone can land as several PRs, in the order of its work packages.
Later ones can be stacked on earlier ones.

## 9. Review and CI

The PR review manager:
1. reconciles existing history or records the first-review baseline;
2. records each authorized pass and verifies its ID before dispatch;
3. aggregates required findings, checks before fixes and records each push
   and retarget before starting a further delta pass;
4. verifies clean review, CI on the head and the handoff decision.

When the review is clean and CI is green on the head commit, it labels the PR
`ready-for-merge` and hands it to the project manager.

## 10. Meta-review and merge

The project manager checks the PR against:
- the spec;
- the architecture;
- the sequence.

It checks the guard again before merging the reviewed head with a merge
commit. Send-backs use the same PR history and require clearance before fixes.

## 11. Final report and close

The lead sends the project manager its final report:
- the merged head;
- the gates it ran and what it left to CI;
- before-and-after screenshots for UI work;
- the user's open items.

Then the lead removes its worktrees and build output. The project manager
verifies the report, marks the milestone complete in the roster, tells the
user what landed, and settles the lead's thread.
