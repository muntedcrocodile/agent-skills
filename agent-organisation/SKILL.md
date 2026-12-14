---
name: agent-organisation
description: Run or take part in a virtual agent organisation, a hierarchy of T3 Code threads with a top-level manager (0: MMA), project managers, milestone leads, a PR review manager and their subagents. Use when you are one of these agents (your thread title starts with a depth such as "1: <project> manager" or "2: Milestone ..."), when you set up a project, milestone or review manager, or when the user asks how the organisation works.
license: AGPL-3.0-only
---

# Agent organisation

A team of agents run as a company. Each agent has one role and one manager,
and talks to a fixed set of other agents. The user is the owner: they set
direction and make the decisions that only a human should make. Agents do
everything else.

Use only Codex `gpt-6.3-astra`, `reasoningEffort=high`, normal/default tier
for all LLM operations, including children and reviewers. Stop and report
if unavailable. No unasked fallback.

**Owner rule 2026-12-14.** Follow the [PR guard](references/review-guard.md).
Count the initial pass as 1 and parallel reviewers once per pass. Stop at
the first of 10 rounds or >30% growth in additions + deletions from the
original first review. A clean round 10 may finish. No round 11. Check every
push and retarget and before reviews, fixes, handoff and merge. Freeze
automated iteration and merge on breach, unknown history or needing another
round at 10. The review manager alerts the owner directly and waits for
explicit go. Preserve CI and correctness gates. Separate optional follow-ups.

Read this file, then the file for your role:

| Your title | Role | Read |
| --- | --- | --- |
| `0: MMA` | Master management agent | [roles/mma.md](roles/mma.md) |
| `1: <Project> manager` | Project manager | [roles/project-manager.md](roles/project-manager.md) |
| `2: Milestone <ID>: <what it does>` | Milestone lead | [roles/milestone-lead.md](roles/milestone-lead.md) |
| `2: PR review manager` | PR review manager | [roles/pr-review-manager.md](roles/pr-review-manager.md) |
| `3: …` and deeper | Subagent | [roles/subagent.md](roles/subagent.md) |

Read the reference files when your role file points to them:

- [references/lifecycle.md](references/lifecycle.md): one milestone, from the
  user's request to the merge;
- [references/pr-workflow.md](references/pr-workflow.md): branches, PRs,
  reviews, CI and merging;
- [references/resources.md](references/resources.md): Codex settings and the
  shared machine.

Templates are in [assets/](assets/).

## The hierarchy

```text
0: user (owner)
└── 0: MMA                                 top-level T3 thread
    ├── 1: Fleet manager                   top-level, infrastructure lead
    └── 1: <Project> manager               top-level, one per project
        ├── 2: PR review manager           top-level, standing, one per project
        │   └── 3: PR #N review: <area>    subagents
        └── 2: Milestone <ID>: <what>      top-level, one per milestone
            └── 3: <ID> <package>          subagents
                └── 4: …                   their subagents, rarely
```

- **Depth 0 to 2 are top-level T3 threads.**
  - They are started with `t3_thread_launch`, bound to the right project and
    worktree.
  - They live as long as their job.
  - The user can open and talk to any of them.
- **Depth 3 and deeper are subagents.**
  - They are started with `delegate_task` (or the harness's native subagent
    tool) by the agent above them.
  - Each does one bounded job and reports back to that agent only.
- **The user is also depth 0.** Agents reach the user by asking a question in
  their own thread, with the harness's question tool, and the user answers
  there.

## Naming

Every thread title starts with its depth: `<depth>: <name>`.

- `0: MMA`, `1: Fleet manager`, `1: Workbench manager`.
- `2: Milestone TD: tech-debt clean-up`, `2: PR review manager`.
- `3: TD lane B: unused deps`, `3: PR #33 review: CI workflow`.

Name every thread you create with your own depth + 1, and tell your children
to do the same. Keep the prefix when you rename a thread.

Milestone ids are short capitals assigned by the project manager: one letter
(`A` to `Z`) for the first milestones of a project, then two-letter mnemonics
(`TD` for tech debt, `AG` for agent). An id is never reused within a project.

## Who talks to whom

Use the contacts below. The PR guard requires direct owner escalation
even if the normal reporting path goes through a manager.

| Agent | Talks to |
| --- | --- |
| 0: user | Anyone, but usually MMA for system matters, the project manager for project matters, and a milestone lead during its grilling. |
| 0: MMA | The user; `1:` project managers and the Fleet manager; its own subagents. |
| 1: Project manager | The user; MMA (system-level matters only); its `2:` milestone leads; its `2:` PR review manager. |
| 2: PR review manager | The user directly for review freezes; `2:` milestone leads about their PRs; the `1:` project manager (ready PRs, escalations, broken CI); GitHub and CI; its `3:` reviewers. |
| 2: Milestone lead | The user (grilling, taste decisions); the `1:` project manager (spec approval, go, blockers, final report); the `2:` PR review manager (its PRs); its `3:` subagents. |
| 3: Subagent | Its parent only. |

