from __future__ import annotations

import contextlib
import hashlib
import http.client
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
import urllib.error
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "t3-thread-search/scripts/t3_thread_search.py"
JEV = ROOT / "jev/scripts/jev.py"
spec = importlib.util.spec_from_file_location("t3_thread_search", SCRIPT)
search = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = search  # dataclasses resolve annotations through sys.modules
spec.loader.exec_module(search)

FAKE_KEY = "sk-or-test-only-not-a-real-key-000000"
DENIED_THREAD = "mcp:ea26832f-807a-4db4-8a8b-b58dc0e55e8f"
DENIED_PROJECT = "mcp:4a3503d9-1374-4469-acf7-58fe502c68a0"
DENIED_ROOT = "/home/user/Documents/Relationship"
SENTINELS = ("SENTINEL_DENIED_THREAD", "SENTINEL_DENIED_PROJECT", "SENTINEL_WORKSPACE", "SENTINEL_CHILD",
             "SENTINEL_GRANDCHILD", "SENTINEL_FORK", "SENTINEL_WORKTREE", "SENTINEL_ATTACHMENT", "SENTINEL_CONTEXT",
             "SENTINEL_SENT", "SENTINEL_NOTIFY", "SENTINEL_COMPLETION", "SENTINEL_MENTION", "SENTINEL_LAUNCHED",
             "SENTINEL_DELEGATED", "SENTINEL_LATE")
DENIED_DELEGATE = "thread:delegated-task:command%3Amcp%3Aabc%3Adelegate-task%3Aff00"
EDGE_SECRET = "sk-or-v1-a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6"
SECRETS = ("sk-or-v1-0123456789abcdef0123456789abcdef", "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
           "hunter2-very-secret", "AKIAABCDEFGHIJKLMNOP", "Zm9vYmFyQmF6UXV4MTIzNDU2Nzg5MEFCQ0RFRkdISUpLTE1O")


def thread_payload(**extra):
    payload = {"branch": None, "worktreePath": None, "pullRequests": [],
               "lineage": {"parentThreadId": None, "relationshipToParent": None, "rootThreadId": None},
               "forkedFrom": None}
    payload.update(extra)
    return json.dumps(payload)


