#!/usr/bin/env python3
"""Central journal service: one SQLite database holding every project's journal, with a
token-protected JSON API under /api/ and live, read-only HTML pages."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hmac
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import signal
import socket
import sqlite3
import sys
import threading
import traceback
from urllib.parse import parse_qs, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from journal import (ADD_STATUSES, COLLAPSED, LIMITS, MAX_TAGS, SERVICE_HEADER, STATUSES, ConfigError,  # noqa: E402
                     encode_project, harness_ids, setting, slug, validate_project_id)

TEMPLATE = Path(__file__).resolve().parents[1] / "assets/journal.html"
ACTIVE_ORDER = {"REOCCURED": 0, "DOING": 1, "TODO": 2}
DEFAULT_BIND = "127.0.0.1"
DEFAULT_PORT = 8745
DEFAULT_DB = "~/.local/share/agent-journal/journal.db"
CONFIG = ("JOURNAL_DB", "JOURNAL_BIND", "JOURNAL_PORT", "JOURNAL_TOKEN", "JOURNAL_PUBLIC_HOST")
LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]")
MIN_TOKEN = 16
MAX_BODY = 1024 * 1024
MAX_IMPORT_BODY = 16 * 1024 * 1024
MAX_IMPORT_ENTRIES = 1000
MAX_HISTORY = 10000
ORIGIN_FIELDS = ("by", "host", "user", "cwd", "worktree", "branch", "commit", "parent", "migrated_from")
DEFAULT_REOCCUR_NOTE = "Encountered again after being marked DONE"

MIGRATIONS: list[tuple[int, list[str]]] = [
    (1, [
        """CREATE TABLE projects (
            id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            created TEXT NOT NULL,
            updated TEXT NOT NULL)""",
        f"""CREATE TABLE entries (
            id INTEGER PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            key TEXT NOT NULL,
            title TEXT NOT NULL,
            title_slug TEXT NOT NULL,
            detail TEXT NOT NULL DEFAULT '',
            location TEXT NOT NULL DEFAULT '',
            tags TEXT NOT NULL DEFAULT '[]',
            status TEXT NOT NULL CHECK (status IN {STATUSES!r}),
            created TEXT NOT NULL,
            updated TEXT NOT NULL,
            occurrences INTEGER NOT NULL DEFAULT 1,
            origin TEXT NOT NULL DEFAULT '{{}}',
            UNIQUE (project_id, key))""",
        "CREATE INDEX entries_title ON entries (project_id, title_slug)",
        f"""CREATE TABLE history (
            id INTEGER PRIMARY KEY,
            entry_id INTEGER NOT NULL REFERENCES entries(id),
            project_id TEXT NOT NULL REFERENCES projects(id),
            at TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN {STATUSES!r}),
            note TEXT,
            origin TEXT NOT NULL DEFAULT '{{}}',
            request_id TEXT,
            recorded TEXT NOT NULL)""",
        "CREATE INDEX history_entry ON history (entry_id, at)",
        "CREATE UNIQUE INDEX history_request ON history (project_id, request_id) WHERE request_id IS NOT NULL",
    ]),
]


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, headers: dict | None = None) -> None:
        super().__init__(message)
        self.status, self.code, self.message, self.headers = status, code, message, headers or {}


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# --- Database ----------------------------------------------------------------

def connect(path: str | Path) -> sqlite3.Connection:
    connection = sqlite3.connect(str(path), timeout=30, isolation_level=None, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    return connection


def init_db(path: str | Path) -> int:
    """Create or upgrade the schema; returns the schema version."""
    connection = connect(path)
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied TEXT NOT NULL)")
        connection.execute("BEGIN IMMEDIATE")
        try:
            current = connection.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()[0]
            for version, statements in MIGRATIONS:
                if version > current:
                    for statement in statements:
                        connection.execute(statement)
                    connection.execute("INSERT INTO schema_migrations VALUES (?, ?)", (version, now()))
                    current = version
            connection.execute("COMMIT")
        except BaseException:
            connection.execute("ROLLBACK")
            raise
        return current
    finally:
        connection.close()


# --- Validation --------------------------------------------------------------

def text(data: dict, name: str, required: bool = False) -> str:
    value = data.get(name)
    if value is None:
        if required:
            raise ApiError(400, "missing_field", f"{name} is required.")
        return ""
    if not isinstance(value, str) or "\x00" in value:
        raise ApiError(400, "invalid_field", f"{name} must be a string.")
    if len(value) > LIMITS[name]:
        raise ApiError(400, "field_too_long", f"{name} is longer than {LIMITS[name]} characters.")
    if required and not value.strip():
        raise ApiError(400, "missing_field", f"{name} is required.")
    return value


def status(value, allowed: tuple[str, ...], default: str | None = None) -> str:
    if value is None and default:
        return default
    if value not in allowed:
        raise ApiError(400, "invalid_status", f"status must be one of {', '.join(allowed)}.")
    return value


def timestamp(value, name: str = "at") -> str:
    if not isinstance(value, str) or len(value) > 64:
        raise ApiError(400, "invalid_field", f"{name} must be an ISO 8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    except (ValueError, OverflowError):
        raise ApiError(400, "invalid_field", f"{name} must be an ISO 8601 timestamp.") from None


def request_time(data: dict) -> str:
    """Queued writes carry their original time; never accept one from the future."""
    current = now()
    return min(timestamp(data["at"]), current) if data.get("at") is not None else current


def tag_list(value) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_TAGS:
        raise ApiError(400, "invalid_field", f"tags must be a list of at most {MAX_TAGS} strings.")
    if any(not isinstance(tag, str) or len(tag) > LIMITS["tag"] for tag in value):
        raise ApiError(400, "invalid_field", "each tag must be a short string.")
    return [slug(tag) for tag in value]


def clean_origin(value) -> dict:
    """Keep only known attribution fields; harness ids pass the client's secret filter again."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ApiError(400, "invalid_field", "origin must be an object.")
    origin = {name: value[name][:1024] for name in ORIGIN_FIELDS if isinstance(value.get(name), str) and value[name]}
    env = value.get("env")
    if isinstance(env, dict):
        ids = harness_ids({k: v for k, v in env.items() if isinstance(k, str) and isinstance(v, str) and len(k) <= 100})
        if ids:
            origin["env"] = ids
    return origin


