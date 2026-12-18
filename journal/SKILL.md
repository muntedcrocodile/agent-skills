---
name: journal
description: This is a skill for how to manage a per-project journal of tracked items (bugs, follow-ups, ideas, questions, decisions, or anything worth recording) with statuses. Use when the user says to log, note, journal, or track something for later, to update or review journal items, or to share the journal or if an exisitng journal is present.
license: AGPL-3.0-only
---

# Project journal

A lightweight, per-project record of items with a status. What goes in it is up
to the user or the instructions that send you here: noticed bugs, follow-ups,
ideas, open questions, decisions, or progress notes. Record items briefly and carry
on with the current task unless told to act on them.

Every project's journal lives in one central journal service (SQLite behind a
small HTTP API, reachable on the tailnet). Change entries only through
`scripts/journal.py` (Python 3, standard library), resolving its path relative
to this SKILL.md, including through symlinks. It works out the project from the
directory it runs in (or `--project PATH`) and applies the rules below; the
service keeps each project's items strictly separate.

- A Git repository with a remote is identified by that remote (`origin`, else
  the first remote alphabetically), as `host/owner/repo`. Every clone and
  worktree of the same remote shares one journal.
- A Git repository without a remote is `local/<hostname>/<main worktree path>`;
  its linked worktrees share it.
- Any other directory is `local/<hostname>/<path>`.

Nothing is written to the checkout: no `.agent-journal/` directory, no Git
exclude entries and no local HTML.

## Setup

The client reads `JOURNAL_URL` (the service's base URL) and `JOURNAL_TOKEN` from
the environment, or else from `.env` beside this SKILL.md. Copy
[`.env.example`](.env.example) to `.env`, fill it in and `chmod 600` it; the file
must be a regular file you own, and Git ignores it. Environment variables take
precedence. If neither is set, the script says so and stops.

## Statuses

| Status | Meaning | Shown in |
| --- | --- | --- |
| `[TODO]` | Recorded, still to be dealt with. The default. | Active |
| `[DOING]` | Being worked on now. | Active |
| `[REOCCURED]` | Was `[DONE]` but came up again. Set automatically. | Active, first |
| `[DONE]` | Finished or resolved. | Collapsed **Done** section |
| `[IGNORED]` | The user chose to keep it on record but not act on it. Set only when the user asks. | Collapsed **Ignored** section |

## Add an item

1. Run `list` first. If the item is already there, reuse its key.
2. Add it with a short, stable key and a one-line title. Optionally add detail,
   a location (file and line, URL, or other reference), and one or more tags
   that say what kind of item it is. Say who you are with `--by` (below).

```bash
python3 /path/to/journal/scripts/journal.py list
python3 /path/to/journal/scripts/journal.py add --key retry-on-timeout \
  --title "Upload client gives up after one timeout" --tag bug \
  --where src/upload.py:88 --detail "Should retry with backoff before failing." \
  --by "2: Milestone F / implementation subagent"
python3 /path/to/journal/scripts/journal.py add --key cache-design \
  --title "Decide whether the cache is per-user or global" --tag question
```

`add` never creates a duplicate. If a matching key or title exists in this
project with any status except `[DONE]`, including `[IGNORED]`, it changes
nothing and reports the existing item, so ignored items stay quiet. If the match
is `[DONE]`, the item moves back to the active section as `[REOCCURED]`. New
items are `[TODO]` unless `--status DOING` or `--status DONE` fits better.
After a change the script prints the result and the project's live page URL.

## Update a status

```bash
python3 /path/to/journal/scripts/journal.py set retry-on-timeout DOING
python3 /path/to/journal/scripts/journal.py set retry-on-timeout DONE --note "Fixed in a1b2c3d"
# Only when the user says to ignore it:
python3 /path/to/journal/scripts/journal.py set cache-design IGNORED --note "User: not now"
```

`[DONE]` and `[IGNORED]` items move to their own sections, which start
collapsed. `list` omits them; use `list --all` to include them.

## Attribution

Every write records where it came from: host, OS user, working directory, Git
branch, worktree and commit, and known agent, thread and session ids from the
environment (never tokens, keys or other credentials). Add your own identity with
`--by LABEL` (or `JOURNAL_BY`): use your thread title and role, for example
`--by "1: Fleet manager"`. Subagents include their role, for example
`--by "2: Milestone F / review subagent"`. The page shows this on each item;
`list --origin` shows it in the terminal.

## Share the journal

The journal is a live page on the service; there is nothing to render or
publish. `path` prints the project's link:

```bash
python3 /path/to/journal/scripts/journal.py path
```

Return that URL as a Markdown link. The service's home page lists every
project's journal. The pages are tailnet-only, so never put secrets,
credentials, or private data in entries.

## When the service is unreachable

`add` and `set` still succeed: the change goes to a private local queue
(`~/.local/state/agent-journal/queue.jsonl`, or under `$XDG_STATE_HOME`) with
its original time and attribution, and the script prints
`queued <key>; the journal service is unreachable`. The next successful call
sends the queue first, in order. Queued changes the service refuses (for
example `set` on a key that does not exist) move to `rejected.jsonl` beside it.
`list` and `path` fail with an error while the service is down. A rejected
token is never queued: fix `JOURNAL_TOKEN`.

## Running the service

`scripts/journal_server.py` is the service (Python 3.11+, standard library). It
reads `JOURNAL_TOKEN` (required, at least 16 characters, for example from
`openssl rand -hex 32`), `JOURNAL_DB` (default
`~/.local/share/agent-journal/journal.db`), `JOURNAL_BIND` (default `127.0.0.1`)
and `JOURNAL_PORT` (default `8745`) from the environment or this skill's `.env`.
The JSON API under `/api/` needs `Authorization: Bearer <token>`; the HTML pages
(`/`, `/p/<project id>/`) and `/healthz` are read-only and need none, so expose
the service on the tailnet only, never through Funnel. A systemd user unit:

```ini
# ~/.config/systemd/user/agent-journal.service
[Unit]
Description=Agent journal service

[Service]
ExecStart=/usr/bin/python3 %h/path/to/agent-skills/journal/scripts/journal_server.py
Restart=on-failure

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload && systemctl --user enable --now agent-journal
loginctl enable-linger "$USER"   # keep it running without a login session
tailscale serve --bg --https=8445 http://127.0.0.1:8745
```

Clients then use `JOURNAL_URL=https://<machine>.<tailnet>.ts.net:8445`. Back up
with `python3 scripts/journal_server.py backup DEST`, which copies a consistent
snapshot while the service runs; schedule it with a timer or cron.

### Moving old journals in

Earlier versions kept `.agent-journal/journal.json` in each checkout.
`scripts/migrate_legacy.py` merges them into the service, idempotently, so it
can be re-run to pick up anything written to an old file after the switch:

```bash
python3 /path/to/journal/scripts/migrate_legacy.py diff /repo/.agent-journal/journal.json
python3 /path/to/journal/scripts/migrate_legacy.py import /repo/.agent-journal/journal.json
python3 /path/to/journal/scripts/migrate_legacy.py import-html /published/journal-x --project-id ID
```

`import-html` recovers a published page whose `journal.json` is gone; give it the
project id that `journal.py list` would use there (`--project-id`). Pages only
show history rows that had notes, so those imports are partial.