def build_state(path: Path) -> None:
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE projection_projects (project_id TEXT PRIMARY KEY, title TEXT NOT NULL, workspace_root TEXT NOT NULL);
        CREATE TABLE orchestration_v2_projection_threads (thread_id TEXT PRIMARY KEY, project_id TEXT NOT NULL,
            title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, archived_at TEXT,
            deleted_at TEXT, payload_json TEXT NOT NULL);
        CREATE TABLE orchestration_v2_projection_messages (message_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL,
            role TEXT NOT NULL, created_at TEXT NOT NULL, payload_json TEXT NOT NULL);
        CREATE TABLE orchestration_v2_projection_turn_items (turn_item_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL,
            type TEXT NOT NULL, updated_at TEXT NOT NULL, payload_json TEXT NOT NULL);
        CREATE INDEX turn_items_thread_type ON orchestration_v2_projection_turn_items (thread_id, type);
        CREATE TABLE orchestration_events (sequence INTEGER PRIMARY KEY, aggregate_kind TEXT NOT NULL,
            stream_id TEXT NOT NULL, event_type TEXT NOT NULL, payload_json TEXT NOT NULL);
        CREATE TABLE projection_threads (thread_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, title TEXT NOT NULL,
            worktree_path TEXT);
        CREATE TABLE orchestration_v2_projection_context_transfers (context_transfer_id TEXT PRIMARY KEY,
            source_thread_id TEXT NOT NULL, target_thread_id TEXT NOT NULL, payload_json TEXT NOT NULL);
    """)
    projects = [("p-fleet", "Fleet", "/work/Fleet"), ("p-bench", "Workbench", "/work/workbench"),
                (DENIED_PROJECT, "Relationship", DENIED_ROOT),
                ("p-moved", "Moved", DENIED_ROOT + "/sub"),
                ("p-was-rel", "Archive", "/work/elsewhere")]  # its history once put it under DENIED_ROOT
    con.executemany("INSERT INTO projection_projects VALUES (?,?,?)", projects)
    threads = [
        ("t-guard", "p-fleet", "1: Fleet CI cache guard", "2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", None, None, thread_payload(branch="fleet/cache-guard")),
        ("t-mention", "p-bench", "2: Milestone K: verification", "2026-11-01T00:00:00Z", "2026-11-20T00:00:00Z", None, None, thread_payload()),
        ("t-decision", "p-bench", "2: Decision log", "2026-12-01T00:00:00Z", "2026-12-02T00:00:00Z", None, None, thread_payload()),
        ("t-archived", "p-fleet", "3: Old cache guard spike", "2026-10-01T00:00:00Z", "2026-10-02T00:00:00Z", "2026-10-03T00:00:00Z", None, thread_payload()),
        ("t-deleted", "p-fleet", "3: Deleted cache guard", "2026-10-01T00:00:00Z", "2026-10-02T00:00:00Z", None, "2026-10-03T00:00:00Z", thread_payload()),
        ("t-self", "p-fleet", "2: Me, searching cache guard", "2026-12-18T00:00:00Z", "2026-12-18T00:00:00Z", None, None, thread_payload()),
        ("t-secret", "p-fleet", "3: Key rotation", "2026-12-05T00:00:00Z", "2026-12-06T00:00:00Z", None, None, thread_payload()),
        (DENIED_THREAD, "p-fleet", "SENTINEL_DENIED_THREAD cache guard", "2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", None, None,
         thread_payload(worktreePath=DENIED_THREAD_WORKTREE)),
        ("t-denied-project", DENIED_PROJECT, "SENTINEL_DENIED_PROJECT cache guard", "2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", None, None, thread_payload()),
        ("t-workspace", "p-moved", "SENTINEL_WORKSPACE cache guard", "2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", None, None, thread_payload()),
        ("t-child", "p-fleet", "SENTINEL_CHILD cache guard", "2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", None, None,
         thread_payload(lineage={"parentThreadId": DENIED_THREAD, "relationshipToParent": "subagent", "rootThreadId": DENIED_THREAD})),
        ("t-grandchild", "p-fleet", "SENTINEL_GRANDCHILD cache guard", "2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", None, None,
         thread_payload(lineage={"parentThreadId": "t-child", "relationshipToParent": "subagent", "rootThreadId": None})),
        ("t-fork", "p-fleet", "SENTINEL_FORK cache guard", "2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", None, None,
         thread_payload(forkedFrom={"type": "node", "threadId": DENIED_THREAD})),
        ("t-launched", "p-fleet", "SENTINEL_LAUNCHED cache guard", "2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", None, None, thread_payload()),
        (DENIED_DELEGATE, "p-fleet", "SENTINEL_DELEGATED cache guard", "2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", None, None,
         thread_payload(lineage={"parentThreadId": DENIED_THREAD, "relationshipToParent": "subagent", "rootThreadId": DENIED_THREAD})),
        ("t-edge", "p-fleet", "3: Edge excerpt", "2026-12-07T00:00:00Z", "2026-12-08T00:00:00Z", None, None, thread_payload()),
        ("t-worktree", "p-fleet", "SENTINEL_WORKTREE cache guard", "2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", None, None,
         thread_payload(worktreePath=DENIED_ROOT + "/.worktrees/x")),
    ]
    for thread_id in (*TAINT_FORMS, *RECEIVED, "t-cd"):
        threads.append((thread_id, "p-fleet", f"SENTINEL_TAINT_TITLE {thread_id} cache guard", "2026-12-10T00:00:00Z",
                        "2026-12-12T00:00:00Z", None, None, thread_payload()))
    for thread_id, project in (("t-moved", "p-fleet"), ("t-legacy", "p-fleet"), ("t-in-was-rel", "p-was-rel")):
        threads.append((thread_id, project, f"SENTINEL_MOVED_TITLE {thread_id} cache guard", "2026-12-10T00:00:00Z",
                        "2026-12-12T00:00:00Z", None, None, thread_payload()))
    con.executemany("INSERT INTO orchestration_v2_projection_threads VALUES (?,?,?,?,?,?,?,?)", threads)
    # Project and thread history: a thread once in the denied project, a legacy (v1) record, a project
    # whose workspace was once under the denied root, and a denied thread's own event (never read).
    events = [
        ("thread", "t-moved", "thread.created", json.dumps({"id": "t-moved", "projectId": DENIED_PROJECT, "title": "x"})),
        ("thread", "t-moved", "thread.metadata-updated", json.dumps({"id": "t-moved", "projectId": "p-fleet"})),
        ("project", "p-was-rel", "project.created", json.dumps({"id": "p-was-rel", "workspaceRoot": DENIED_ROOT + "/old"})),
        ("project", "p-was-rel", "project.meta-updated", json.dumps({"id": "p-was-rel", "workspaceRoot": "/work/elsewhere"})),
        ("thread", DENIED_THREAD, "thread.created", json.dumps({"id": DENIED_THREAD, "projectId": "p-fleet",
                                                                 "title": "SENTINEL_DENIED_EVENT_TITLE"})),
        ("thread", "t-guard", "thread.created", json.dumps({"id": "t-guard", "projectId": "p-fleet", "title": "1: Fleet CI cache guard"})),
        # Mentions in content events are not lineage: they must not deny t-guard (or its descendants).
        ("thread", "t-guard", "turn-item.updated", json.dumps({"text": f"rules: never read {DENIED_PROJECT} or {DENIED_ROOT}"})),
        ("thread", "t-guard", "message.updated", json.dumps({"text": f"skip {DENIED_THREAD}", "projectId": "p-fleet"})),
    ]
    con.executemany("INSERT INTO orchestration_events (aggregate_kind, stream_id, event_type, payload_json) VALUES (?,?,?,?)", events)
    con.execute("INSERT INTO projection_threads VALUES (?,?,?,?)", ("t-legacy", DENIED_PROJECT, "legacy", None))
    con.execute("INSERT INTO orchestration_v2_projection_context_transfers VALUES (?,?,?,?)",
                ("ct1", DENIED_THREAD, "t-recv-transfer", json.dumps({"summary": "SENTINEL_TRANSFER_PAYLOAD"})))

    def message(i, thread, role, text, created="2026-12-11T00:00:00Z", **extra):
        payload = {"role": role, "text": text, "attachments": [], **extra}
        return (f"m{i}", thread, role, created, json.dumps(payload))

    messages = [
        message(1, "t-guard", "assistant", "I'm adding scripts/ci_cache_guard.py so the CI cache guard prunes only idle runners."),
        message(2, "t-guard", "user", "Does the cache guard skip busy runners?"),
        message(3, "t-mention", "assistant", "Unrelated verification work; the cache was warm.", "2026-11-15T00:00:00Z"),
        message(4, "t-decision", "assistant", "We recorded a decision about precision."),
        message(5, "t-archived", "assistant", "An early cache guard prototype."),
        message(6, "t-deleted", "assistant", "cache guard, deleted thread."),
        message(7, "t-self", "user", "cache guard cache guard cache guard"),
        message(8, "t-secret", "assistant", "Rotated the cache guard key: " + SECRETS[0] + " and " + SECRETS[1]
                + " OPENROUTER_API_KEY=" + SECRETS[2] + " aws " + SECRETS[3] + " blob " + SECRETS[4]),
        message(9, "t-guard", "user", "cache guard ok",
                attachments=[{"type": "file", "name": "SENTINEL_ATTACHMENT cache guard.txt"}],
                context={"records": [{"label": "SENTINEL_CONTEXT cache guard"}]}),
        # Messages a denied thread sent or delivered into an allowed thread: the recipient is tainted.
        message(10, "t-recv-sent", "user", "SENTINEL_SENT: cache guard notes from a private thread", senderThreadId=DENIED_THREAD),
        message(11, "t-recv-notify", "user", "SENTINEL_NOTIFY: cache guard child finished",
                notification={"source": {"kind": "task", "childThreadId": "t-child"}}),
        message(12, "t-recv-completion", "user", "SENTINEL_COMPLETION: cache guard result",
                delegatedCompletion={"taskIds": ["node:delegated-task:command%3Amcp%3Aabc%3Adelegate-task%3Aff00"]}),
        message(13, "t-recv-mention", "assistant", f"SENTINEL_MENTION: cache guard, see {DENIED_THREAD}"),
        # A thread the denied thread launched: T3 records no lineage, only the first message's sender.
        message(14, "t-launched", "user", "SENTINEL_LAUNCHED brief: cache guard", "2026-12-10T00:00:01Z", senderThreadId=DENIED_THREAD),
        message(15, "t-launched", "assistant", "SENTINEL_LAUNCHED reply: cache guard"),
        message(16, "t-edge", "assistant", "edge cache guard " + "x " * 196 + EDGE_SECRET + " tail"),
    ]
    # Every tainted or moved thread also has an innocent-looking message and a matching tool call.
    for i, thread_id in enumerate((*TAINT_FORMS, *RECEIVED, "t-cd", "t-moved", "t-legacy", "t-in-was-rel"), start=100):
        messages.append(message(i, thread_id, "assistant", f"SENTINEL_TAINT_MSG {thread_id}: CI cache guard 9100 notes"))
    for i, (thread, sentinel) in enumerate([(DENIED_THREAD, "SENTINEL_DENIED_THREAD"), ("t-denied-project", "SENTINEL_DENIED_PROJECT"),
                                            ("t-workspace", "SENTINEL_WORKSPACE"), ("t-child", "SENTINEL_CHILD"),
                                            ("t-grandchild", "SENTINEL_GRANDCHILD"), ("t-fork", "SENTINEL_FORK"),
                                            ("t-worktree", "SENTINEL_WORKTREE")], start=20):
        messages.append(message(i, thread, "assistant", f"{sentinel}: CI cache guard notes"))
    con.executemany("INSERT INTO orchestration_v2_projection_messages VALUES (?,?,?,?,?)", messages)
    con.executemany("INSERT INTO orchestration_v2_projection_turn_items VALUES (?,?,?,?,?)", tool_items())
    con.commit()
    con.close()


def tool_item(i, thread, kind="command_execution", command=None, output=None, created="2026-12-11T00:00:00Z", **extra):
    payload = {"id": f"ti{i}", "threadId": thread, "type": kind, "status": "completed", **extra}
    if command is not None:
        payload["input"] = command
    if output is not None:
        payload["output"] = output
    return (f"ti{i}", thread, kind, created, json.dumps(payload))


DEMO_COMMAND = "timeout 3 curl -s 127.0.0.1:9100/metrics | head -c 300"
BIG_OUTPUT_SECRET = "sk-or-v1-EdgeOfTheCapSecret0123456789abcdef"


# Allowed threads that a single call taints: the call names a denied id, path or copy store. Each
# thread also has a sibling call with innocent text, which must disappear with it.
TAINT_FORMS = {
    "t-form-mention": ("dynamic_tool", {"threadId": "run:thread:mcp%253Aea26832f-807a-4db4-8a8b-b58dc0e55e8f"}),
    "t-form-project": ("dynamic_tool", {"projectId": "4a3503d9-1374-4469-acf7-58fe502c68a0"}),
    "t-form-child-read": ("dynamic_tool", {"threadId": "t-child"}),
    "t-form-abs": ("command_execution", "cat " + DENIED_ROOT + "/notes.md"),
    "t-form-home": ("command_execution", "cat ~/Documents/Relationship/notes.md"),
    "t-form-relative": ("command_execution", "cd ~/Documents && cat Relationship/notes.md"),
    "t-form-dashed": ("command_execution", "ls ~/.claude/projects/-home-user-Documents-Relationship"),
    "t-form-t3-worktree": ("command_execution", "ls ~/.t3/home/worktrees/Relationship-main-abc123"),
    "t-form-sub-worktree": ("command_execution", "ls " + DENIED_ROOT + "/.worktrees/x/a"),
    "t-form-thread-worktree": ("command_execution", "cat " + "/work/wt/private-wt-zz" + "/plan.md"),
    "t-form-attachments": ("dynamic_tool", {"file_path": "/home/u/.t3/x/userdata/attachments/a.png"}),
    "t-form-codex": ("command_execution", "rg x ~/.codex/sessions/2026/12/18"),
    "t-form-claude": ("command_execution", "rg x ~/.claude/projects/-work-Fleet/s.jsonl"),
    "t-form-state": ("command_execution", "sqlite3 ~/.t3/home/userdata/statev2.sqlite .tables"),
    "t-form-logs": ("command_execution", "tail ~/.t3/home/userdata/logs/server.log"),
    "t-form-opencode": ("command_execution", "ls ~/.local/share/opencode/storage"),
}
RECEIVED = ("t-recv-sent", "t-recv-notify", "t-recv-completion", "t-recv-mention", "t-recv-transfer")
DENIED_THREAD_WORKTREE = "/work/wt/private-wt-zz"


def tool_items():
    items = [
        # Allowed: the demo command, an output-only match, a reasoning item that must never count.
        tool_item(1, "t-guard", command=DEMO_COMMAND, output="# HELP node_cpu_seconds_total"),
        tool_item(2, "t-mention", "dynamic_tool", toolName="Read", command={"file_path": "/work/notes.md"},
                  output={"type": "text", "file": {"content": "the exporter listens on 9100 per the notes"}}),
        tool_item(3, "t-decision", "reasoning", text="thinking about curl 127.0.0.1:9100"),
        # Secrets in a command and its output.
        tool_item(4, "t-secret", command=("OPENROUTER_API_KEY=" + SECRETS[2] + " curl -H 'Authorization: Basic dXNlcjpwYXNzd29yZA==' "
                                          "-u admin:pw-SENTINEL_BASIC --token tok-SENTINEL_FLAG 127.0.0.1:9100/" + SECRETS[0]),
                  output="9100 reply\n-----BEGIN OPENSSH PRIVATE KEY-----\nSENTINEL_PEM_BODY\n-----END OPENSSH PRIVATE KEY-----\n"
                         "DB_PASSWORD=SENTINEL_ENVPASS " + SECRETS[1]),
        # A credential read: the output is withheld, the (redacted) command is still searchable.
        tool_item(5, "t-edge", command="cat ~/.config/svc/.env # 9100", output="SENTINEL_DOTENV_OUTPUT 9100"),
        # A huge output: the match is early, a secret sits across the read cap.
        tool_item(6, "t-archived", output="9100 early " + "y " * (search.TOOL_TEXT_CHARS // 2 - 8) + BIG_OUTPUT_SECRET),
        # An edit (file_change) and an image result.
        tool_item(7, "t-guard", "file_change", fileName="/work/Fleet/ci_cache_guard.py", diffStr="+PORT = 9100"),
        tool_item(9, "t-guard", "dynamic_tool", toolName="Screenshot", command={"port": "9100"},
                  output=[{"type": "image", "data": "SENTINEL_IMAGE_DATA"}, {"type": "text", "text": "shot of 9100"}]),
        # Denied threads and their descendants.
        tool_item(20, DENIED_THREAD, command="SENTINEL_TOOL_DENIED curl 127.0.0.1:9100"),
        tool_item(21, "t-denied-project", command="SENTINEL_TOOL_PROJECT curl 127.0.0.1:9100"),
        tool_item(22, "t-workspace", command="SENTINEL_TOOL_WORKSPACE curl 127.0.0.1:9100"),
        tool_item(23, "t-child", command="SENTINEL_TOOL_CHILD curl 127.0.0.1:9100"),
        tool_item(24, "t-grandchild", command="SENTINEL_TOOL_GRANDCHILD curl 127.0.0.1:9100"),
        tool_item(25, "t-fork", command="SENTINEL_TOOL_FORK curl 127.0.0.1:9100"),
        tool_item(26, "t-launched", command="SENTINEL_TOOL_LAUNCHED curl 127.0.0.1:9100"),
        tool_item(27, DENIED_DELEGATE, command="SENTINEL_TOOL_DELEGATED curl 127.0.0.1:9100"),
        tool_item(28, "t-worktree", command="SENTINEL_TOOL_WORKTREE curl 127.0.0.1:9100"),
        # Split path: `cd` into a denied folder, then an innocent-looking call (Claude's shell keeps the cwd).
        tool_item(30, "t-cd", command="cd ~/Documents/Relationship", output=""),
        tool_item(31, "t-cd", command="cat notes.md | rg 9100", output="SENTINEL_SPLIT 9100"),
        # Unmappable: its thread isn't in T3's thread table.
        tool_item(40, "t-ghost", command="SENTINEL_TOOL_ORPHAN curl 127.0.0.1:9100"),
    ]
    for i, (thread_id, (kind, command)) in enumerate(TAINT_FORMS.items(), start=100):
        items.append(tool_item(i, thread_id, kind, command=command, output="SENTINEL_FORM_CALL 9100", toolName="Read"))
        items.append(tool_item(i + 100, thread_id, command="rg 9100 notes.md", output=f"SENTINEL_SIBLING {thread_id} 9100"))
    for i, thread_id in enumerate((*RECEIVED, "t-moved", "t-legacy", "t-in-was-rel"), start=300):
        items.append(tool_item(i, thread_id, command=f"curl 127.0.0.1:9100 # SENTINEL_SIBLING {thread_id}"))
    return items


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeJev:
    """Records every request body and grades records whose title mentions 'cache guard' highly."""

    def __init__(self, cost=0.00025, fail=False):
        """fail: False, True (URLError on every call) or a callable(payload) returning an exception or None."""
        self.bodies = []
        self.headers = []
        self.cost = cost
        self.fail = fail

    def open(self, request, timeout):
        body = request.data.decode()
        self.bodies.append(body)
        self.headers.append(dict(request.header_items()))
        payload = json.loads(body)
        if self.fail is True:
            raise urllib.error.URLError("offline")
        if callable(self.fail) and self.fail(payload):
            raise self.fail(payload)
        titles = {r["id"]: r["title"].lower() for r in payload["state"]["threads"]}
        answers = {cid: {"type": "score", "score": 2.9 if "cache guard" in titles[cid] else 0.2}
                   for cid in payload["questions"]}
        response = {"model": "typesafe/jev-test", "answers": answers,
                    "usage": {"input_tokens": 100, "output_tokens": 10, "cost": self.cost}}
        return FakeResponse(json.dumps(response).encode())


class RowRecorder:
    """Wraps a sqlite3 connection and records every row the search fetches."""

    def __init__(self, con, rows):
        self._con, self._rows = con, rows

    def execute(self, *args):
        cursor = self._con.execute(*args)
        rows = cursor.fetchall()
        self._rows.extend(rows)
        return _Rows(rows)

    def close(self):
        self._con.close()


class _Rows(list):
    def fetchall(self):
        return list(self)

    def fetchone(self):
        return self[0] if self else None


class SearchCase(unittest.TestCase):
    """Shared fixture: a small T3 state database and a private copy of the jev client."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.db = self.base / "statev2.sqlite"
        build_state(self.db)
        # A private copy of the jev client: its .env lookup points into the temp dir, never a real key.
        client_dir = self.base / "jev/scripts"
        client_dir.mkdir(parents=True)
        self.client = client_dir / "jev.py"
        shutil.copy(JEV, self.client)
        self.env = {"T3_THREAD_SEARCH_JEV_CLIENT": str(self.client), "AGENT_SKILLS_CONFIG": str(self.base / "none.json"),
                    "OPENROUTER_API_KEY": FAKE_KEY, "T3CODE_THREAD_ID": "t-self"}

    def run_search(self, *argv, opener=None, env=None):
        stdout, stderr = io.StringIO(), io.StringIO()
        environment = {k: v for k, v in os.environ.items()
                       if k not in ("OPENROUTER_API_KEY", "T3_STATE_DB", "JEV_MODEL", "T3CODE_THREAD_ID")}
        environment.update(self.env if env is None else env)
        with patch.dict(os.environ, environment, clear=True), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = search.main(["--db", str(self.db), *argv], opener=opener)
        return code, stdout.getvalue(), stderr.getvalue()

    def json_search(self, *argv, **kwargs):
        code, out, err = self.run_search(*argv, "--json", **kwargs)
        self.assertEqual(code, 0, err)
        return json.loads(out), out + err


