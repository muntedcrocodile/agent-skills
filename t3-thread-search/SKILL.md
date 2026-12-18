---
name: t3-thread-search
description: Search existing T3 Code threads thoroughly. A fast read-only pass over titles, projects, branches, dates and message text, and optionally the commands agents ran and their output, finds candidates, then live Jev grades them against the query and reports the cost. Use when you need to find an earlier thread, decision, report or discussion in T3 Code, to find which thread ran a command, or when the T3 thread search tool misses archived, settled or subagent threads.
license: AGPL-3.0-only
---

# T3 thread search

The runner searches every thread in the local T3 Code state, including
archived threads and subagent threads. It works in two stages:

1. **Candidates (deterministic, no model calls).** Opens T3's
   `statev2.sqlite` read-only and scores each thread on its title, branch,
   project and message text, plus, with `--commands` or `--outputs`, its
   tool calls. Rare words count for more than common ones.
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
| `--role user` | Match only user (or `assistant`) messages; tool calls are not filtered by role |
| `--commands` | Also search the commands agents ran: shell commands, tool names and arguments, edited file paths, web queries |
| `--outputs` | Also search tool output: command output, tool results, edit diffs, web results |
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

### Commands and output

`--commands` and `--outputs` are off by default; use either or both. To
find which thread ran a command:

```bash
python3 /path/to/t3-thread-search/scripts/t3_thread_search.py \
  "curl 127.0.0.1:9100" --commands --since 3d --candidates 8
```