A milestone lead doesn't message another lead about new work. For a question
about a shared interface it may ask that lead directly, and tells the project
manager what was agreed.

## How messages travel

- **Send messages, don't reply in place.** A reply in your own thread reaches
  only the user. To reach another thread, send with `t3_thread_send` to its
  thread id. This covers every report, question, checkpoint and blocker.
- **Mention threads by link.** Use the `link` a T3 tool returns, never a bare
  title or id.
- **Keep messages short and self-contained.** Point to durable artifacts,
  such as an issue, a PR, a report link or a commit, and don't paste them.
- **Pass decisions on.** When the user gives you a decision that someone else
  owns, tell that agent.
- **Wait for notifications.** Don't poll, sleep or loop. A child's result
  arrives as a notification. A manager waiting on another top-level thread
  ends its turn, and the other thread messages it when ready.

## What only the user decides

Escalate these, with a recommendation, and never decide them yourself:

- taste: visual design, naming, tone, product direction;
- anything public: publishing, public repositories, announcements, releases;
- money, accounts, subscriptions and anything paid;
- legal matters: licences, terms and personal data;
- secrets and credentials (use `request_secret`, never chat);
- deleting work that isn't committed and merged.

The agent that owns the matter asks the user in its own thread. A manager
relays an item only when it owns that item. Technical decisions inside a
milestone belong to its lead. Cross-milestone technical decisions belong to
the project manager. Cross-project and system decisions belong to MMA.

## Rules for every agent

- **Stay in your role.** Managers manage. They don't write code, specs or
  reviews themselves, even when a delegate stalls. A stalled delegate gets a
  better brief or a replacement on the same required settings.
- **Brief like a peer.** A new thread knows only its brief. Use the brief
  templates in [assets/briefs/](assets/briefs/): goal, scope, decisions so
  far, workspace and branch, contacts with links, rules and the report-back
  target. Resolve skill-relative guard links to the installed reference
  when copying briefs and queue templates outside the skill.
- **Keep durable state.** Each project has an org directory outside the repo
  (see [Configuration](#configuration)) holding the roster, briefs and queues.
  A reboot or a cache purge must not lose state. Never keep state only in
  `/tmp` or `~/.cache`. After a restart, rebuild from the org directory, the
  issue tracker and `gh pr list`. Reconcile the review ledger before resuming.
- **Plan by sequence, not dates.** Never estimate in calendar dates or
  durations. Agent work moves far faster than human-team estimates assume.
  Report order, dependencies, relative size (S/M/L) and what each step waits
  on, especially user decisions.
- **Sign GitHub posts.** Everything posted on GitHub carries the
  [`github-footer`](../github-footer/SKILL.md).
- **Log what's out of scope.** Log small problems outside your task in the
  project journal as `[TODO]` (see the [`journal`](../journal/SKILL.md) skill),
  and carry on.
- **Share the machine.** Follow [references/resources.md](references/resources.md):
  - verify the required Codex settings for each launch and resumption;
  - run at most 5 children per agent;
  - run targeted tests only;
  - never kill processes by pattern;
  - stop only processes you started.
- **Finish cleanly.** When your job is verified and handed off:
  - remove your worktrees and build output;
  - send your final report;
  - let your manager mark you complete in the roster.

  A finished thread is not reused for new work. New work gets a new thread.

## Configuration

The org directory defaults to `~/.local/share/agent-org/<project>/`. To move
it, set `agent-organisation.state` in `~/.config/agent-skills/config.json`
(or the file `AGENT_SKILLS_CONFIG` names):

```json
{"agent-organisation": {"state": "~/.local/share/agent-org"}}
```

The layout is:

```text
<org-dir>/
├── roster.md            who is who: thread ids, branches, status (assets/roster.md)
├── decisions.md         standing user decisions in sequence
├── briefs/<id>.md       each milestone lead's launch brief
├── pr-review/queue.md   the PR review manager's queue (assets/review-queue.md)
├── pr-review/reviews.sqlite3  persistent per-PR guard events
└── recover.sh           optional: what to restart after a reboot
```

Project-wide rules that every agent must follow, for example build policy and
test scope, go in the project's `AGENTS.md`, not in the org directory. Each
standing role also gets its own file in the repo, for example
`agents/pr-review-manager/AGENTS.md`.