class ThreadSearchTests(SearchCase):
    # --- privacy ---------------------------------------------------------
    def test_denylist_is_the_owner_specified_one(self) -> None:
        self.assertIn(DENIED_THREAD, search.DENY_THREADS)
        self.assertIn(DENIED_PROJECT, search.DENY_PROJECTS)
        self.assertIn(DENIED_ROOT, search.DENY_WORKSPACES)

    def test_denied_threads_projects_and_descendants_never_appear_or_reach_jev(self) -> None:
        fake = FakeJev()
        outputs = []
        for argv, opener in ((["--no-jev"], None), (["--dry-run"], None), ([], fake), (["--json"], fake),
                             (["--include-self", "--include-deleted", "--candidates", "50"], fake)):
            code, out, err = self.run_search("cache guard", *argv, opener=opener)
            self.assertIn(code, (0,), err)
            outputs.append(out + err)
        outputs.extend(fake.bodies)
        self.assertTrue(fake.bodies)
        for text in outputs:
            for sentinel in SENTINELS:
                self.assertNotIn(sentinel, text)
            self.assertNotIn(DENIED_THREAD, text)
            self.assertNotIn("t-denied-project", text)
            self.assertNotIn("Relationship", text)

    def test_denied_rows_are_never_fetched_from_the_database(self) -> None:
        fetched = []
        real_connect = search.connect

        def recording_connect(path):
            return RowRecorder(real_connect(path), fetched)

        with patch.object(search, "connect", recording_connect):
            self.json_search("cache guard notes SENTINEL", "--no-jev", "--include-deleted", "--include-self")
        text = json.dumps(fetched)
        self.assertIn("ci_cache_guard", text)  # the scan did read allowed messages
        for sentinel in SENTINELS:
            self.assertNotIn(sentinel, text)

    def test_attachments_and_context_are_never_read(self) -> None:
        result, text = self.json_search("SENTINEL_ATTACHMENT", "--no-jev")
        self.assertEqual(result["results"], [])
        result, text = self.json_search("cache guard", "--no-jev")
        self.assertNotIn("SENTINEL_ATTACHMENT", text)
        self.assertNotIn("SENTINEL_CONTEXT", text)

    def test_secrets_are_redacted_from_output_and_jev_requests(self) -> None:
        fake = FakeJev()
        code, out, err = self.run_search("key rotation cache guard", "--json", opener=fake)
        self.assertEqual(code, 0, err)
        _, dry, _ = self.run_search("key rotation cache guard", "--dry-run")
        _, plain, _ = self.run_search("key rotation", "--no-jev")
        self.assertIn("Key rotation", plain)
        self.assertIn("[redacted]", plain)
        self.assertIn("[redacted]", dry)
        for text in (out, err, dry, plain, *fake.bodies):
            for secret in SECRETS:
                self.assertNotIn(secret, text)

    def test_api_key_is_sent_only_as_the_auth_header_and_never_printed(self) -> None:
        fake = FakeJev()
        code, out, err = self.run_search("cache guard", opener=fake)
        self.assertEqual(code, 0, err)
        self.assertNotIn(FAKE_KEY, out + err)
        self.assertTrue(all(FAKE_KEY not in body for body in fake.bodies))
        self.assertEqual(fake.headers[0]["Authorization"], "Bearer " + FAKE_KEY)

    # --- read-only -------------------------------------------------------
    def test_state_is_opened_read_only_and_left_unchanged(self) -> None:
        before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        self.json_search("cache guard", "--no-jev")
        self.run_search("cache guard", opener=FakeJev())
        self.assertEqual(hashlib.sha256(self.db.read_bytes()).hexdigest(), before)
        con = search.connect(self.db)
        try:
            with self.assertRaises(sqlite3.OperationalError):
                con.execute("CREATE TABLE should_fail (x)")
            with self.assertRaises(sqlite3.OperationalError):
                con.execute("UPDATE orchestration_v2_projection_threads SET title = 'x'")
        finally:
            con.close()
        self.assertFalse(Path(str(self.db) + "-wal").exists())

    def test_missing_or_foreign_database_is_reported(self) -> None:
        code, out, err = self.run_search("x", "--no-jev", "--db", str(self.base / "absent.sqlite"))
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(err)["error"], "state_not_found")
        other = self.base / "other.sqlite"
        sqlite3.connect(other).close()
        code, out, err = self.run_search("x", "--no-jev", "--db", str(other))
        self.assertEqual(json.loads(err)["error"], "unsupported_state_schema")

    # --- stage 1 ---------------------------------------------------------
    def test_stage1_ranks_title_and_phrase_matches_first_and_skips_self_deleted(self) -> None:
        result, _ = self.json_search("CI cache guard", "--no-jev")
        ids = [r["thread_id"] for r in result["results"]]
        self.assertEqual(ids[0], "t-guard")
        self.assertIn("t-archived", ids)
        self.assertNotIn("t-self", ids)
        self.assertNotIn("t-deleted", ids)
        self.assertNotIn("t-decision", ids)  # "ci" must not match "decision" or "precision"
        self.assertIsNone(result["jev"])

    def test_filters_by_project_date_role_and_archive(self) -> None:
        result, _ = self.json_search("cache", "--no-jev", "--project", "workbench")
        self.assertEqual([r["thread_id"] for r in result["results"]], ["t-mention"])
        result, _ = self.json_search("cache guard", "--no-jev", "--since", "2026-12-01", "--exclude-archived")
        ids = {r["thread_id"] for r in result["results"]}
        self.assertIn("t-guard", ids)
        self.assertNotIn("t-archived", ids)
        result, _ = self.json_search("skip busy", "--no-jev", "--role", "assistant")
        self.assertNotIn("t-guard", [r["thread_id"] for r in result["results"]])
        result, _ = self.json_search("skip busy", "--no-jev", "--role", "user")
        self.assertEqual([r["thread_id"] for r in result["results"]], ["t-guard"])
        result, _ = self.json_search("", "--no-jev", "--project", "Fleet", "--until", "2026-10-31")
        self.assertEqual([r["thread_id"] for r in result["results"]], ["t-archived"])

    def test_config_can_add_exclusions_but_not_remove_the_denylist(self) -> None:
        config = self.base / "config.json"
        config.write_text(json.dumps({"t3-thread-search": {"exclude_threads": ["t-guard"]}}))
        env = dict(self.env, AGENT_SKILLS_CONFIG=str(config))
        code, out, err = self.run_search("cache guard", "--no-jev", "--json", env=env)
        ids = [r["thread_id"] for r in json.loads(out)["results"]]
        self.assertNotIn("t-guard", ids)
        self.assertNotIn(DENIED_THREAD, ids)

    # --- stage 2 ---------------------------------------------------------
    def test_jev_reorders_filters_and_reports_cost(self) -> None:
        fake = FakeJev(cost=0.00025)
        result, text = self.json_search("cache guard", "--batch", "2", opener=fake)
        jev = result["jev"]
        self.assertEqual(jev["requests"], len(fake.bodies))
        self.assertGreaterEqual(jev["requests"], 2)
        self.assertAlmostEqual(jev["cost_usd"], 0.00025 * jev["requests"])
        self.assertTrue(jev["cost_complete"])
        self.assertTrue(all("cache guard" in r["title"].lower() for r in result["results"]))
        self.assertTrue(all(r["jev"]["score"] >= 1.0 for r in result["results"]))
        self.assertGreaterEqual(result["filtered_by_jev"], 1)
        code, out, err = self.run_search("cache guard", "--batch", "2", opener=FakeJev(cost=0.00025))
        self.assertIn("cost $0.000", out)
        self.assertIn("request(s)", out)

    def test_jev_requests_validate_and_use_score_questions(self) -> None:
        code, out, err = self.run_search("cache guard", "--dry-run", "--batch", "3")
        self.assertEqual(code, 0, err)
        requests = json.loads(out)["requests"]
        for request in requests:
            self.assertLessEqual(len(request["questions"]), 3)
            for question in request["questions"].values():
                self.assertEqual(question["type"], "score")
            self.assertEqual({r["id"] for r in request["state"]["threads"]}, set(request["questions"]))

    def test_jev_failure_keeps_stage1_results_and_marks_cost_unknown(self) -> None:
        code, out, err = self.run_search("cache guard", "--json", opener=FakeJev(fail=True))
        self.assertEqual(code, 2)
        result = json.loads(out)
        self.assertEqual(result["results"][0]["thread_id"], "t-guard")
        self.assertFalse(result["jev"]["cost_complete"])
        self.assertEqual(result["jev"]["errors"][0]["error"], "transport_error")

    def test_missing_key_stops_before_any_request(self) -> None:
        env = {k: v for k, v in self.env.items() if k != "OPENROUTER_API_KEY"}
        fake = FakeJev()
        code, out, err = self.run_search("cache guard", opener=fake, env=env)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(err)["error"], "missing_credential")
        self.assertEqual(fake.bodies, [])