def decode_project(segments: list[str]) -> str:
    """Each raw path segment is one id segment; an encoded '/' or a '.'/'..' segment is refused."""
    if not segments:
        raise ApiError(400, "invalid_project", "Missing project id.")
    parts = []
    for segment in segments:
        try:
            part = unquote(segment, errors="strict")
        except UnicodeDecodeError:
            raise ApiError(400, "invalid_project", "Invalid project id.") from None
        if "/" in part:
            raise ApiError(400, "invalid_project", "Invalid project id.")
        parts.append(part)
    try:
        return validate_project_id("/".join(parts))
    except ValueError:
        raise ApiError(400, "invalid_project", "Invalid project id.") from None


# --- Journal operations (every query is scoped by project id) -----------------

def ensure_project(connection: sqlite3.Connection, project: str, name: str, at: str) -> None:
    connection.execute(
        "INSERT INTO projects (id, display_name, created, updated) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (id) DO UPDATE SET updated = MAX(updated, excluded.updated)",
        (project, name or project.rsplit("/", 1)[-1], at, at))


def find_entry(connection: sqlite3.Connection, project: str, key: str, title: str | None = None):
    if title is None:
        return connection.execute("SELECT * FROM entries WHERE project_id = ? AND key = ?", (project, slug(key))).fetchone()
    return connection.execute(
        "SELECT * FROM entries WHERE project_id = ? AND (key = ? OR title_slug = ?) ORDER BY id LIMIT 1",
        (project, slug(key), slug(title))).fetchone()


def refresh(connection: sqlite3.Connection, entry_id: int) -> None:
    """Status and updated always follow the latest history row by time."""
    latest = connection.execute("SELECT at, status FROM history WHERE entry_id = ? ORDER BY at DESC, id DESC LIMIT 1",
                                (entry_id,)).fetchone()
    connection.execute("UPDATE entries SET status = ?, updated = ? WHERE id = ?", (latest["status"], latest["at"], entry_id))