Results then also show the matching calls (`$` for a command, `=>` for
output, with the tool's name), and Jev sees them as `tool_excerpts`. Leave
the query's words unquoted: a quoted phrase must appear exactly as typed,
so `"curl 127.0.0.1:9100"` would miss `curl -s 127.0.0.1:9100`.

Tool calls come from T3's own record, the `turn_items` table in
`statev2.sqlite`. Each call there carries the id of the T3 thread that made
it, so every match maps to exactly one thread, with its title, project and
a `t3-thread://` link. It covers Claude, Codex and OpenCode threads alike,
including tool calls made inside a Claude subagent. The provider transcripts
(`~/.claude/projects`, `~/.codex/sessions`) are never opened. Sessions
started outside T3 can't be mapped to a thread, so they are never searched.

**Cost and speed.** Tool calls make up most of the state file (several GB
on a busy machine), so searching them is slower than searching messages.
Before anything is read, every record of every eligible thread is checked
for taint (see Privacy). With a filter that leaves less than half the
records (`--since`, `--project`, `--top-level-only`, `--exclude-archived`),
the runner reads only those threads' records through T3's thread index.
Otherwise it scans the whole table in short reads, which takes minutes on
this machine with a cold disk cache. Narrow with `--since` or `--project`
when you can. Jev's cost doesn't change much: each candidate adds at most 3
snippets of 300 characters.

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
- **Only message text unless you ask.** SQLite's word prefilter runs over
  each stored message record. The runner then extracts and matches only the
  message's `text` field and the thread's metadata. It never extracts
  attachments or attachment context, and never opens T3's attachments
  folder. Tool calls are read only with `--commands` or `--outputs`.
- **Tool calls.** The runner matches only these turn-item types:
  `command_execution`, `dynamic_tool`, `file_change`, `web_search` and
  `file_search`. It never extracts reasoning, plans or secret requests. From
  each call it extracts only the command side (`--commands`) or the result
  side (`--outputs`). It skips image and binary parts. A command or output
  is capped at 100,000 characters before matching, cut at a word edge so no
  partial secret is left behind. Each snippet is at most 300 characters,
  with at most 3 per thread in the output and in what is sent to Jev.
- **Credential reads are withheld.** When a call reads a credential store
  or dumps the environment, its output is never matched, printed or sent.
  Examples:
  - credential files: `.env*`, `.netrc`, `.git-credentials`, `*.pem` or
    `*.key`, `id_*` SSH keys, `*token*.txt` or `.json`, `secrets.y*ml`;
  - credential folders: `auth/`, `secrets/`, `.ssh/`, `.gnupg/`;
  - tool logins: `~/.claude/.credentials.json`, `~/.codex/auth.json`,
    `gh/hosts.yml`, `gh auth token`, `~/.docker/config.json`,
    `~/.kube/config`;
  - environment dumps: `env`, `printenv`, `echo $VAR`, `os.environ`,
    `process.env`, `/proc/*/environ`;
  - secret tools: `pass show`, `gpg -d`, `request_secret`.

  The redacted command stays searchable. The stats count withheld outputs.
- **Secrets are redacted** from everything printed or sent to Jev. This
  covers:
  - API keys and tokens: OpenAI-style, GitHub, GitLab, Slack, AWS, Google,
    Stripe, Hugging Face, npm, Tailscale, Matrix and JWTs;
  - private-key blocks;
  - passwords and other secrets in `name=value`, `name: value`,
    `"name": value` and escaped `{\"name\":\"value\"}` forms, including
    `pass:` and opaque `*key=` values;
  - `KEY=value` environment variables whose name ends in a credential word;
  - HTTP `Authorization`, `Cookie` and `X-Api-Key` headers, and bare
    `Basic <base64>` credentials;
  - `--password` and `--token` flags, `mysql -p<password>`, and
    `curl -u user:pass`;
  - credentials in URLs (the scheme is kept);
  - bare hex strings of 32 or more characters, other than T3 thread ids.
    This also blanks full git SHAs.
  - long opaque strings.

  The whole text is redacted before an excerpt is cut from it.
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
  message text is read.

  A thread whose recorded history ever placed it in a denied project is
  denied too. This covers a `thread.created` or metadata event naming the
  project, T3's legacy thread table, and a project whose workspace was ever
  under a denied root. Lineage is worked out from ids, parent links and
  match flags only. No title or text of a denied thread is loaded.

- **Indirect copies are handled by tainting.** An allowed thread can still
  hold denied content. Its agent may have read a denied folder, or a store
  holding copies of every thread, or been sent content by a denied thread.
  Such a thread is **tainted** and left out of the results entirely: its
  title, messages and tool calls are never shown or sent to Jev. A thread
  is tainted when any of its records (tool calls, messages, reasoning)
  names any of these:
  - a denied thread or project id, in any form: plain, %-encoded or
    double-encoded, or just its uuid or hash (such as a `t3_thread_read` of
    a denied thread);
  - a denied workspace path, absolute, home-relative (`~/`, `$HOME/`,
    `Documents/...`), relative to its parent (`Relationship/...`) or in
    Claude's dashed project-folder form
    (`-home-user-Documents-Relationship`);
  - a T3 worktree of a denied project (`worktrees/<Project>-...`), or a
    denied thread's worktree path;
  - a store that holds copies of other threads: T3's `statev2.sqlite`,
    `userdata/logs` and `userdata/attachments`, Claude's `.claude/projects`
    and history, Codex's `.codex/sessions` and history, or OpenCode's
    `.local/share/opencode`.

  A thread is also tainted if it received a message from a denied or
  unknown thread (a sent message, child notification or completion, or any
  mention of a denied id), or a context transfer from one. The whole thread
  is tainted, not just the one call. Claude's shell keeps its working
  directory between calls, so after `cd ~/Documents/Relationship` a plain
  `cat notes.md` is a copy too. Taint errs towards leaving threads out:
  any thread that so much as mentions a denied path is left out.

  How taint is checked:
  - **With `--commands` or `--outputs`,** every eligible thread is checked
    before anything is read. SQL returns only ids and a match flag for each
    record. Tainted threads' messages and calls are never read; their titles
    are listed with the rest but never shown. Matching calls are then read
    and checked again in SQL.
  - **Without them,** threads that received denied content are dropped
    before messages are read. The top candidates are then checked in rank
    order through T3's thread index until enough clean ones are found.
    Tainted threads' messages may be read in this mode, but they never
    reach the output or Jev.

  Calls whose thread is missing from T3's thread table can't be checked, so
  they are counted ("unmapped tool calls skipped unread") and never read. A
  thread created while a search runs is skipped, because it was not checked
  against the denylist. The denylist is set in the script and can't be
  switched off. You can add exclusions in `~/.config/agent-skills/config.json`
  (or the file `AGENT_SKILLS_CONFIG` names):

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

- By default only messages are searched. Add `--commands` or `--outputs` for
  tool calls; plans and reasoning are never searched.
- Taint matches text. A thread that reaches a denied folder without ever
  naming it in one of those forms is not caught. One example is a shell
  variable built from parts, such as `d=Rel; cd ~/Documents/${d}ationship`.
  T3 may also shorten very long tool output in its own record, so a match
  that would fall in the dropped part isn't found.
- Words of up to three letters (such as `ci` or `key`) match only as whole
  words. One- and two-letter words are left out of the message prefilter,
  so in messages they count only alongside a longer word. They still count
  in titles and branches.
- Case folding in the prefilter covers ASCII only, so `über` doesn't find
  `Über` in messages.
- Jev sees at most 3 excerpts of about 400 characters per thread. A thread
  that discusses the topic only outside those excerpts may be graded low.
  If a shortlist looks wrong, use `--min-score 0` to show every candidate.
