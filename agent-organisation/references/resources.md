# Resources, models and the shared machine

Many agents, CI runners and other projects share one machine and one
subscription. Total compute over time is effectively unlimited, so long runs
are fine. The binding limits are:
- CPU cores;
- memory;
- storage;
- tokens.

Size the work to these limits. Queue work rather than oversubscribe the
machine.

## Models and effort

Use the cheapest model that does the job well:

| Work | Model |
| --- | --- |
| Narrow mechanical edits with a clear acceptance test | the smallest capable model, or a model on a separate budget |
| Chores: inventories, renames, log digging | a small, fast model (e.g. Haiku) |
| Default implementation, research and review | a mid model (e.g. Sonnet) |
| Hard, cross-cutting or risky work; leads and managers | the strongest general model (e.g. Opus) |
| Premium models (e.g. Fable) | only where the user asked |

- Use medium effort by default, and high for hard tasks and for leads. Never
  use max unless the user asks.
- Run at most 3 children per agent at once.
- Don't poll or loop with sleep. Wait for notifications.
- Keep reports short.
- Don't re-run a gate on a tree that hasn't changed.

Check the live model list with `orchestrator_capabilities` before you choose.
Names change.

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
  on load, run at most 2 low-priority (`nice -n 19`) busy loops for a few
  minutes, or pin the test to 1 or 2 CPUs.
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

After a reboot, run the recovery steps, then restart what was lost.