def record(connection: sqlite3.Connection, project: str, entry_id: int, state: str, note: str | None, at: str,
           origin: dict, request_id: str | None = None) -> None:
    connection.execute(
        "INSERT INTO history (entry_id, project_id, at, status, note, origin, request_id, recorded) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (entry_id, project, at, state, note or None, json.dumps(origin, sort_keys=True), request_id or None, now()))
    refresh(connection, entry_id)


def replayed(connection: sqlite3.Connection, project: str, request_id: str) -> str | None:
    """A queued write that already reached the service before its response was lost."""
    if not request_id:
        return None
    row = connection.execute("SELECT e.key FROM history h JOIN entries e ON e.id = h.entry_id "
                             "WHERE h.project_id = ? AND h.request_id = ? AND e.project_id = ?",
                             (project, request_id, project)).fetchone()
    return row["key"] if row else None


def add(connection: sqlite3.Connection, project: str, data: dict) -> dict:
    key, title = slug(text(data, "key", required=True)), text(data, "title", required=True)
    detail, where, note = text(data, "detail"), text(data, "where"), text(data, "note") or None
    state = status(data.get("status"), ADD_STATUSES, "TODO")
    tags, origin, at = tag_list(data.get("tags")), clean_origin(data.get("origin")), request_time(data)
    request_id = text(data, "request_id")
    if (seen := replayed(connection, project, request_id)):
        return {"message": f"already recorded {seen}", "key": seen, "result": "duplicate"}
    existing = find_entry(connection, project, key, title)
    if existing is None:
        ensure_project(connection, project, text(data, "display_name"), at)
        cursor = connection.execute(
            "INSERT INTO entries (project_id, key, title, title_slug, detail, location, tags, status, created, updated, "
            "occurrences, origin) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)",
            (project, key, title, slug(title), detail, where, json.dumps(tags), state, at, at,
             json.dumps(origin, sort_keys=True)))
        record(connection, project, cursor.lastrowid, state, note, at, origin, request_id)
        return {"message": f"added {key} [{state}]", "key": key, "result": "added"}
    if existing["status"] != "DONE":
        return {"message": f"exists {existing['key']} [{existing['status']}]; not added again",
                "key": existing["key"], "result": "exists"}
    ensure_project(connection, project, text(data, "display_name"), at)
    connection.execute("UPDATE entries SET occurrences = occurrences + 1, detail = CASE WHEN ? != '' THEN ? ELSE detail END, "
                       "location = CASE WHEN ? != '' THEN ? ELSE location END WHERE id = ?",
                       (detail, detail, where, where, existing["id"]))
    record(connection, project, existing["id"], "REOCCURED", note or DEFAULT_REOCCUR_NOTE, at, origin, request_id)
    return {"message": f"reoccured {existing['key']} [REOCCURED]", "key": existing["key"], "result": "reoccured"}


def set_status(connection: sqlite3.Connection, project: str, data: dict) -> dict:
    key = slug(text(data, "key", required=True))
    state = status(data.get("status"), STATUSES)
    note, origin, at = text(data, "note") or None, clean_origin(data.get("origin")), request_time(data)
    request_id = text(data, "request_id")
    if (seen := replayed(connection, project, request_id)):
        return {"message": f"already recorded {seen}", "key": seen, "result": "duplicate"}
    entry = find_entry(connection, project, key)
    if entry is None:
        raise ApiError(404, "not_found", f"No journal entry with key {key!r}; run list to see keys.")
    ensure_project(connection, project, text(data, "display_name"), at)
    record(connection, project, entry["id"], state, note, at, origin, request_id)
    return {"message": f"set {entry['key']} [{state}]", "key": entry["key"], "result": "set"}


def origin_summary(origin: dict) -> str:
    if origin.get("migrated_from"):
        return f"migrated from {origin['migrated_from']}" + (f" by {origin['by']}" if origin.get("by") else "")
    env = origin.get("env") or {}
    thread = (env.get("T3CODE_THREAD_ID")
              or next((v for k, v in env.items() if k.startswith("CODEX_") and "THREAD" in k), None)
              or env.get("CLAUDE_CODE_SESSION_ID")
              or next((v for k, v in env.items() if k.startswith(("CODEX_", "OPENCODE"))), None))
    parts = []
    if origin.get("by"):
        parts.append(f"by {origin['by']}")
    if thread:
        parts.append(f"thread {thread}")
    if origin.get("host"):
        parts.append(f"on {origin['host']}")
    if origin.get("branch"):
        parts.append(f"branch {origin['branch']}")
    return " · ".join(parts)


def list_entries(connection: sqlite3.Connection, project: str, include_all: bool = True) -> list[dict]:
    history: dict[int, list[dict]] = {}
    for row in connection.execute("SELECT * FROM history WHERE project_id = ? ORDER BY at, id", (project,)):
        item = {"at": row["at"], "status": row["status"], "origin": json.loads(row["origin"])}
        if row["note"]:
            item["note"] = row["note"]
        history.setdefault(row["entry_id"], []).append(item)
    entries = []
    for row in connection.execute("SELECT * FROM entries WHERE project_id = ? ORDER BY id", (project,)):
        if not include_all and row["status"] in COLLAPSED:
            continue
        rows = history.get(row["id"], [])
        last = rows[-1]["origin"] if rows else json.loads(row["origin"])
        entries.append({
            "key": row["key"], "title": row["title"], "detail": row["detail"], "where": row["location"],
            "tags": json.loads(row["tags"]), "status": row["status"], "created": row["created"],
            "updated": row["updated"], "occurrences": row["occurrences"], "origin": json.loads(row["origin"]),
            "history": rows, "last_origin": last, "origin_summary": origin_summary(last)})
    return entries


def project_info(connection: sqlite3.Connection, project: str) -> dict:
    row = connection.execute("SELECT * FROM projects WHERE id = ?", (project,)).fetchone()
    counts = {r["status"]: r["n"] for r in connection.execute(
        "SELECT status, COUNT(*) AS n FROM entries WHERE project_id = ? GROUP BY status", (project,))}
    return {"project_id": project, "exists": row is not None,
            "display_name": row["display_name"] if row else None, "counts": counts}


# --- Legacy import -----------------------------------------------------------

def legacy_entry(raw) -> dict:
    if not isinstance(raw, dict):
        raise ApiError(400, "invalid_entry", "Each entry must be an object.")
    key = slug(text(raw, "key", required=True))
    try:
        entry = {"key": key, "title": text(raw, "title", required=True), "detail": text(raw, "detail"),
                 "where": text(raw, "where"), "tags": tag_list(raw.get("tags")),
                 "created": timestamp(raw["created"], "created") if raw.get("created") else None,
                 "updated": timestamp(raw["updated"], "updated") if raw.get("updated") else None}
        state = status(raw.get("status"), STATUSES, "TODO")
        occurrences = raw.get("occurrences", 1)
        if type(occurrences) is not int or not 1 <= occurrences <= 1_000_000:
            raise ApiError(400, "invalid_field", "occurrences must be a positive integer.")
        rows, seen = [], set()
        history = raw.get("history") or []
        if not isinstance(history, list) or len(history) > MAX_HISTORY:
            raise ApiError(400, "invalid_field", "history must be a list.")
        for item in history:
            if not isinstance(item, dict):
                raise ApiError(400, "invalid_field", "history rows must be objects.")
            row = (timestamp(item.get("at")), status(item.get("status"), STATUSES), text(item, "note") or None)
            if (row[0], row[1], row[2] or "") not in seen:
                seen.add((row[0], row[1], row[2] or ""))
                rows.append(row)
    except ApiError as error:
        raise ApiError(error.status, error.code, f"entry {key}: {error.message}") from None
    if not rows:
        rows.append((entry["updated"] or entry["created"] or now(), state, None))
    latest = sorted(rows, key=lambda row: row[0])[-1]
    if raw.get("status") is not None and latest[1] != state:
        # The entry's own status is newer than its history says; keep it as a final row.
        rows.append((max(entry["updated"] or latest[0], latest[0]), state, None))
    entry["history"], entry["occurrences"] = rows, occurrences
    entry["created"] = min(entry["created"] or rows[0][0], *(row[0] for row in rows))
    return entry


def merge_entry(connection: sqlite3.Connection, project: str, name: str, legacy: dict, origin: dict) -> tuple[str, dict]:
    origin_json = json.dumps(origin, sort_keys=True)
    existing = find_entry(connection, project, legacy["key"])
    if existing is None:
        first = min(row[0] for row in legacy["history"])
        ensure_project(connection, project, name, now())
        cursor = connection.execute(
            "INSERT INTO entries (project_id, key, title, title_slug, detail, location, tags, status, created, updated, "
            "occurrences, origin) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (project, legacy["key"], legacy["title"], slug(legacy["title"]), legacy["detail"], legacy["where"],
             json.dumps(legacy["tags"]), legacy["history"][-1][1], legacy["created"], first, legacy["occurrences"],
             origin_json))
        for at, state, note in legacy["history"]:
            record(connection, project, cursor.lastrowid, state, note, at, origin)
        final = connection.execute("SELECT status FROM entries WHERE id = ?", (cursor.lastrowid,)).fetchone()["status"]
        return "added", {"key": legacy["key"], "title": legacy["title"], "status": final,
                         "history": [list(row) for row in legacy["history"]]}
    have = {(r["at"], r["status"], r["note"] or "") for r in connection.execute(
        "SELECT at, status, note FROM history WHERE entry_id = ? AND project_id = ?", (existing["id"], project))}
    new_rows = [row for row in legacy["history"] if (row[0], row[1], row[2] or "") not in have]
    changes: dict = {}
    if legacy["created"] < existing["created"]:
        changes["created"] = legacy["created"]
    if legacy["occurrences"] > existing["occurrences"]:
        changes["occurrences"] = legacy["occurrences"]
    tags = json.loads(existing["tags"])
    merged = tags + [tag for tag in legacy["tags"] if tag not in tags]
    if merged != tags:
        changes["tags"] = json.dumps(merged)
    # Text fields follow whichever side was written last.
    if legacy["updated"] and legacy["updated"] > existing["updated"]:
        for field, column in (("title", "title"), ("detail", "detail"), ("where", "location")):
            if legacy[field] and legacy[field] != existing[column]:
                changes[column] = legacy[field]
        if "title" in changes:
            changes["title_slug"] = slug(changes["title"])
    if not new_rows and not changes:
        return "unchanged", {"key": legacy["key"]}
    ensure_project(connection, project, name, now())
    if changes:
        assignments = ", ".join(f"{column} = ?" for column in changes)
        connection.execute(f"UPDATE entries SET {assignments} WHERE id = ?", (*changes.values(), existing["id"]))
    for at, state, note in new_rows:
        record(connection, project, existing["id"], state, note, at, origin)
    return "updated", {"key": legacy["key"], "title": legacy["title"], "history": [list(row) for row in new_rows],
                       "fields": sorted(c for c in changes if c != "title_slug")}


