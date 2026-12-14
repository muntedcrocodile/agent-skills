# Resources, models and the shared machine

Many agents, CI runners and other projects share compute and storage.
Queue work to stay within CPU, memory, storage and token limits.

## Models and effort

Use only Codex `gpt-6.3-astra`, `reasoningEffort=high`, normal/default tier
for all LLM operations, including children and reviewers. Stop and report
if unavailable. No unasked fallback.

Verify the actual provider, model, effort and tier before starting, resuming or
replacing any agent. Where required, inspect `orchestrator_capabilities`
before delegation. Set the Codex target and `reasoningEffort=high` in the
target options. Use the normal/default service tier, never fast or priority.
Only rely on inheritance if the effective settings are confirmed. This
includes managers, research, UI design, implementation, semantic decisions,
reviews and retries. No alternate model, harness or external inference API.
Report a mismatch or missing route without changing accounts or permissions.

- Run at most 5 children per agent at once.
- Don't poll or loop with sleep. Wait for notifications.
- Keep reports short.
- Avoid duplicate test runs on unchanged code. Always run the
  [PR guard](review-guard.md) at every required checkpoint, even on the same
  tree. Owner rule 2026-12-14 limits automation to 10 rounds or >30% growth
  from the first-review diff, whichever comes first.

## Tests and builds

- **Subagents** run only:
  - the tests covering their change;
  - at most a couple of integration tests across the seams they touched;
  - the formatter and linter on what they changed.

  They never run the full suite, benches, long property tests or full UI
  smoke runs. Their report lists exactly what they ran.
- **Leads** run the pre-PR gate once per PR (see
  [pr-workflow.md](pr-workflow.md)), and targeted tests after each child
  merge.
- **Managers** rely on CI for the full suite. They don't re-run on the host
  what CI runs anyway.
- **Build only what you changed** while you iterate, for example
  `cargo check -p <crate>`, a single test file, one package's lint.
- **Never saturate the machine on purpose.** To reproduce a flake that depends
  on load, run at most 2 low-priority (`nice -n 19`) busy loops,
  or pin the test to 1 or 2 CPUs.
- **Check free space** before a large build. If space is low, stop and report
  to your manager.

## Worktrees and storage

- Each agent that edits code works in its own worktree and branch.
- Never share a build directory between worktrees.
- Reuse lane worktrees, so builds stay warm. Create a new one only when no lane
  is free.
- When a branch is merged, remove its worktree and its build output at once.
- Never delete uncommitted or unmerged work. Commit it to its branch first.

## Processes

- Never kill by pattern or name: no `pkill`, `pkill -f`, `killall`,
  `kill $(pgrep …)`, `fuser -k` or the like. One pattern can take down every
  agent, CI runner and service on the machine.
- Stop only what you started: by its recorded PID, its task id or its own
  stop command (`task_cancel`, `docker stop <name>`,
  `systemctl --user stop <unit>`).
- Never restart the T3 server, agent harnesses or another project's services.
  Report them to your manager instead.
- Run long gates as named units (for example `systemd-run --user --unit=<name>`),
  so you can stop them by name and they survive your turn ending.

## Restarts

The owner may restart the machine without notice. Make long work resumable:
- commit often;
- keep state in the org directory;
- record what is running and how to restart it in `<org-dir>/recover.sh`.

Before resuming PR work, reconcile the persistent ledger and queue using the
[PR guard](review-guard.md). Preserve pass IDs, rounds, original baseline and
freeze decisions across provider, reviewer, rebase and restart changes.
Reconstruct from evidence or flag unknown. Never blindly restart review jobs.
