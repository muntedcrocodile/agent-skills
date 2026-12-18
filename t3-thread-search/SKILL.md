---
name: t3-thread-search
description: Search existing T3 Code threads thoroughly. A fast read-only pass over titles, projects, branches, dates and message text finds candidates, then live Jev grades them against the query and reports the cost. Use when you need to find an earlier thread, decision, report or discussion in T3 Code, or when the T3 thread search tool misses archived, settled or subagent threads.
license: AGPL-3.0-only
---

# T3 thread search

The runner searches every thread in the local T3 Code state, including
archived threads and subagent threads. It works in two stages:

1. **Candidates (deterministic, no model calls).** Opens T3's
   `statev2.sqlite` read-only and scores each thread on its title, branch,
   project and message text. Rare words count for more than common ones.
   Matches in the title, the whole query as a phrase, and messages that
   contain every word all rank higher. This stage takes a few seconds and
   costs nothing.
2. **Ranking (live Jev).** Sends the top candidates (24 by default), with
   their titles and short excerpts, to Jev. Jev grades each one on a 0–3
   Score rubric, from unrelated to mainly about the topic. Results are
   ordered by that grade, and weak matches are hidden. The cost is printed
   on every search.

## Run it

Use Python 3.10+ and resolve the script from this skill's directory:

```bash
python3 /path/to/t3-thread-search/scripts/t3_thread_search.py "CI cache guard"
```

Useful options:

| Option | Effect |
| --- | --- |
| `"quoted phrase"` in the query | Match the phrase as one term |
| `--project NAME` | Project id, name or workspace fragment; repeatable |
| `--since 7d` / `--until 2026-12-01` | Updated on or after / created on or before (date, ISO time or age `12h`, `7d`, `2w`) |
| `--role user` | Match only user (or `assistant`) messages |
| `--exclude-archived`, `--top-level-only` | Skip settled threads, or subagent threads |
| `--no-jev` | Stage 1 only: deterministic, offline, free |
| `--dry-run` | Build and validate the Jev requests, print them, send nothing |
| `--candidates N`, `--top N`, `--min-score S` | Candidates sent to Jev, results shown, lowest Jev grade kept (default 1.0) |
| `--json` | Machine-readable output, including excerpts, scores and cost |

An empty query with filters lists matching threads, newest first, without
calling Jev. So does a query made only of common words such as "what did
we do". The calling thread (`$T3CODE_THREAD_ID`) is skipped unless you
pass `--include-self`. Deleted threads are skipped unless you pass
`--include-deleted`.

Each result shows the thread id. Open a result with the T3 tools (for
example `t3_thread_read`) before you rely on it: the excerpts show why a
thread matched, not what it decided.

For a quick lookup among active threads, the built-in T3 `t3_thread_search`
tool is enough. Use this runner when you need to be thorough, for example
for older or archived threads, subagent threads or a ranked shortlist.

## Jev and cost

Stage 2 reuses the [jev](../jev/SKILL.md) skill's client and its key lookup:
`OPENROUTER_API_KEY` from the environment, otherwise the jev skill's own
`.env` (mode 0600). The runner finds the client beside this skill, or
through `--jev-client` or `T3_THREAD_SEARCH_JEV_CLIENT`. The key is sent
only as the request's authorization header. It is never printed or logged.

The cost line reports the requests, judgments, tokens and the cost that
OpenRouter returned. A typical search costs well under one US cent. If a
batch fails, the runner still shows the stage-1 order for the candidates
Jev did not grade, names the error and marks the cost as incomplete.
Exit status 3 means some Jev batches failed, and 2 means all of them did.
Exit status 1 is a setup error, such as a missing state file or key. Do not
rerun a failed search in a loop: a transport error may already have been
billed.

## Privacy and safety

- **Read-only.** The database is opened with `mode=ro` and
  `PRAGMA query_only`. Messages are read in short, bounded reads, so no
  long transaction blocks T3. Nothing is copied, cached or written.
- **Only message text.** SQLite's word prefilter runs over each stored
  message record. The runner then extracts and matches only the message's
  `text` field and the thread's metadata. It never extracts attachments,
  attachment context or tool output, and never opens T3's attachments
  folder.
- **Secrets are redacted** from everything printed or sent to Jev,
  including API keys, tokens, private keys, passwords, credentials in URLs
  and long opaque strings.
- **Built-in privacy denylist.** The runner always excludes particular
  threads and projects, matched by id or by workspace path. It also
  excludes every thread descended from a denied thread:
  - subagents and delegated children;
  - forks;
  - threads a denied thread launched, found by the sender of their first
    message.

  It also drops every message that a denied thread sent into an allowed
  thread, delivered as a child notification or completion, or that mentions
  a denied thread's id. These are all filtered out in SQL before any title or
  message text is read. A thread created while a search runs is skipped,
  because it was not checked against the denylist. The denylist is set in the
  script and can't be switched off. You can add exclusions in
  `~/.config/agent-skills/config.json` (or the file `AGENT_SKILLS_CONFIG`
  names):

  ```json
  {"t3-thread-search": {"exclude_threads": [], "exclude_projects": [], "exclude_workspaces": []}}
  ```

## Which state file

The runner uses `--db`, then `$T3_STATE_DB`. Otherwise it uses the T3 home
that contains the current working directory (`<home>/worktrees/...` →
`<home>/userdata/statev2.sqlite`). Failing that, it uses the most recently
written `statev2.sqlite` under `$T3CODE_HOME` or `~/.t3`. The output names
the file it read. The runner needs T3's v2 orchestration schema and exits
with `unsupported_state_schema` on an older one.

## Limits

- Only messages are searched; tool calls, command output and plans are not.
  This keeps a search to seconds on a large state file.
- Words of up to three letters (such as `ci` or `key`) match only as whole
  words. One- and two-letter words are left out of the message prefilter,
  so in messages they count only alongside a longer word. They still count
  in titles and branches.
- Case folding in the prefilter covers ASCII only, so `über` doesn't find
  `Über` in messages.
- Jev sees at most 3 excerpts of about 400 characters per thread. A thread
  that discusses the topic only outside those excerpts may be graded low.
  If a shortlist looks wrong, use `--min-score 0` to show every candidate.