def import_entries(connection: sqlite3.Connection, project: str, data: dict) -> dict:
    entries = data.get("entries")
    if not isinstance(entries, list) or len(entries) > MAX_IMPORT_ENTRIES:
        raise ApiError(400, "invalid_field", f"entries must be a list of at most {MAX_IMPORT_ENTRIES} entries.")
    origin = clean_origin(data.get("origin"))
    name = text(data, "display_name")
    report: dict = {"added": [], "updated": [], "unchanged": 0}
    for raw in entries:
        outcome, detail = merge_entry(connection, project, name, legacy_entry(raw), origin)
        if outcome == "unchanged":
            report["unchanged"] += 1
        else:
            report[outcome].append(detail)
    report["message"] = (f"{len(report['added'])} added, {len(report['updated'])} updated, "
                         f"{report['unchanged']} unchanged")
    return report


# --- HTML --------------------------------------------------------------------

def card(entry: dict) -> str:
    status_name = entry["status"]
    escape = html.escape
    parts = [f'<article class="item s-{status_name.lower()}">',
             f'<header><span class="badge s-{status_name.lower()}">[{status_name}]</span> <h3>{escape(entry["title"])}</h3></header>']
    if entry.get("detail"):
        parts.append(f'<p>{escape(entry["detail"])}</p>')
    meta = [f'<code>{escape(entry["key"])}</code>']
    meta.extend(f'<span class="tag">{escape(tag)}</span>' for tag in entry.get("tags", []))
    if entry.get("where"):
        meta.append(f'<code>{escape(entry["where"])}</code>')
    if entry.get("occurrences", 1) > 1:
        meta.append(f'seen {entry["occurrences"]}×')
    meta.append(f'updated <time>{escape(entry["updated"])}</time>')
    parts.append(f'<p class="meta">{" · ".join(meta)}</p>')
    if entry.get("origin_summary"):
        parts.append(f'<p class="origin">{escape(entry["origin_summary"])}</p>')
    notes = [h for h in entry.get("history", []) if h.get("note")]
    if notes:
        items = []
        for row in notes:
            who = row["origin"].get("by") or row["origin"].get("host") or ""
            suffix = f' <span class="origin">— {escape(who)}</span>' if who else ""
            items.append(f'<li><time>{escape(row["at"])}</time> [{escape(row["status"])}] {escape(row["note"])}{suffix}</li>')
        parts.append(f'<ul class="notes">{"".join(items)}</ul>')
    parts.append("</article>")
    return "\n".join(parts)


