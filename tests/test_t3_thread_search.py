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
    """)
    projects = [("p-fleet", "Fleet", "/work/Fleet"), ("p-bench", "Workbench", "/work/workbench"),
                (DENIED_PROJECT, "Relationship", DENIED_ROOT),
                ("p-moved", "Moved", DENIED_ROOT + "/sub")]
    con.executemany("INSERT INTO projection_projects VALUES (?,?,?)", projects)
    threads = [
        ("t-guard", "p-fleet", "1: Fleet CI cache guard", "2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", None, None, thread_payload(branch="fleet/cache-guard")),
        ("t-mention", "p-bench", "2: Milestone K: verification", "2026-11-01T00:00:00Z", "2026-11-20T00:00:00Z", None, None, thread_payload()),
        ("t-decision", "p-bench", "2: Decision log", "2026-12-01T00:00:00Z", "2026-12-02T00:00:00Z", None, None, thread_payload()),
        ("t-archived", "p-fleet", "3: Old cache guard spike", "2026-10-01T00:00:00Z", "2026-10-02T00:00:00Z", "2026-10-03T00:00:00Z", None, thread_payload()),
        ("t-deleted", "p-fleet", "3: Deleted cache guard", "2026-10-01T00:00:00Z", "2026-10-02T00:00:00Z", None, "2026-10-03T00:00:00Z", thread_payload()),
        ("t-self", "p-fleet", "2: Me, searching cache guard", "2026-12-18T00:00:00Z", "2026-12-18T00:00:00Z", None, None, thread_payload()),
        ("t-secret", "p-fleet", "3: Key rotation", "2026-12-05T00:00:00Z", "2026-12-06T00:00:00Z", None, None, thread_payload()),
        (DENIED_THREAD, "p-fleet", "SENTINEL_DENIED_THREAD cache guard", "2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", None, None, thread_payload()),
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
    con.executemany("INSERT INTO orchestration_v2_projection_threads VALUES (?,?,?,?,?,?,?,?)", threads)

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
        # Messages a denied thread sent or delivered into an allowed thread.
        message(10, "t-guard", "user", "SENTINEL_SENT: cache guard notes from a private thread", senderThreadId=DENIED_THREAD),
        message(11, "t-guard", "user", "SENTINEL_NOTIFY: cache guard child finished",
                notification={"source": {"kind": "task", "childThreadId": "t-child"}}),
        message(12, "t-guard", "user", "SENTINEL_COMPLETION: cache guard result",
                delegatedCompletion={"taskIds": ["node:delegated-task:command%3Amcp%3Aabc%3Adelegate-task%3Aff00"]}),
        message(13, "t-guard", "assistant", f"SENTINEL_MENTION: cache guard, see {DENIED_THREAD}"),
        # A thread the denied thread launched: T3 records no lineage, only the first message's sender.
        message(14, "t-launched", "user", "SENTINEL_LAUNCHED brief: cache guard", "2026-12-10T00:00:01Z", senderThreadId=DENIED_THREAD),
        message(15, "t-launched", "assistant", "SENTINEL_LAUNCHED reply: cache guard"),
        message(16, "t-edge", "assistant", "edge cache guard " + "x " * 196 + EDGE_SECRET + " tail"),
    ]
    for i, (thread, sentinel) in enumerate([(DENIED_THREAD, "SENTINEL_DENIED_THREAD"), ("t-denied-project", "SENTINEL_DENIED_PROJECT"),
                                            ("t-workspace", "SENTINEL_WORKSPACE"), ("t-child", "SENTINEL_CHILD"),
                                            ("t-grandchild", "SENTINEL_GRANDCHILD"), ("t-fork", "SENTINEL_FORK"),
                                            ("t-worktree", "SENTINEL_WORKTREE")], start=20):
        messages.append(message(i, thread, "assistant", f"{sentinel}: CI cache guard notes"))
    con.executemany("INSERT INTO orchestration_v2_projection_messages VALUES (?,?,?,?,?)", messages)
    con.commit()
    con.close()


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


if __name__ == "__main__":
    unittest.main()