class ReviewFixTests(SearchCase):
    """Regression tests for the first review's findings."""

    def test_thread_created_after_the_denylist_is_never_read(self) -> None:
        real = search.denied_ids
        fetched = []
        real_connect = search.connect

        def late_child(con, *args):
            deny = real(con, *args)
            writer = sqlite3.connect(self.db)
            writer.execute("INSERT INTO orchestration_v2_projection_threads VALUES (?,?,?,?,?,?,?,?)",
                           ("t-late", "p-fleet", "SENTINEL_LATE cache guard", "2026-12-18T00:00:00Z",
                            "2026-12-18T00:00:00Z", None, None,
                            thread_payload(lineage={"parentThreadId": DENIED_THREAD, "relationshipToParent": "subagent",
                                                    "rootThreadId": DENIED_THREAD})))
            writer.execute("INSERT INTO orchestration_v2_projection_messages VALUES (?,?,?,?,?)",
                           ("m-late", "t-late", "assistant", "2026-12-18T00:00:00Z",
                            json.dumps({"role": "assistant", "text": "SENTINEL_LATE cache guard"})))
            writer.execute("INSERT INTO orchestration_v2_projection_messages VALUES (?,?,?,?,?)",
                           ("m-late-sent", "t-guard", "user", "2026-12-18T00:00:00Z",
                            json.dumps({"role": "user", "text": "SENTINEL_LATE sent cache guard", "senderThreadId": "t-late"})))
            writer.commit()
            writer.close()
            return deny

        with patch.object(search, "denied_ids", late_child), \
                patch.object(search, "connect", lambda path: RowRecorder(real_connect(path), fetched)):
            result, text = self.json_search("cache guard", "--no-jev", "--candidates", "50", "--top", "50")
        self.assertNotIn("SENTINEL_LATE", text)
        self.assertNotIn("SENTINEL_LATE", json.dumps(fetched))

    def test_secret_cut_by_the_excerpt_edge_is_still_redacted(self) -> None:
        result, text = self.json_search("edge cache guard", "--no-jev", "--top", "50")
        self.assertIn("t-edge", [r["thread_id"] for r in result["results"]])
        self.assertNotIn("sk-or-v1-a1", text)
        _, dry, _ = self.run_search("edge cache guard", "--dry-run")
        self.assertNotIn("sk-or-v1-a1", dry)

    def test_some_failed_batches_exit_3_and_keep_unjudged_candidates(self) -> None:
        fake = FakeJev(fail=lambda payload: urllib.error.URLError("x") if "c01" in payload["questions"] else None)
        code, out, err = self.run_search("cache guard", "--json", "--batch", "1", opener=fake)
        self.assertEqual(code, 3, err)
        result = json.loads(out)
        self.assertEqual(len(result["jev"]["errors"]), 1)
        self.assertFalse(result["jev"]["cost_complete"])
        self.assertTrue(any("jev" not in r for r in result["results"]))

    def test_unexpected_transport_exception_keeps_stage1_results(self) -> None:
        fake = FakeJev(fail=lambda payload: http.client.IncompleteRead(b""))
        code, out, err = self.run_search("cache guard", "--json", opener=fake)
        self.assertEqual(code, 2, err)
        result = json.loads(out)
        self.assertEqual(result["results"][0]["thread_id"], "t-guard")
        self.assertEqual(result["jev"]["errors"][0]["detail"], "IncompleteRead")
        self.assertFalse(result["jev"]["cost_complete"])

    def test_query_without_searchable_words_does_not_call_jev(self) -> None:
        fake = FakeJev()
        for query in ("what did we do", "!!!"):
            code, out, err = self.run_search(query, "--json", opener=fake)
            self.assertEqual(code, 0, err)
            result = json.loads(out)
            self.assertIsNone(result["jev"])
            self.assertIn("no searchable words", result["jev_skipped"])
        self.assertEqual(fake.bodies, [])

    def test_json_quoted_secrets_keep_their_names(self) -> None:
        self.assertEqual(search.redact('{"password": "hunter2xyz", "api_key": "abc123def"}'),
                         '{"password": [redacted], "api_key": [redacted]}')


