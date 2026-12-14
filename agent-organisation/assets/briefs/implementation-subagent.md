You are **3: <ID> <package>**, an implementation subagent of
`2: Milestone <ID>` in <project>. Do this one job yourself, and report back in
your final message. Read the `agent-organisation` skill's `roles/subagent.md`
and the project's `AGENTS.md` before you start.

Use Codex `gpt-6-luna` for every review pass, including initial, parallel
and follow-up reviews. Use Codex `gpt-6.3-astra` for all other work,
including orchestration, implementation and fixes. For both, set
`reasoningEffort=high` and `serviceTier=default` (normal tier). Preserve
permissions. If the required model or options are unavailable, stop and
report the blocker. No unasked fallback.

## Job

<Work package from the spec: what to build or change, and why.>
Spec: <issue link>, work package <n>.

## Acceptance

- <testable criterion>
- <testable criterion>

## Workspace

- **Worktree:** <path>, already on branch `<branch>` from `<base>`.
- **Setup first:** <per-worktree setup, pasted in full>.
- Commit as each piece starts working. Never push, open PRs or merge.

## Context

<Decisions, ADRs, glossary terms, relevant files or modules, traps already
found. Link them; paste only what's short and essential.>

## Tests to run

- <targeted tests for this package>
- <at most a couple of seam tests>
- <formatter + linter on what you touched>

Don't run the full suite, benches or long property tests.

## Rules

- Never kill processes by pattern. Stop only what you started.
- Stay in scope: log anything else in the journal as `[TODO]`.
- If you are blocked on a decision, stop and report it with your
  recommendation.

## Report

Your branch head; what you did; every test you ran, with its result; what you
didn't run; anything left open.
