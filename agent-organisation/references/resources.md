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

Verify each route against the live catalog. Include the model and options
in every brief. Pass an explicit target on every delegation; never rely on
the manager's own model. Until 2026-12-22 16:11 AEDT the temporary override
above sends implementation, design and reviews to the last target below.
Reviews and audits:

```json
{"providerInstanceId":"codex","model":"gpt-6.2-sol","options":{"reasoningEffort":"xhigh","serviceTier":"default"}}
```

Implementation, fixes and design:

```json
{"providerInstanceId":"codex","model":"gpt-6.3-astra","options":{"reasoningEffort":"medium","serviceTier":"default"}}
```

Management roles, and any Codex role whose delegation fails on the OpenAI
usage limit (reviews may drop to effort medium):

```json
{"providerInstanceId":"claudeAgent","model":"claude-opus-5-5","options":{"effort":"high"}}
```

Recheck the selection on resume. Keep the existing permission and interaction modes.

- Run at most 5 children per agent at once.
- Don't poll or loop with sleep. Wait for notifications.
- Keep reports short.
- Don't re-run a gate on a tree that hasn't changed.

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
- **Keep agent app runs away from the user's data.** When an agent launches
  the product (smoke tests, perf probes, screenshots), it points every
  user-data location at a private scratch directory, for example
  `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME` and `XDG_CACHE_HOME`.
  Otherwise its logs, telemetry and recent files land in the user's own.
- **Lane caps.** When the machine is loaded, the project manager caps the
  concurrent build lanes per lead and lists the critical-path worktrees in
  the project's priority file. Leads stay within their cap.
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