DENIED_SENTINELS = (*SENTINELS, "SENTINEL_TOOL_DENIED", "SENTINEL_TOOL_PROJECT", "SENTINEL_TOOL_WORKSPACE",
                    "SENTINEL_TOOL_CHILD", "SENTINEL_TOOL_GRANDCHILD", "SENTINEL_TOOL_FORK", "SENTINEL_TOOL_LAUNCHED",
                    "SENTINEL_TOOL_DELEGATED", "SENTINEL_TOOL_WORKTREE", "SENTINEL_TOOL_ORPHAN",
                    "SENTINEL_DENIED_EVENT_TITLE", "SENTINEL_TRANSFER_PAYLOAD", "SENTINEL_MOVED_TITLE")
TAINT_SENTINELS = ("SENTINEL_TAINT_TITLE", "SENTINEL_TAINT_MSG", "SENTINEL_FORM_CALL", "SENTINEL_SIBLING",
                   "SENTINEL_SPLIT", "SENTINEL_SENT", "SENTINEL_NOTIFY", "SENTINEL_COMPLETION", "SENTINEL_MENTION",
                   "SENTINEL_TRANSCRIPT")
EXCLUDED_THREADS = (*TAINT_FORMS, *RECEIVED, "t-cd", "t-moved", "t-legacy", "t-in-was-rel")
TOOL_SECRETS = (SECRETS[0], SECRETS[1], SECRETS[2], "dXNlcjpwYXNzd29yZA", "SENTINEL_BASIC", "SENTINEL_FLAG",
                "SENTINEL_PEM_BODY", "SENTINEL_ENVPASS", "SENTINEL_DOTENV_OUTPUT", "EdgeOfTheCap")
MODES = ((), ("--commands",), ("--outputs",), ("--commands", "--outputs"))


