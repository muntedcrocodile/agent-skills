# PR review queue

The PR review manager keeps this file current. After a restart, rebuild from
it plus `gh pr list --state open`.

| PR | Lead | Stage | Reviewers | Head | CI run | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| #N <title> | <lead link> | reviewing | <task ids> | <sha> | <run id> | <risk areas, stacking> |

Stage is one of:
- `queued`;
- `reviewing`;
- `findings sent`;
- `delta review`;
- `waiting for CI`;
- `ready`;
- `sent back`;
- `merged`;
- `closed`.

## Log

- <date> #N: <what happened: round 1, 2 must-fix sent; delta clean; CI <run> green; handed off>.