def counts_html(counts: dict) -> str:
    return " ".join(f'<span class="badge s-{s.lower()}">{s} {counts[s]}</span>' for s in STATUSES if counts.get(s))


def fill(template: str, values: dict) -> str:
    # One pass, so text inside entries can never be treated as a placeholder.
    return re.sub(r"\{\{(\w+)\}\}", lambda match: values.get(match.group(1), match.group(0)), template)


def project_page(connection: sqlite3.Connection, project: str) -> str | None:
    row = connection.execute("SELECT * FROM projects WHERE id = ?", (project,)).fetchone()
    if row is None:
        return None
    entries = list_entries(connection, project)
    # Group by status priority; newest first within each status.
    newest = sorted(entries, key=lambda e: e["updated"], reverse=True)
    active = sorted((e for e in newest if e["status"] not in COLLAPSED), key=lambda e: ACTIVE_ORDER.get(e["status"], 9))
    done = [e for e in newest if e["status"] == "DONE"]
    ignored = [e for e in newest if e["status"] == "IGNORED"]
    counts: dict = {}
    for entry in entries:
        counts[entry["status"]] = counts.get(entry["status"], 0) + 1
    values = {
        "project": html.escape(row["display_name"]),
        "project_id": html.escape(project),
        "home": "../" * (len(project.split("/")) + 1),
        "updated": html.escape(newest[0]["updated"] if newest else row["updated"]),
        "counts": counts_html(counts) or '<span class="badge">empty</span>',
        "active": "\n".join(map(card, active)) or '<p class="empty">Nothing open.</p>',
        "done_count": str(len(done)),
        "done": "\n".join(map(card, done)) or '<p class="empty">No completed items.</p>',
        "ignored_count": str(len(ignored)),
        "ignored": "\n".join(map(card, ignored)) or '<p class="empty">No ignored items.</p>',
    }
    return fill(TEMPLATE.read_text(), values)