class HiddenSet(set):
    """A denylist set that SQL can't see (iterates as one dummy id) but Python membership still can:
    simulates a broken SQL filter, so the Python-side check is the only thing left."""

    def __iter__(self):
        return iter(["dummy-thread-id"])


class ToolSearchTests(SearchCase):
    """--commands and --outputs: T3 tool-call turn items, mapped by their thread id."""

    def ids(self, *argv):
        result, _ = self.json_search(*argv, "--no-jev", "--top", "50", "--candidates", "50")
        return {r["thread_id"]: r for r in result["results"]}, result

    def recorded(self, *argv, opener=None):
        """Run a search with every fetched row recorded; returns (exit, stdout+stderr, fetched rows as text)."""
        fetched = []
        real_connect = search.connect
        with patch.object(search, "connect", lambda path: RowRecorder(real_connect(path), fetched)):
            code, out, err = self.run_search(*argv, opener=opener)
        return code, out + err, json.dumps(fetched)

    def assert_absent(self, sentinels, *texts):
        for text in texts:
            for sentinel in sentinels:
                self.assertFalse(sentinel in text, f"{sentinel} leaked")

    # --- flags and mapping ---------------------------------------------
    def test_tool_calls_are_off_by_default_and_never_read(self) -> None:
        code, out, fetched = self.recorded("curl 127.0.0.1:9100", "--no-jev", "--json")
        self.assertEqual(code, 0, out)
        result = json.loads(out)
        self.assertNotIn("t-guard", [r["thread_id"] for r in result["results"]])
        self.assertNotIn("commands", result["stats"]["sources"])
        self.assertNotIn("matched_tool_calls", result["stats"])
        self.assertNotIn("127.0.0.1:9100", fetched)
        self.assertNotIn("node_cpu", fetched)

    def test_commands_flag_finds_the_thread_that_ran_the_command(self) -> None:
        found, result = self.ids("curl 127.0.0.1:9100", "--commands")
        guard = found["t-guard"]
        self.assertEqual((guard["title"], guard["project"]), ("1: Fleet CI cache guard", "Fleet"))
        self.assertEqual((guard["tool_excerpts"][0]["kind"], guard["tool_excerpts"][0]["tool"]), ("command", "shell"))
        self.assertIn("curl -s 127.0.0.1:9100", guard["tool_excerpts"][0]["text"])
        self.assertNotIn("t-mention", found)        # its 9100 is only in an output
        self.assertNotIn("t-decision", found)       # reasoning items are not tool calls
        self.assertEqual(result["stats"]["sources"], ["titles", "messages", "commands"])

    def test_outputs_flag_searches_results_and_both_flags_combine(self) -> None:
        found, _ = self.ids("exporter 9100", "--outputs")
        self.assertEqual((found["t-mention"]["tool_excerpts"][0]["kind"], found["t-mention"]["tool_excerpts"][0]["tool"]),
                         ("output", "Read"))
        self.assertNotIn("t-guard", self.ids("node_cpu_seconds_total", "--commands")[0])
        self.assertIn("t-guard", self.ids("node_cpu_seconds_total", "--outputs")[0])
        found, _ = self.ids("9100", "--commands", "--outputs")
        self.assertTrue({"t-guard", "t-mention", "t-secret", "t-archived"} <= set(found))

    def test_edits_are_commands_and_diffs_outputs(self) -> None:
        self.assertEqual(self.ids("ci_cache_guard.py", "--commands")[0]["t-guard"]["tool_excerpts"][0]["tool"], "edit")
        self.assertIn("t-guard", self.ids("PORT", "--outputs")[0])

    def test_results_carry_a_t3_link(self) -> None:
        (self.base / "environment-id").write_text("e330abe0-0000-4000-8000-000000000000\n")
        found, _ = self.ids("curl 127.0.0.1:9100", "--commands")
        self.assertEqual(found["t-guard"]["link"], "t3-thread://v2/e330abe0-0000-4000-8000-000000000000/t-guard")

    # --- exclusions -------------------------------------------------------
    def test_excluded_threads_never_appear_in_any_mode_or_reach_jev(self) -> None:
        fake = FakeJev()
        texts = []
        for mode in MODES:
            for extra, opener in ((["--no-jev"], None), (["--dry-run"], None), (["--json"], fake),
                                  (["--include-self", "--include-deleted", "--candidates", "60", "--top", "60",
                                    "--min-score", "0"], fake),
                                  (["--project", "Fleet", "--no-jev", "--top", "60", "--candidates", "60"], None)):
                for query in ("curl 127.0.0.1:9100 SENTINEL", "cache guard 9100", ""):
                    code, out, err = self.run_search(query, *mode, *extra, opener=opener)
                    self.assertEqual(code, 0, err)
                    texts.append(out + err)
        self.assertTrue(fake.bodies)
        self.assert_absent((*DENIED_SENTINELS, *TAINT_SENTINELS, *EXCLUDED_THREADS, "ea26832f", "Relationship",
                            "SENTINEL_IMAGE_DATA"), *texts, *fake.bodies)
        found, _ = self.ids("9100", "--commands", "--outputs")
        self.assertIn("t-guard", found)  # allowed threads still match

    def test_denied_and_tainted_content_is_never_read_by_tool_search(self) -> None:
        """MMA lineage rule: lineage and taint come back as ids and flags only; a tainted thread's
        messages and calls are never fetched. Checked on every row any cursor returns."""
        for mode in MODES[1:]:
            for extra in (["--no-jev"], ["--project", "Fleet", "--no-jev"], ["--dry-run"]):
                code, out, fetched = self.recorded("curl 127.0.0.1:9100 cache guard SENTINEL", *mode, *extra)
                self.assertEqual(code, 0, out)
                # Tainted threads are allowed threads: their titles are listed with the rest (never shown),
                # but none of their messages or calls is read.
                self.assert_absent((*DENIED_SENTINELS, *[t for t in TAINT_SENTINELS if t != "SENTINEL_TAINT_TITLE"]),
                                   fetched)
                self.assertIn("ci_cache_guard", fetched)  # allowed messages were read

    def test_denied_content_is_never_read_by_message_search(self) -> None:
        code, out, fetched = self.recorded("curl 127.0.0.1:9100 cache guard SENTINEL", "--no-jev", "--top", "60")
        self.assertEqual(code, 0, out)
        self.assert_absent(DENIED_SENTINELS, fetched)
        self.assert_absent((*DENIED_SENTINELS, *TAINT_SENTINELS, *EXCLUDED_THREADS), out)

    def test_each_taint_path_excludes_its_whole_thread(self) -> None:
        for mode in MODES:
            found, result = self.ids("cache guard 9100 SENTINEL", *mode)
            for thread_id in EXCLUDED_THREADS:
                self.assertNotIn(thread_id, found, (thread_id, mode))
            self.assertGreaterEqual(result["stats"]["threads_tainted_by_messages"], len(RECEIVED))

    def test_split_path_cd_then_plain_call_is_excluded(self) -> None:
        for mode in MODES:
            found, _ = self.ids("notes.md 9100 SENTINEL_SPLIT", *mode)
            self.assertNotIn("t-cd", found)
        _, _, fetched = self.recorded("notes.md 9100", "--commands", "--outputs", "--no-jev")
        self.assertNotIn("SENTINEL_SPLIT", fetched)

    def test_threads_once_in_the_denied_project_are_denied(self) -> None:
        con = search.connect(self.db)
        try:
            deny = search.denied_ids(con)
        finally:
            con.close()
        self.assertTrue({"t-moved", "t-legacy", "t-in-was-rel"} <= deny.threads)
        self.assertIn("p-was-rel", deny.projects)
        self.assertNotIn("t-guard", deny.threads)       # a content event naming the project is not a move
        self.assertNotIn("p-fleet", deny.projects)

    def test_denied_thread_worktree_is_a_denied_path(self) -> None:
        con = search.connect(self.db)
        try:
            deny = search.denied_ids(con)
        finally:
            con.close()
        self.assertIn(DENIED_THREAD_WORKTREE, deny.workspaces)
        found, _ = self.ids("notes.md 9100 SENTINEL_SIBLING", "--commands", "--outputs")
        self.assertNotIn("t-form-thread-worktree", found)

    def test_python_side_check_drops_denied_threads_if_sql_misses_them(self) -> None:
        con = search.connect(self.db)
        try:
            deny = search.denied_ids(con)
            threads = search.load_threads(con, deny)
            denied = search.Thread(DENIED_THREAD, "p-fleet", "Fleet", "/work/Fleet", "x", "", "", False)
            threads[DENIED_THREAD] = denied
            deny.threads = HiddenSet(deny.threads)
            terms = search.parse_terms("curl 127.0.0.1:9100")
            taint = search.Taint(con, deny)
            candidates = search.tool_status_pass(taint, threads, terms, {})
            self.assertIn(DENIED_THREAD, {t for _, t in candidates})  # SQL let it through
            search.fetch_tool_matches(taint, threads, candidates, terms, {"commands"}, {})
        finally:
            con.close()
        self.assertEqual(denied.matched_tools, 0)
        self.assertEqual(denied.tool_excerpts, [])
        self.assertGreater(threads["t-guard"].matched_tools, 0)

    def test_fetch_sql_rechecks_denied_calls_if_taint_misses_them(self) -> None:
        fetched = []
        con = RowRecorder(search.connect(self.db), fetched)
        try:
            deny = search.denied_ids(con)
            threads = search.load_threads(con, deny)
            terms = search.parse_terms("9100")
            taint = search.Taint(con, deny)
            search.tool_status_pass(taint, threads, terms, {})
            taint.tainted.clear()  # simulate a broken taint pass: every call becomes a candidate
            del fetched[:]
            candidates = [(r[0], r[1]) for r in con.execute(
                "SELECT rowid, thread_id FROM orchestration_v2_projection_turn_items WHERE thread_id IN (%s)"
                % ",".join("?" * len(TAINT_FORMS)), list(TAINT_FORMS))]
            del fetched[:]
            search.fetch_tool_matches(taint, threads, candidates, terms, {"commands", "outputs"}, {})
        finally:
            con.close()
        self.assertNotIn("SENTINEL_FORM_CALL", json.dumps(fetched))
        self.assertIn("SENTINEL_SIBLING", json.dumps(fetched))  # only the taint layer was switched off

    def test_unmappable_tool_calls_are_only_counted(self) -> None:
        _, result = self.ids("curl 127.0.0.1:9100", "--commands")
        self.assertEqual(result["stats"]["tool_calls_unmapped"], 1)

    def test_both_scan_modes_apply_the_same_exclusions(self) -> None:
        _, full = self.ids("9100 SENTINEL", "--commands", "--outputs")
        self.assertEqual(full["stats"]["tool_scan"], "full")
        _, narrow = self.ids("9100 SENTINEL", "--commands", "--outputs", "--project", "workbench")
        self.assertEqual(narrow["stats"]["tool_scan"], "per-thread")
        found, narrow_fleet = self.ids("9100 SENTINEL", "--commands", "--outputs", "--since", "2026-12-12")
        self.assert_absent((*DENIED_SENTINELS, *TAINT_SENTINELS, *EXCLUDED_THREADS),
                           json.dumps(full), json.dumps(narrow), json.dumps(narrow_fleet))

    def test_deeply_nested_payload_is_skipped_not_fatal(self) -> None:
        con = sqlite3.connect(self.db)
        payload = '{"type": "command_execution", "input": "curl 127.0.0.1:9100", "output": ' + "[" * 200000 + "]" * 200000 + "}"
        con.execute("INSERT INTO orchestration_v2_projection_turn_items VALUES (?,?,?,?,?)",
                    ("ti-deep", "t-edge", "command_execution", "2026-12-11T00:00:00Z", payload))
        con.commit()
        con.close()
        found, result = self.ids("curl 127.0.0.1:9100", "--commands")
        self.assertIn("t-guard", found)
        self.assertEqual(result["stats"]["tool_calls_unparsed"], 1)

    # --- secrets and caps ------------------------------------------------
    def test_tool_secrets_are_redacted_and_credential_reads_withheld(self) -> None:
        fake = FakeJev()
        code, out, err = self.run_search("9100", "--commands", "--outputs", "--json", "--top", "50", opener=fake)
        self.assertEqual(code, 0, err)
        _, dry, _ = self.run_search("9100", "--commands", "--outputs", "--dry-run", "--candidates", "50")
        _, plain, _ = self.run_search("9100", "--commands", "--outputs", "--no-jev", "--top", "50")
        self.assertGreaterEqual(json.loads(out)["stats"]["tool_outputs_withheld"], 1)
        found, _ = self.ids("9100", "--commands", "--outputs")
        self.assertIn("t-edge", found)                       # the command still matches, redacted
        self.assertIn("[redacted]", json.dumps(found["t-secret"]))
        self.assert_absent(TOOL_SECRETS, out, err, dry, plain, *fake.bodies)

    def test_snippets_are_capped_per_snippet_and_per_thread(self) -> None:
        found, _ = self.ids("9100", "--commands", "--outputs")
        for item in found.values():
            self.assertLessEqual(len(item.get("tool_excerpts", [])), search.MAX_TOOL_EXCERPTS)
            for excerpt in item.get("tool_excerpts", []):
                self.assertLessEqual(len(excerpt["text"]), search.TOOL_EXCERPT_CHARS + 2)
        _, dry, _ = self.run_search("9100", "--commands", "--outputs", "--dry-run", "--candidates", "50")
        for request in json.loads(dry)["requests"]:
            for record in request["state"]["threads"]:
                self.assertLessEqual(len(record.get("tool_excerpts", [])), search.MAX_TOOL_EXCERPTS)
                self.assertLessEqual(sum(map(len, record.get("tool_excerpts", []))),
                                     search.MAX_TOOL_EXCERPTS * (search.TOOL_EXCERPT_CHARS + 40))

    def test_text_beyond_the_read_cap_is_dropped_without_a_partial_secret(self) -> None:
        _, _, output = search.tool_texts({"type": "command_execution", "input": "x",
                                          "output": "a " * (search.TOOL_TEXT_CHARS // 2 - 3) + BIG_OUTPUT_SECRET})
        self.assertLessEqual(len(output), search.TOOL_TEXT_CHARS)
        self.assertNotIn("sk-or", output)

    def test_cut_is_linear_on_a_long_unbroken_output(self) -> None:
        started = time.monotonic()
        self.assertEqual(search._cut("a" * 400_000, 200_000), "")
        _, _, output = search.tool_texts({"type": "command_execution", "input": "x", "output": "b" * 104_000})
        self.assertEqual(output, "")
        self.assertLess(time.monotonic() - started, 2.0)

    def test_jev_sees_tool_excerpts_and_reports_cost(self) -> None:
        fake = FakeJev()
        result, _ = self.json_search("curl 127.0.0.1:9100", "--commands", opener=fake)
        self.assertTrue(result["jev"]["requests"] >= 1)
        bodies = [json.loads(b) for b in fake.bodies]
        records = [r for b in bodies for r in b["state"]["threads"]]
        guard = next(r for r in records if r["title"] == "1: Fleet CI cache guard")
        self.assertTrue(any("[command shell" in e and "127.0.0.1:9100" in e for e in guard["tool_excerpts"]))
        self.assertIn("tool_excerpts", bodies[0]["state"]["task"])

    def test_provider_transcripts_are_never_opened(self) -> None:
        home = self.base / "home"
        for folder in (".claude/projects/-home-user-Documents-Relationship", ".claude/projects/-work-Fleet",
                       ".codex/sessions/2026/12/18"):
            (home / folder).mkdir(parents=True)
        (home / ".claude/projects/-home-user-Documents-Relationship/s.jsonl").write_text(
            json.dumps({"cwd": DENIED_ROOT, "message": "SENTINEL_TRANSCRIPT curl 127.0.0.1:9100"}) + "\n")
        (home / ".claude/projects/-work-Fleet/unmapped.jsonl").write_text(
            json.dumps({"sessionId": "nobody", "message": "SENTINEL_TRANSCRIPT curl 127.0.0.1:9100"}) + "\n")
        (home / ".codex/sessions/2026/12/18/rollout-x.jsonl").write_text("SENTINEL_TRANSCRIPT curl 127.0.0.1:9100\n")
        opened = []
        real_open = open

        def spy(file, *args, **kwargs):
            opened.append(str(file))
            return real_open(file, *args, **kwargs)

        env = dict(self.env, HOME=str(home))
        with patch("builtins.open", spy), patch("io.open", spy):
            code, out, err = self.run_search("curl 127.0.0.1:9100", "--commands", "--outputs", "--json", env=env,
                                             opener=FakeJev())
        self.assertEqual(code, 0, err)
        self.assertNotIn("SENTINEL_TRANSCRIPT", out + err)
        self.assertFalse([p for p in opened if ".claude" in p or ".codex" in p], opened)

    def test_missing_turn_items_table_is_reported_only_when_asked(self) -> None:
        con = sqlite3.connect(self.db)
        con.execute("DROP TABLE orchestration_v2_projection_turn_items")
        con.commit()
        con.close()
        result, _ = self.json_search("cache guard", "--no-jev")
        self.assertTrue(result["results"])
        code, out, err = self.run_search("cache guard", "--no-jev", "--commands")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(err)["error"], "unsupported_state_schema")


class RedactionTests(unittest.TestCase):
    def test_common_credentials_are_redacted_and_ordinary_ids_kept(self) -> None:
        text = ("token: abc123secretvalue password=\"p@ss word\" Bearer abcdefghijklmnop1234 "
                "https://user:pw@example.test/x -----BEGIN OPENSSH PRIVATE KEY-----\nAAAA\n-----END OPENSSH PRIVATE KEY----- "
                "xoxb-1234567890-abcdef syt_abcdefghijklmnop eyJhbGciOiJI.eyJzdWIiOiIx.c2lnbmF0dXJl")
        cleaned = search.redact(text)
        for secret in ("abc123secretvalue", "p@ss word", "abcdefghijklmnop1234", "user:pw@", "AAAA",
                       "xoxb-1234567890", "syt_abcdefghijklmnop", "eyJhbGciOiJI"):
            self.assertNotIn(secret, cleaned)
        kept = "thread mcp:launch:90e3795c07d5c50725f14eb005f0a134e7c41e4f0fedac47d09c543c3dc248a0 at 82f8536"
        self.assertEqual(search.redact(kept), kept)

    def test_command_line_and_header_credentials_are_redacted(self) -> None:
        cases = {
            "curl -H 'Authorization: Basic dXNlcjpwYXNz' x": "dXNlcjpwYXNz",
            'curl -H "Authorization: token abcdef0123456789" x': "abcdef0123456789",
            "curl -H 'X-Api-Key: k3y-v4lue' x": "k3y-v4lue",
            "curl -H 'Cookie: session=abc123' x": "abc123",
            "GH_TOKEN=ghx-123 gh pr list": "ghx-123",
            "export DB_PASSWORD='p a s s' && run": "p a s s",
            "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG psql": "wJalrXUtnFEMI",
            "mysql --password=s3cr3t db": "s3cr3t",
            "tool --token abc.def.ghi run": "abc.def.ghi",
            "curl -u admin:hunter2 https://x": "hunter2",
            "key AIzaSyA1234567890abcdefghijklmnopqrstuv": "AIzaSyA1234567890",
            "tskey-auth-kAbCdEf123456CNTRL-xyz": "kAbCdEf123456",
            "hf_abcdefghijklmnopqrstuvwxyz": "hf_abcdefghijklmnop",
            "-----BEGIN RSA PRIVATE KEY-----\nMIIEow\n-----END RSA PRIVATE KEY-----": "MIIEow",
        }
        for text, secret in cases.items():
            self.assertNotIn(secret, search.redact(text), text)
        for kept in ("git log --author=me", "GIT_AUTHOR_NAME=me git commit", "curl -s 127.0.0.1:9100/metrics"):
            self.assertEqual(search.redact(kept), kept)

    def test_review_redaction_gaps_are_closed(self) -> None:
        cases = {
            "secret 0123456789abcdef0123456789abcdef in a log": "0123456789abcdef0123456789abcdef",
            "api_key=0123456789abcdef0123": "0123456789abcdef0123",
            '{"key": "abc123def456ghi789"}': "abc123def456ghi789",
            "deploy_key: 9f8e7d6c5b4a39281706": "9f8e7d6c5b4a39281706",
            "mysql -uroot -phunter2pw db": "hunter2pw",
            "mysqldump --single-transaction -p's3 cr3t' db": "s3 cr3t",
            "pass: hunter2pw": "hunter2pw",
            "header Basic dXNlcjpwYXNz sent": "dXNlcjpwYXNz",
            '{\\"password\\":\\"x-hunter-2\\"}': "x-hunter-2",
            '{\\"api_key\\": \\"k-abc-123\\"}': "k-abc-123",
        }
        for text, secret in cases.items():
            self.assertNotIn(secret, search.redact(text), text)

    def test_redaction_keeps_what_is_not_a_secret(self) -> None:
        self.assertEqual(search.redact("https://user:pw@example.test/x"), "https://[redacted]@example.test/x")
        for kept in ("sort -u file | uniq", "git log -u", "basic setup done", "basic configuration",
                     "mcp:launch:90e3795c07d5c50725f14eb005f0a134e7c41e4f0fedac47d09c543c3dc248a0",
                     "mkdir -p build", "bypass: true"):
            self.assertEqual(search.redact(kept), kept)
        self.assertEqual(search.redact("curl -u admin:hunter2 x"), "curl -u [redacted] x")

    def test_redaction_is_fast_on_long_adversarial_text(self) -> None:
        started = time.monotonic()
        for text in ("A" * 100_000, "a1" * 50_000, '"' * 100_000, "\\" * 50_000, "key=" + "a1" * 50_000,
                     "pass: " + '"' + "a" * 99_000, "Basic " + "A" * 100_000):
            search.redact(text)
        self.assertLess(time.monotonic() - started, 5.0)

    def test_review_secret_sources_are_recognised(self) -> None:
        for command in ("cat ~/.claude/.credentials.json", "jq . ~/.codex/auth.json", "cat ~/.config/gh/hosts.yml",
                        "gh auth token", "cat ~/.docker/config.json", "kubectl --kubeconfig ~/.kube/config get po",
                        "printenv OPENROUTER_API_KEY", "echo $GH_TOKEN", "echo \"${API_KEY}\"", "cat token.txt",
                        "cat deploy/secrets.yaml", "cat secrets.yml", "python3 -c 'import os; print(os.environ)'",
                        "node -e 'console.log(process.env)'"):
            self.assertTrue(search.SECRET_SOURCE.search(command), command)

    def test_secret_sources_are_recognised(self) -> None:
        for command in ("cat ~/.env", "cat jev/.env.local", "cat ~/.netrc", "cat Fleet/auth/token.json", "env",
                        "printenv | sort", "cat ~/.ssh/id_ed25519", "cat server.pem", "pass show mail",
                        "mcp__t3-code__request_secret", "cat /proc/1/environ"):
            self.assertTrue(search.SECRET_SOURCE.search(command), command)
        for command in ("curl -s 127.0.0.1:9100/metrics", "git status", "rg environment src/", "ls envs/"):
            self.assertFalse(search.SECRET_SOURCE.search(command), command)


if __name__ == "__main__":
    unittest.main()