def index_page(connection: sqlite3.Connection) -> str:
    projects: dict = {}
    for row in connection.execute("SELECT p.id, p.display_name, p.updated, e.status, COUNT(e.id) AS n FROM projects p "
                                  "LEFT JOIN entries e ON e.project_id = p.id GROUP BY p.id, e.status"):
        item = projects.setdefault(row["id"], {"name": row["display_name"], "updated": row["updated"], "counts": {}})
        if row["status"]:
            item["counts"][row["status"]] = row["n"]
    items = []
    for project, item in sorted(projects.items(), key=lambda pair: pair[1]["updated"], reverse=True):
        items.append(f'<li><a href="p/{html.escape(encode_project(project))}/"><strong>{html.escape(item["name"])}</strong></a> '
                     f'<code>{html.escape(project)}</code>'
                     f'<div class="counts">{counts_html(item["counts"]) or "<span class=badge>empty</span>"}</div>'
                     f'<p class="sub">Updated <time>{html.escape(item["updated"])}</time></p></li>')
    style = re.search(r"<style>.*?</style>", TEMPLATE.read_text(), re.S)
    body = f'<ul class="projects">{"".join(items)}</ul>' if items else '<p class="empty">No journals yet.</p>'
    return ('<!doctype html>\n<html lang="en">\n<head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1"><title>Project journals</title>'
            f'{style.group(0) if style else ""}</head>\n<body><main><p class="eyebrow">Agent journal</p>'
            f'<h1>Project journals</h1><p class="sub">{len(items)} projects</p>{body}</main></body>\n</html>\n')


# --- HTTP --------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = "agent-journal"
    sys_version = ""
    server: "JournalServer"

    def log_message(self, format: str, *args) -> None:
        pass  # Writes are logged one line each by log_write; the token never reaches the log.

    def do_GET(self) -> None:
        self.handle_request("GET")

    def do_POST(self) -> None:
        self.handle_request("POST")

    def handle_request(self, method: str) -> None:
        try:
            self.route(method)
        except ApiError as error:
            self.send_json(error.status, {"error": error.code, "message": error.message}, error.headers)
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self.send_json(500, {"error": "internal", "message": "Internal server error."})

    def route(self, method: str) -> None:
        if not self.known_host():
            raise ApiError(421, "misdirected", "Unknown Host header; set JOURNAL_PUBLIC_HOST on the service.")
        path = urlsplit(self.path).path
        if not path.startswith("/"):
            raise ApiError(400, "bad_request", "Bad request path.")
        segments = path.split("/")[1:]
        if segments[0] == "api":
            self.authorise()
            return self.api(method, segments[1:], urlsplit(self.path).query)
        if method != "GET":
            raise ApiError(405, "method_not_allowed", "Method not allowed.")
        if path == "/":
            return self.with_db(lambda c: self.send_html(200, index_page(c)))
        if path == "/healthz":
            return self.send_json(200, {"ok": True})
        if segments[0] == "p" and len(segments) >= 2:
            if segments[-1] != "":
                decode_project(segments[1:])
                return self.redirect(path + "/")
            project = decode_project(segments[1:-1])
            page = self.with_db(lambda c: project_page(c, project))
            if page is None:
                return self.send_html(404, "<!doctype html><title>Not found</title><p>No journal for this project.</p>")
            return self.send_html(200, page)
        raise ApiError(404, "unknown_route", "Not found.")

    def known_host(self) -> bool:
        """Refuse requests for other names (DNS rebinding); the proxy forwards the public name."""
        host = self.headers.get("Host", "").strip().lower()
        if host.startswith("["):
            name = host[:host.find("]") + 1]
        else:
            name = host.partition(":")[0]
        if not name:
            return False
        if name in LOCAL_HOSTS or name in self.server.extra_hosts:
            return True
        # A public host given with a port must match exactly; without one, any port matches.
        return any(host == public if ":" in public.rpartition("]")[2] else name == public
                   for public in self.server.public_hosts)

    def authorise(self) -> None:
        supplied = self.headers.get("Authorization", "").encode("utf-8", "replace")
        if not hmac.compare_digest(supplied, ("Bearer " + self.server.token).encode("utf-8")):
            raise ApiError(401, "unauthorized", "Missing or invalid bearer token.", {"WWW-Authenticate": "Bearer"})

    def api(self, method: str, segments: list[str], query: str) -> None:
        if len(segments) < 3 or segments[0] != "projects":
            raise ApiError(404, "unknown_route", "Not found.")
        project, action = decode_project(segments[1:-1]), segments[-1]
        if method == "GET" and action == "entries":
            include_all = parse_qs(query).get("all", ["0"])[0] in ("1", "true")
            entries = self.with_db(lambda c: list_entries(c, project, include_all))
            return self.send_json(200, {"project_id": project, "entries": entries})
        if method == "GET" and action == "info":
            return self.send_json(200, self.with_db(lambda c: project_info(c, project)))
        if method == "POST" and action == "entries":
            return self.write("add", project, add, self.body(MAX_BODY))
        if method == "POST" and action == "status":
            return self.write("set", project, set_status, self.body(MAX_BODY))
        if method == "POST" and action == "import":
            data = self.body(MAX_IMPORT_BODY)
            return self.write("import", project, import_entries, data, dry_run=data.get("dry_run") is True)
        if action in ("entries", "info", "status", "import"):
            raise ApiError(405, "method_not_allowed", "Method not allowed.")
        raise ApiError(404, "unknown_route", "Not found.")

    def body(self, limit: int) -> dict:
        length = self.headers.get("Content-Length", "")
        if self.headers.get("Transfer-Encoding") or not (length.isascii() and length.isdigit()):
            raise ApiError(411, "length_required", "A Content-Length header is required.")
        if int(length) > limit:
            self.close_connection = True
            raise ApiError(413, "too_large", f"Request body is larger than {limit} bytes.")
        try:
            data = json.loads(self.rfile.read(int(length)) or b"null")
        except (ValueError, UnicodeError):
            raise ApiError(400, "invalid_json", "Request body must be JSON.") from None
        if not isinstance(data, dict):
            raise ApiError(400, "invalid_json", "Request body must be a JSON object.")
        return data

    def with_db(self, action):
        connection = connect(self.server.db_path)
        try:
            return action(connection)
        finally:
            connection.close()

    def write(self, name: str, project: str, operation, data: dict, dry_run: bool = False) -> None:
        connection = connect(self.server.db_path)
        try:
            connection.execute("BEGIN IMMEDIATE")
            try:
                result = operation(connection, project, data)
                connection.execute("ROLLBACK" if dry_run else "COMMIT")
            except BaseException:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise
        finally:
            connection.close()
        if not dry_run and self.server.log_writes:
            origin = clean_origin(data.get("origin")) if isinstance(data.get("origin"), dict) else {}
            fields = {"action": name, "project": project, "key": result.get("key"), "result": result.get("message"),
                      "by": origin.get("by"), "host": origin.get("host")}
            print("journal write " + " ".join(f"{k}={json.dumps(v)}" for k, v in fields.items() if v is not None),
                  file=sys.stderr, flush=True)
        self.send_json(200, result)

    def redirect(self, location: str) -> None:
        self.send_response(301)
        self.send_header(SERVICE_HEADER, "1")
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def send_json(self, code: int, value: dict, headers: dict | None = None) -> None:
        self.send_body(code, json.dumps(value).encode("utf-8"), "application/json", headers)

    def send_html(self, code: int, page: str) -> None:
        self.send_body(code, page.encode("utf-8"), "text/html; charset=utf-8",
                       {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})

    def send_body(self, code: int, body: bytes, content_type: str, headers: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(SERVICE_HEADER, "1")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)


class JournalServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128
    log_writes = True

    def __init__(self, address: tuple[str, int], db_path: Path, token: str, public_hosts: tuple[str, ...] = ()) -> None:
        if ":" in address[0]:
            self.address_family = socket.AF_INET6
        self.db_path, self.token = str(db_path), token
        self.public_hosts = tuple(h.strip().lower() for h in public_hosts if h.strip())
        bind = address[0].lower()
        self.extra_hosts = () if bind in ("", "0.0.0.0", "::") else ((f"[{bind}]",) if ":" in bind else (bind,))
        super().__init__(address, Handler)


def make_server(db_path: str | Path, token: str, bind: str = DEFAULT_BIND, port: int = DEFAULT_PORT,
                public_hosts: tuple[str, ...] = ()) -> JournalServer:
    if not token or len(token) < MIN_TOKEN:
        raise ConfigError(f"Refusing to start: set JOURNAL_TOKEN (at least {MIN_TOKEN} characters), "
                          "for example from `openssl rand -hex 32`.")
    database = Path(db_path).expanduser()
    database.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    init_db(database)
    return JournalServer((bind, port), database, token, public_hosts)


def backup(db_path: str | Path, destination: str | Path) -> Path:
    """Copy a consistent snapshot with SQLite's online backup API, safe while the service runs."""
    source_path, target = Path(db_path).expanduser(), Path(destination).expanduser()
    if not source_path.is_file():
        raise ConfigError(f"No journal database at {source_path}.")
    partial = target.with_name(target.name + ".partial")
    partial.unlink(missing_ok=True)
    source, copy = connect(source_path), sqlite3.connect(str(partial))
    try:
        source.backup(copy)
    finally:
        copy.close()
        source.close()
    os.chmod(partial, 0o600)
    os.replace(partial, target)
    return target


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if not arguments or (arguments[0].startswith("-") and arguments[0] not in ("-h", "--help")):
        arguments.insert(0, "serve")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--db", help=f"SQLite database path (default: $JOURNAL_DB or {DEFAULT_DB})")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", parents=[common], help="Run the service (default)")
    serve.add_argument("--bind", help=f"Address to bind (default: $JOURNAL_BIND or {DEFAULT_BIND})")
    serve.add_argument("--port", type=int, help=f"Port (default: $JOURNAL_PORT or {DEFAULT_PORT})")
    saving = commands.add_parser("backup", parents=[common], help="Write a consistent copy of the database to DEST")
    saving.add_argument("dest")
    options = parser.parse_args(arguments)
    os.umask(0o077)
    try:
        database = options.db or setting("JOURNAL_DB", CONFIG) or DEFAULT_DB
        if options.command == "backup":
            print(backup(database, options.dest))
            return 0
        token = setting("JOURNAL_TOKEN", CONFIG) or ""
        bind = options.bind or setting("JOURNAL_BIND", CONFIG) or DEFAULT_BIND
        port = options.port or int(setting("JOURNAL_PORT", CONFIG) or DEFAULT_PORT)
        public = tuple((setting("JOURNAL_PUBLIC_HOST", CONFIG) or "").split(","))
        server = make_server(database, token, bind, port, public)
    except (ConfigError, ValueError) as error:
        raise SystemExit(str(error)) from None
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=server.shutdown, daemon=True).start())
    print(f"journal service listening on http://{bind}:{server.server_address[1]}/ (database {Path(database).expanduser()})",
          file=sys.stderr, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
