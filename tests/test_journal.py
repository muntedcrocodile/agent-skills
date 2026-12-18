from __future__ import annotations

from contextlib import closing
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import socket
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
from urllib.parse import quote
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "journal/scripts"
SCRIPT = SCRIPTS / "journal.py"
sys.path.insert(0, str(SCRIPTS))
import journal  # noqa: E402
import journal_server  # noqa: E402

TOKEN = "test-token-0123456789abcdef"
HOST = "testhost"


def clean_environment(**extra: str) -> dict:
    """The parent environment without harness ids, journal settings or real config."""
    environment = {k: v for k, v in os.environ.items()
                   if not (k in journal.KNOWN_ID_ENV or k.startswith(("CODEX_", "OPENCODE", "JOURNAL_")))}
    environment.update(extra)
    return environment


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Stub:
    """A local HTTP server answering every request with a fixed status (no journal header)."""

    def __init__(self, status: int, body: bytes = b"<h1>nope</h1>") -> None:
        class Handler(BaseHTTPRequestHandler):
            def answer(self) -> None:
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = answer

            def log_message(self, *args) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class Hanging:
    """Accepts connections and never answers; counts them."""

    def __init__(self) -> None:
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(64)
        self.connections: list[socket.socket] = []
        self.url = f"http://127.0.0.1:{self.listener.getsockname()[1]}"
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self) -> None:
        while True:
            try:
                self.connections.append(self.listener.accept()[0])
            except OSError:
                return

    def close(self) -> None:
        self.listener.close()
        for connection in self.connections:
            connection.close()


class ServiceCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name)
        self.db = self.base / "journal.db"
        self.start_server()
        self.env = clean_environment(JOURNAL_URL=self.url, JOURNAL_TOKEN=TOKEN, JOURNAL_TIMEOUT="5",
                                     XDG_STATE_HOME=str(self.base / "state"), JOURNAL_HOST=HOST,
                                     JOURNAL_ENV_FILE=str(self.base / "absent.env"))
        patcher = mock.patch.dict(os.environ, {"JOURNAL_HOST": HOST, "JOURNAL_ENV_FILE": str(self.base / "absent.env")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.project = self.repo("demo", "https://example.com/team/demo.git")

    def start_server(self, port: int = 0, public_hosts: tuple[str, ...] = ()) -> None:
        self.server = journal_server.make_server(self.db, TOKEN, "127.0.0.1", port, public_hosts)
        self.server.log_writes = False
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def stop_server(self) -> None:
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

    def tearDown(self) -> None:
        self.stop_server()
        self.temporary.cleanup()

    def repo(self, name: str, remote: str | None = None) -> Path:
        path = self.base / name
        path.mkdir()
        subprocess.run(["git", "init", "-q", str(path)], check=True)
        if remote:
            subprocess.run(["git", "-C", str(path), "remote", "add", "origin", remote], check=True)
        return path

    def run_cli(self, *arguments: str, project: Path | None = None, env: dict | None = None,
                check: bool = True) -> subprocess.CompletedProcess:
        result = subprocess.run([sys.executable, str(SCRIPT), "--project", str(project or self.project), *arguments],
                                capture_output=True, text=True, env=env or self.env)
        if check and result.returncode != 0:
            self.fail(f"journal.py {' '.join(arguments)} failed: {result.stderr}")
        return result

    def cli(self, *arguments: str, project: Path | None = None) -> str:
        return self.run_cli(*arguments, project=project).stdout

    def api(self, method: str, path: str, body: dict | None = None, token: str | None = TOKEN,
            host: str | None = None) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        headers = {"Content-Type": "application/json"}
        if host:
            headers["Host"] = host
        if token:
            headers["Authorization"] = "Bearer " + token
        connection.request(method, path, json.dumps(body) if body is not None else None, headers)
        response = connection.getresponse()
        raw = response.read()
        connection.close()
        try:
            return response.status, json.loads(raw)
        except ValueError:
            return response.status, {"raw": raw.decode()}

    def page(self, path: str) -> tuple[int, str]:
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        connection.request("GET", path)
        response = connection.getresponse()
        body = response.read().decode()
        connection.close()
        return response.status, body

    def project_id(self, project: Path | None = None) -> str:
        return journal.project_identity(project or self.project)[0]

    def entries(self, project: Path | None = None) -> list[dict]:
        identity = journal.encode_project(self.project_id(project))
        status, body = self.api("GET", f"/api/projects/{identity}/entries?all=1")
        self.assertEqual(status, 200, body)
        return body["entries"]

    def project_page(self, project: Path | None = None) -> str:
        status, body = self.page(f"/p/{journal.encode_project(self.project_id(project))}/")
        self.assertEqual(status, 200, body)
        return body


class CliParityTests(ServiceCase):
    def test_add_prints_message_then_live_url_and_writes_nothing_locally(self) -> None:
        lines = self.cli("add", "--key", "Bad Thing", "--title", "A bad thing").splitlines()
        url = f"{self.url}/p/example.com/team/demo/"
        self.assertEqual(lines, ["added bad-thing [TODO]", url])
        self.assertEqual(self.cli("path").strip(), url)
        self.assertEqual(self.cli("render").strip(), url)
        self.assertFalse((self.project / ".agent-journal").exists())
        exclude = self.project / ".git/info/exclude"
        self.assertNotIn("agent-journal", exclude.read_text() if exclude.exists() else "")

    def test_open_items_are_not_added_again(self) -> None:
        self.cli("add", "--key", "Bad Thing", "--title", "A bad thing")
        self.cli("set", "bad-thing", "IGNORED")
        output = self.cli("add", "--key", "other", "--title", "a BAD thing!")
        self.assertIn("exists bad-thing [IGNORED]; not added again", output)
        self.assertEqual([(e["key"], e["status"]) for e in self.entries()], [("bad-thing", "IGNORED")])

    def test_done_item_reoccurs_in_active_section(self) -> None:
        self.cli("add", "--key", "leak", "--title", "Leak")
        self.cli("set", "leak", "DONE")
        page = self.project_page()
        self.assertIn("Nothing open.", page.split("<details>")[0])
        self.assertIn("[DONE]", page.split("<details>")[1])
        self.assertNotIn("[DONE]", page.split("<details>")[2])
        self.assertIn("reoccured leak [REOCCURED]", self.cli("add", "--key", "leak", "--title", "Leak"))
        entry = self.entries()[0]
        self.assertEqual((entry["status"], entry["occurrences"]), ("REOCCURED", 2))
        self.assertEqual(entry["history"][-1]["note"], "Encountered again after being marked DONE")
        active, done, _ = self.project_page().split("<details>")
        self.assertIn("[REOCCURED]", active)
        self.assertIn("No completed items.", done)

    def test_ignored_items_are_collapsed_quiet_and_listed_with_all(self) -> None:
        self.cli("add", "--key", "noise", "--title", "Noise")
        self.cli("set", "noise", "IGNORED", "--note", "User: not now")
        self.assertIn("not added again", self.cli("add", "--key", "noise", "--title", "Noise"))
        self.assertEqual(self.cli("list").strip(), "(no entries)")
        self.assertEqual(self.cli("list", "--all").strip(), "[IGNORED] noise: Noise")
        active, _, ignored = self.project_page().split("<details>")
        self.assertIn("Nothing open.", active)
        self.assertIn("Ignored (1)", ignored)
        self.assertIn("User: not now", ignored)

    def test_active_order_escaping_tags_and_root_discovery(self) -> None:
        (self.project / "sub").mkdir()
        self.run_cli("add", "--key", "a", "--title", "<script>x</script> {{done}}", "--where", "a.py:1",
                     project=self.project / "sub")
        self.cli("add", "--key", "b", "--title", "Doing", "--status", "DOING", "--tag", "Idea", "--tag", "ux",
                 "--by", "<b>agent</b>")
        page = self.project_page()
        self.assertLess(page.index("[DOING]"), page.index("[TODO]"))
        self.assertIn("&lt;script&gt;x&lt;/script&gt; {{done}}", page)
        self.assertNotIn("<script>x", page)
        self.assertIn("by &lt;b&gt;agent&lt;/b&gt;", page)
        self.assertNotIn("<b>agent", page)
        self.assertIn('<span class="tag">idea</span>', page)
        self.assertEqual(self.cli("list").splitlines(), ["[TODO] a: <script>x</script> {{done}} (a.py:1)", "[DOING] b: Doing #idea #ux"])

    def test_unknown_key_fails(self) -> None:
        result = self.run_cli("set", "nope", "DONE", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No journal entry with key 'nope'; run list to see keys.", result.stderr)

    def test_missing_configuration_is_explained(self) -> None:
        env = {k: v for k, v in self.env.items() if k not in ("JOURNAL_URL", "JOURNAL_TOKEN")}
        result = self.run_cli("list", env=env, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("JOURNAL_URL and JOURNAL_TOKEN", result.stderr)

    def test_env_file_is_used_and_must_be_private(self) -> None:
        env_file = self.base / "journal.env"
        env_file.write_text(f"JOURNAL_URL={self.url}\nexport JOURNAL_TOKEN='{TOKEN}'\n")
        env_file.chmod(0o644)
        env = {k: v for k, v in self.env.items() if k not in ("JOURNAL_URL", "JOURNAL_TOKEN")}
        env["JOURNAL_ENV_FILE"] = str(env_file)
        result = self.run_cli("list", env=env, check=False)
        self.assertIn("mode 0600", result.stderr)
        env_file.chmod(0o600)
        self.assertEqual(self.run_cli("list", env=env).stdout.strip(), "(no entries)")


class IsolationTests(ServiceCase):
    def setUp(self) -> None:
        super().setUp()
        self.other = self.repo("other", "git@example.com:team/other.git")

    def test_same_key_and_title_stay_independent(self) -> None:
        for project in (self.project, self.other):
            self.assertIn("added shared [TODO]", self.cli("add", "--key", "shared", "--title", "Same title", project=project))
        self.cli("set", "shared", "DONE", project=self.project)
        self.assertEqual(self.cli("list", project=self.other).strip(), "[TODO] shared: Same title")
        self.assertEqual(self.cli("list", project=self.project).strip(), "(no entries)")
        self.assertIn("reoccured", self.cli("add", "--key", "x", "--title", "Same title", project=self.project))
        self.assertIn("exists shared [TODO]", self.cli("add", "--key", "x", "--title", "Same title", project=self.other))
        self.assertEqual([(e["status"], e["occurrences"]) for e in self.entries(self.project)], [("REOCCURED", 2)])
        self.assertEqual([(e["status"], e["occurrences"]) for e in self.entries(self.other)], [("TODO", 1)])
        self.assertNotEqual(self.cli("path", project=self.project), self.cli("path", project=self.other))

    def test_set_from_another_project_fails(self) -> None:
        self.cli("add", "--key", "only-a", "--title", "Only in A", project=self.project)
        result = self.run_cli("set", "only-a", "DONE", project=self.other, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No journal entry with key 'only-a'", result.stderr)
        self.assertEqual(self.entries(self.project)[0]["status"], "TODO")
        self.assertEqual(self.entries(self.other), [])

    def test_title_dedupe_is_per_project(self) -> None:
        self.cli("add", "--key", "a", "--title", "Flaky test", project=self.project)
        self.assertIn("added b [TODO]", self.cli("add", "--key", "b", "--title", "Flaky test", project=self.other))

    def test_path_tricks_cannot_reach_another_project(self) -> None:
        self.cli("add", "--key", "secret-a", "--title", "A only", project=self.project)
        a = self.project_id(self.project)
        self.assertEqual(a, "example.com/team/demo")
        tricks = [
            "/api/projects/example.com/team/other/../demo/entries?all=1",
            "/api/projects/example.com/team/other/%2E%2E/demo/entries?all=1",
            "/api/projects/example.com%2Fteam%2Fdemo/entries?all=1",
            "/api/projects/example.com%2fteam%2fdemo/entries?all=1",
            "/api/projects/example.com/team//demo/entries?all=1",
            "/api/projects/example.com/team/./demo/entries?all=1",
            "/api/projects/example.com/team/demo%00/entries?all=1",
            "/api/projects/entries",
        ]
        for path in tricks:
            status, body = self.api("GET", path)
            self.assertIn(status, (400, 404), path)
            self.assertNotIn("secret-a", json.dumps(body), path)
        for path in ("/api/projects/EXAMPLE.com/team/demo/entries?all=1", "/api/projects/example.com/Team/Demo/entries?all=1",
                     "/api/projects/example.com/team/demo.git/entries?all=1"):
            status, body = self.api("GET", path)
            self.assertEqual((status, body["entries"]), (200, []), path)
        status, body = self.api("POST", "/api/projects/example.com/team/other/../demo/status", {"key": "secret-a", "status": "DONE"})
        self.assertEqual(status, 400)
        status, _ = self.api("POST", "/api/projects/EXAMPLE.com/team/demo/status", {"key": "secret-a", "status": "DONE"})
        self.assertEqual(status, 404)
        self.assertEqual(self.entries(self.project)[0]["status"], "TODO")
        for path in ("/p/example.com/team/other/../demo/", "/p/example.com%2Fteam%2Fdemo/"):
            status, body = self.page(path)
            self.assertNotEqual(status, 200)
            self.assertNotIn("A only", body)


class ProjectIdentityTests(unittest.TestCase):
    def test_remote_urls_normalise(self) -> None:
        cases = {
            "https://github.com/Owner/Repo.git": "github.com/owner/repo",
            "https://user:pw@GitHub.com:443/Owner/Repo.git/": "github.com/owner/repo",
            "git@github.com:Owner/Repo.git": "github.com/owner/repo",
            "ssh://git@GITHUB.com:22/Owner/Repo": "github.com/owner/repo",
            "https://GitLab.com/Group/Sub/Project.git?ref=x#frag": "gitlab.com/group/sub/project",
            "https://codeberg.org/Owner/Repo": "codeberg.org/owner/repo",
            "https://Example.org/Owner/Repo.git": "example.org/Owner/Repo",
            "https://token@example.org:8443/Owner/Repo.git?x=1": "example.org:8443/Owner/Repo",
            "ssh://git@example.org:2222/team/repo.git": "example.org:2222/team/repo",
            "git@example.org:team/repo.git#main": "example.org/team/repo",
            "git://example.org//group/sub/project.git": "example.org/group/sub/project",
            "https://example.org/a/../b": None,
        }
        for url, expected in cases.items():
            self.assertEqual(journal.normalise_remote(url, host="h"), expected, url)
        self.assertEqual(journal.normalise_remote("/srv/git/repo.git", host="h"), "local/h/srv/git/repo")
        self.assertEqual(journal.normalise_remote("file:///srv/git/repo.git/", host="h"), "local/h/srv/git/repo")
        self.assertEqual(journal.normalise_remote("../up.git", Path("/work/clone"), host="h"), "local/h/work/up")

    def test_host_part(self) -> None:
        with mock.patch.dict(os.environ, {"JOURNAL_HOST": "My-Qube", "JOURNAL_ENV_FILE": "/nonexistent"}):
            self.assertEqual(journal.hostname(), "my-qube")
        with mock.patch.dict(os.environ, {"JOURNAL_ENV_FILE": "/nonexistent"}):
            os.environ.pop("JOURNAL_HOST", None)
            with mock.patch.object(journal, "tailscale_name", return_value="Node-1"):
                self.assertEqual(journal.hostname(), "node-1")
            with mock.patch.object(journal, "tailscale_name", return_value=None):
                self.assertEqual(journal.hostname(), socket.gethostname().lower())
        with mock.patch.dict(os.environ, {"JOURNAL_HOST": "bad/host"}):
            with self.assertRaises(journal.ConfigError):
                journal.hostname()

    def test_identity_rules(self) -> None:
        host = "idhost"
        patcher = mock.patch.dict(os.environ, {"JOURNAL_HOST": host})
        patcher.start()
        self.addCleanup(patcher.stop)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            plain = base / "plain"
            plain.mkdir()
            self.assertEqual(journal.project_identity(plain), (f"local/{host}{plain}", "plain"))
            main = base / "main"
            subprocess.run(["git", "init", "-q", str(main)], check=True)
            git = ["git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@example.com"]
            subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "init"], check=True)
            subprocess.run([*git, "worktree", "add", "-q", str(base / "linked")], check=True)
            expected = (f"local/{host}{main}", "main")
            self.assertEqual(journal.project_identity(main), expected)
            self.assertEqual(journal.project_identity(base / "linked"), expected)
            subprocess.run([*git, "remote", "add", "upstream", "https://example.com/z/up.git"], check=True)
            subprocess.run([*git, "remote", "add", "mirror", "https://example.com/z/mirror.git"], check=True)
            self.assertEqual(journal.project_identity(base / "linked")[0], "example.com/z/mirror")
            subprocess.run([*git, "remote", "add", "origin", "git@example.com:z/real.git"], check=True)
            self.assertEqual(journal.project_identity(main), ("example.com/z/real", "real"))
            self.assertEqual(journal.project_identity(base / "linked")[0], "example.com/z/real")


class AuthAndValidationTests(ServiceCase):
    def test_api_requires_the_token_and_pages_do_not(self) -> None:
        for token in (None, "wrong-token-0123456789", TOKEN + "x"):
            status, body = self.api("GET", "/api/projects/example.com/team/demo/entries", token=token)
            self.assertEqual((status, body["error"]), (401, "unauthorized"))
        self.assertEqual(self.page("/healthz")[0], 200)
        self.assertEqual(self.page("/")[0], 200)

    def test_wrong_token_fails_loudly_and_is_not_queued(self) -> None:
        env = {**self.env, "JOURNAL_TOKEN": "wrong-token-0123456789"}
        result = self.run_cli("add", "--key", "k", "--title", "T", env=env, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("rejected the token", result.stderr)
        self.assertFalse((self.base / "state/agent-journal/queue.jsonl").exists())

    def test_server_refuses_to_start_without_a_token(self) -> None:
        with self.assertRaises(journal.ConfigError):
            journal_server.make_server(self.base / "x.db", "", "127.0.0.1", 0)
        result = subprocess.run([sys.executable, str(SCRIPTS / "journal_server.py"), "--port", "0"], capture_output=True,
                                text=True, env=clean_environment(JOURNAL_ENV_FILE=str(self.base / "absent.env"),
                                                                 JOURNAL_DB=str(self.base / "y.db")), timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("JOURNAL_TOKEN", result.stderr)

    def test_validation_errors_are_json(self) -> None:
        path = "/api/projects/example.com/team/demo/entries"
        cases = [({"key": "k", "title": "t", "status": "IGNORED"}, "invalid_status"),
                 ({"key": "k", "title": "x" * 1001}, "field_too_long"),
                 ({"key": "k"}, "missing_field"),
                 ({"key": "k", "title": "t", "tags": "bug"}, "invalid_field"),
                 ({"key": "k", "title": "t", "at": "yesterday"}, "invalid_field")]
        for body, code in cases:
            status, response = self.api("POST", path, body)
            self.assertEqual((status, response["error"]), (400, code), body)
        status, response = self.api("POST", "/api/projects/example.com/team/demo/status", {"key": "k", "status": "WAT"})
        self.assertEqual((status, response["error"]), (400, "invalid_status"))
        status, response = self.api("POST", path, {"key": "k", "title": "t", "detail": "x" * (2 * 1024 * 1024)})
        self.assertEqual((status, response["error"]), (413, "too_large"))
        self.assertEqual(self.entries(), [])

    def test_timestamps_and_content_length_are_checked(self) -> None:
        path = "/api/projects/example.com/team/demo/entries"
        for at in ("0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59-01:00"):
            status, response = self.api("POST", path, {"key": "k", "title": "t", "at": at})
            self.assertEqual((status, response["error"]), (400, "invalid_field"), at)
        with socket.create_connection(("127.0.0.1", self.server.server_address[1]), timeout=10) as raw:
            raw.sendall(f"POST {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {TOKEN}\r\n".encode()
                        + "Content-Length: \u00b2\r\n\r\nxx".encode("latin-1"))
            self.assertIn(b" 411 ", raw.recv(4096).split(b"\r\n")[0] + b" ")

    def test_host_header_is_checked(self) -> None:
        self.assertEqual(self.api("GET", "/api/projects/a/b/entries", host="evil.example")[0], 421)
        self.assertEqual(self.api("GET", "/api/projects/a/b/entries", host="localhost:9")[0], 200)
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        connection.request("GET", "/", headers={"Host": "rebound.example"})
        self.assertEqual(connection.getresponse().status, 421)
        connection.close()
        self.stop_server()
        self.start_server(public_hosts=("Journal.example.ts.net",))
        self.assertEqual(self.api("GET", "/api/projects/a/b/entries", host="journal.example.ts.net:8445")[0], 200)
        self.assertEqual(self.api("GET", "/api/projects/a/b/entries", host="other.example.ts.net")[0], 421)
        self.stop_server()
        self.start_server(public_hosts=("journal.example.ts.net:8445",))
        self.assertEqual(self.api("GET", "/api/projects/a/b/entries", host="journal.example.ts.net:8445")[0], 200)
        self.assertEqual(self.api("GET", "/api/projects/a/b/entries", host="journal.example.ts.net:9999")[0], 421)

    def test_schema_is_versioned_and_backup_works(self) -> None:
        self.cli("add", "--key", "k", "--title", "T")
        self.assertEqual(journal_server.init_db(self.db), 1)
        with closing(sqlite3.connect(self.db)) as connection:
            self.assertEqual(connection.execute("SELECT version FROM schema_migrations").fetchall(), [(1,)])
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        copy = journal_server.backup(self.db, self.base / "copy.db")
        self.assertEqual(stat.S_IMODE(copy.stat().st_mode), 0o600)
        with closing(sqlite3.connect(copy)) as connection:
            self.assertEqual(connection.execute("SELECT key FROM entries").fetchall(), [("k",)])


class AttributionTests(ServiceCase):
    def test_origin_is_recorded_without_secrets(self) -> None:
        git = ["git", "-C", str(self.project), "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "init"], check=True)
        subprocess.run([*git, "checkout", "-q", "-b", "feature/x"], check=True)
        env = {**self.env, "T3CODE_THREAD_ID": "thread-123", "CODEX_THREAD_ID": "codex-thread-9",
               "CODEX_SESSION_TOKEN": "leak-1", "CODEX_API_KEY": "leak-2", "OPENCODE_SESSION_ID": "oc-5",
               "OPENCODE_SESSION_SECRET": "leak-3", "CLAUDE_CODE_SESSION_ID": "cc-7", "CLAUDECODE": "1",
               "CLAUDE_CODE_MESSAGING_TOKEN": "leak-4", "MY_PASSWORD": "leak-5", "AI_AGENT": "claude-code_test",
               "CODEX_THREAD_AUTH": "leak-6", "JOURNAL_BY": "1: Env label", "CLAUDE_CODE_CHILD_SESSION": "1"}
        self.run_cli("add", "--key", "k", "--title", "T", "--by", "2: Milestone F / implementation subagent", env=env)
        self.run_cli("set", "k", "DOING", env=env)
        entry = self.entries()[0]
        origin = entry["origin"]
        self.assertEqual(origin["by"], "2: Milestone F / implementation subagent")
        self.assertEqual(origin["env"], {"AI_AGENT": "claude-code_test", "CLAUDECODE": "1",
                                         "CLAUDE_CODE_CHILD_SESSION": "1", "CLAUDE_CODE_SESSION_ID": "cc-7",
                                         "CODEX_THREAD_ID": "codex-thread-9", "OPENCODE_SESSION_ID": "oc-5",
                                         "T3CODE_THREAD_ID": "thread-123"})
        self.assertEqual(origin["branch"], "feature/x")
        self.assertEqual(Path(origin["worktree"]), self.project.resolve())
        self.assertEqual(len(origin["commit"]), 40)
        self.assertEqual(origin["host"], HOST)
        self.assertTrue(origin["parent"])
        self.assertIn("user", origin)
        self.assertIn("cwd", origin)
        self.assertEqual([h["origin"].get("by") for h in entry["history"]], ["2: Milestone F / implementation subagent", "1: Env label"])
        with closing(sqlite3.connect(self.db)) as connection:
            dump = "\n".join(connection.iterdump())
        for secret in ("leak-1", "leak-2", "leak-3", "leak-4", "leak-5", "leak-6"):
            self.assertNotIn(secret, dump)
        self.assertEqual(self.run_cli("list", env=env).stdout.strip(), "[DOING] k: T")
        self.assertEqual(self.run_cli("list", "--origin", env=env).stdout.splitlines()[1].strip(),
                         f"by 1: Env label · thread thread-123 · on {HOST} · branch feature/x")
        self.assertIn("by 1: Env label · thread thread-123", self.project_page())

    def test_server_filters_secret_env_names_too(self) -> None:
        status, _ = self.api("POST", "/api/projects/example.com/team/demo/entries", {
            "key": "k", "title": "t", "origin": {"by": "x", "env": {"CODEX_SESSION_KEY": "leak", "CODEX_THREAD_ID": "ok"},
                                                 "password": "leak"}})
        self.assertEqual(status, 200)
        self.assertEqual(self.entries()[0]["origin"], {"by": "x", "env": {"CODEX_THREAD_ID": "ok"}})


class QueueTests(ServiceCase):
    def queue_dir(self) -> Path:
        return self.base / "state/agent-journal"

    def test_writes_queue_while_down_and_flush_in_order(self) -> None:
        down = {**self.env, "JOURNAL_URL": f"http://127.0.0.1:{free_port()}"}
        result = self.run_cli("add", "--key", "Late", "--title", "Written offline", "--by", "offline agent", env=down)
        self.assertEqual(result.stdout.strip(), "queued late; the journal service is unreachable")
        self.assertIn("queued late", self.run_cli("set", "late", "DOING", "--note", "started", env=down).stdout)
        failed = self.run_cli("list", env=down, check=False)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("unreachable", failed.stderr)
        self.assertNotEqual(self.run_cli("path", env=down, check=False).returncode, 0)
        self.assertEqual(stat.S_IMODE(self.queue_dir().stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.queue_dir() / "queue.jsonl").stat().st_mode), 0o600)
        queued = [json.loads(line) for line in (self.queue_dir() / "queue.jsonl").read_text().splitlines()]
        self.assertEqual([item["action"] for item in queued], ["add", "set"])
        self.assertNotIn(TOKEN, (self.queue_dir() / "queue.jsonl").read_text())
        self.assertEqual(self.entries(), [])
        self.assertEqual(self.cli("list").strip(), "[DOING] late: Written offline")
        self.assertFalse((self.queue_dir() / "queue.jsonl").exists())
        entry = self.entries()[0]
        self.assertEqual(entry["created"], queued[0]["payload"]["at"])
        self.assertEqual([(h["status"], h["at"]) for h in entry["history"]],
                         [("TODO", queued[0]["payload"]["at"]), ("DOING", queued[1]["payload"]["at"])])
        self.assertEqual(entry["origin"]["by"], "offline agent")

    def test_server_errors_are_queued(self) -> None:
        class Failing(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                self.send_response(503)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args) -> None:
                pass

        failing = HTTPServer(("127.0.0.1", 0), Failing)
        threading.Thread(target=failing.serve_forever, daemon=True).start()
        try:
            env = {**self.env, "JOURNAL_URL": f"http://127.0.0.1:{failing.server_address[1]}"}
            self.assertIn("queued k", self.run_cli("add", "--key", "k", "--title", "T", env=env).stdout)
        finally:
            failing.shutdown()
            failing.server_close()
        self.assertIn("queued j", self.run_cli("add", "--key", "j", "--title", "J").stdout)
        self.assertIn("added k [TODO]", self.run_cli("list").stderr)
        self.assertEqual([e["key"] for e in self.entries()], ["k", "j"])

    def test_rejected_queued_change_does_not_block_the_rest(self) -> None:
        down = {**self.env, "JOURNAL_URL": f"http://127.0.0.1:{free_port()}"}
        self.run_cli("set", "missing", "DONE", env=down)
        self.run_cli("add", "--key", "fine", "--title", "Fine", env=down)
        result = self.run_cli("list")
        self.assertEqual(result.stdout.strip(), "[TODO] fine: Fine")
        self.assertIn("dropped a queued change", result.stderr)
        rejected = (self.queue_dir() / "rejected.jsonl").read_text()
        self.assertIn("No journal entry with key 'missing'", rejected)

    def test_replayed_request_is_applied_once(self) -> None:
        body = {"key": "k", "title": "T", "request_id": "abc123"}
        path = "/api/projects/example.com/team/demo/"
        self.api("POST", path + "entries", body)
        self.api("POST", path + "status", {"key": "k", "status": "DONE", "request_id": "r2"})
        status, response = self.api("POST", path + "status", {"key": "k", "status": "DONE", "request_id": "r2"})
        self.assertEqual((status, response["result"]), (200, "duplicate"))
        self.assertEqual(len(self.entries()[0]["history"]), 2)


class OfflinePathTests(ServiceCase):
    def queue_dir(self) -> Path:
        return self.base / "state/agent-journal"

    def queue_lines(self) -> list[dict]:
        path = self.queue_dir() / "queue.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def queue_offline(self, *arguments: str) -> None:
        down = {**self.env, "JOURNAL_URL": f"http://127.0.0.1:{free_port()}"}
        self.assertIn("queued", self.run_cli(*arguments, env=down).stdout)
        (self.queue_dir() / "down").unlink(missing_ok=True)

    def test_concurrent_offline_writes_do_not_wait_for_each_other(self) -> None:
        hanging = Hanging()
        self.addCleanup(hanging.close)
        env = {**self.env, "JOURNAL_URL": hanging.url, "JOURNAL_TIMEOUT": "2", "JOURNAL_CONNECT_TIMEOUT": "1"}
        started = time.monotonic()
        processes = [subprocess.Popen([sys.executable, str(SCRIPT), "--project", str(self.project), "add", "--key", f"k{n}",
                                       "--title", f"T{n}"], env=env, stdout=subprocess.PIPE, text=True) for n in range(6)]
        outputs = [process.communicate(timeout=60)[0] for process in processes]
        elapsed = time.monotonic() - started
        self.assertTrue(all("queued" in output for output in outputs), outputs)
        self.assertLess(elapsed, 9, "writers were serialised behind each other's timeouts")
        self.assertEqual(sorted(item["payload"]["key"] for item in self.queue_lines()), [f"k{n}" for n in range(6)])
        # With the service marked down, further writes queue at once without touching the network.
        seen = len(hanging.connections)
        started = time.monotonic()
        self.assertIn("queued k6", self.run_cli("add", "--key", "k6", "--title", "T6", env=env).stdout)
        self.assertLess(time.monotonic() - started, 2)
        self.assertEqual(len(hanging.connections), seen)
        self.assertEqual(self.cli("list").count("\n"), 7)
        self.assertEqual(self.queue_lines(), [])

    def test_backlog_queues_behind_and_flushes_with_the_new_write(self) -> None:
        self.queue_offline("add", "--key", "first", "--title", "First")
        lines = self.run_cli("add", "--key", "second", "--title", "Second").stdout.splitlines()
        self.assertEqual(lines[0], "added second [TODO]")
        self.assertEqual([e["key"] for e in self.entries()], ["first", "second"])

    def test_flush_is_skipped_while_another_process_flushes(self) -> None:
        import fcntl
        self.queue_offline("add", "--key", "held", "--title", "Held")
        with open(self.queue_dir() / "flush.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(self.cli("list").strip(), "(no entries)")
            self.assertEqual(len(self.queue_lines()), 1)
        self.assertEqual(self.cli("list").strip(), "[TODO] held: Held")

    def test_foreign_errors_keep_the_queue(self) -> None:
        self.queue_offline("add", "--key", "kept", "--title", "Kept")
        static = Stub(405)
        self.addCleanup(static.close)
        for url in (static.url, self.url + "/nope"):
            result = self.run_cli("list", env={**self.env, "JOURNAL_URL": url}, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("check JOURNAL_URL", result.stderr)
            self.assertEqual([item["payload"]["key"] for item in self.queue_lines()], ["kept"])
            self.assertFalse((self.queue_dir() / "rejected.jsonl").exists())
        ok = Stub(200, b"<html>static share</html>")
        self.addCleanup(ok.close)
        result = self.run_cli("add", "--key", "x", "--title", "X", env={**self.env, "JOURNAL_URL": ok.url}, check=False)
        self.assertIn("did not answer like the journal service", result.stderr)
        self.assertEqual(self.cli("list").strip(), "[TODO] kept: Kept\n[TODO] x: X")

    def test_rejected_changes_can_be_replayed(self) -> None:
        self.queue_offline("set", "later", "DONE", "--note", "too early")
        self.assertIn("dropped a queued change", self.run_cli("list").stderr)
        self.cli("add", "--key", "later", "--title", "Later")
        self.assertIn("moved 1 rejected change(s)", self.cli("replay-rejected"))
        self.assertFalse((self.queue_dir() / "rejected.jsonl").exists())
        self.assertEqual(self.cli("list", "--all").strip(), "[DONE] later: Later")

    def test_corrupt_queue_lines_are_dropped_once(self) -> None:
        self.queue_offline("add", "--key", "good", "--title", "Good")
        with open(self.queue_dir() / "queue.jsonl", "a") as queue:
            queue.write("not json\n")
        self.assertEqual(self.cli("list").strip(), "[TODO] good: Good")
        self.cli("list")
        rejected = (self.queue_dir() / "rejected.jsonl").read_text().splitlines()
        self.assertEqual(len(rejected), 1)
        self.assertEqual(json.loads(rejected[0])["raw"], "not json")

    def test_repeated_server_errors_reject_the_item(self) -> None:
        self.queue_offline("add", "--key", "poison", "--title", "Poison")
        broken = Stub(500)
        self.addCleanup(broken.close)
        env = {**self.env, "JOURNAL_URL": broken.url}
        for attempt in (1, 2):
            self.assertNotEqual(self.run_cli("list", env=env, check=False).returncode, 0)
            self.assertEqual(self.queue_lines()[0]["attempts"], attempt)
        result = self.run_cli("list", env=env, check=False)
        self.assertIn("failed 3 times", result.stderr)
        self.assertEqual(self.queue_lines(), [])
        self.assertIn("poison", (self.queue_dir() / "rejected.jsonl").read_text())


class CommandTests(ServiceCase):
    def test_id_needs_no_service_and_path_has_no_dead_link(self) -> None:
        env = {k: v for k, v in self.env.items() if k not in ("JOURNAL_URL", "JOURNAL_TOKEN")}
        self.assertEqual(self.run_cli("id", env=env).stdout.strip(), "example.com/team/demo")
        plain = self.base / "plain"
        plain.mkdir()
        self.assertEqual(self.cli("id", project=plain).strip(), f"local/{HOST}{plain.resolve()}")
        self.assertEqual(self.cli("path").strip(), "(no journal for example.com/team/demo)")
        self.cli("add", "--key", "k", "--title", "T")
        self.assertEqual(self.cli("path").strip(), f"{self.url}/p/example.com/team/demo/")

    def test_long_keys_are_slugged_and_cut_like_before(self) -> None:
        self.assertIn("added " + "x" * 64 + " [TODO]", self.cli("add", "--key", "X" * 300, "--title", "Long"))
        self.assertIn("set " + "x" * 64 + " [DONE]", self.cli("set", "x" * 300, "DONE"))


class ConcurrencyTests(ServiceCase):
    def test_concurrent_writers(self) -> None:
        service = journal.Client(self.url, TOKEN)
        project = self.project_id()
        errors: list[Exception] = []

        def write(body: dict) -> None:
            try:
                service.request("POST", service.project(project, "entries"), body)
            except Exception as error:  # pragma: no cover - reported below
                errors.append(error)

        threads = [threading.Thread(target=write, args=({"key": f"item-{n}", "title": f"Item {n}"},)) for n in range(20)]
        threads += [threading.Thread(target=write, args=({"key": "same", "title": "Same"},)) for _ in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        keys = [entry["key"] for entry in self.entries()]
        self.assertEqual(sorted(keys), sorted([f"item-{n}" for n in range(20)] + ["same"]))


class PageTests(ServiceCase):
    def test_index_lists_projects_and_pages_are_escaped(self) -> None:
        evil = self.base / "<script>evil"
        evil.mkdir()
        self.cli("add", "--key", "k", "--title", "T", project=evil)
        self.cli("add", "--key", "k", "--title", "T")
        status, index = self.page("/")
        self.assertEqual(status, 200)
        self.assertIn('href="p/example.com/team/demo/"', index)
        self.assertIn("TODO 1", index)
        self.assertNotIn("<script>", index)
        self.assertIn("&lt;script&gt;evil", index)
        self.assertIn("&lt;script&gt;evil", self.project_page(evil))
        self.assertEqual(self.page("/p/example.com/team/nothing/")[0], 404)
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        connection.request("GET", "/p/example.com/team/demo")
        response = connection.getresponse()
        self.assertEqual((response.status, response.getheader("Location")), (301, "/p/example.com/team/demo/"))
        connection.close()
        page = self.project_page()
        self.assertIn('<a href="../../../../">Project journals</a>', page)
        self.assertIn("<code>example.com/team/demo</code>", page)

    def test_live_url_round_trips_through_urllib(self) -> None:
        self.cli("add", "--key", "k", "--title", "T")
        url = self.cli("path").strip()
        with urllib.request.urlopen(url, timeout=10) as response:
            self.assertIn("<h1>demo</h1>", response.read().decode())
        spaced = self.base / "with space"
        spaced.mkdir()
        self.cli("add", "--key", "k", "--title", "Spaced", project=spaced)
        url = self.cli("path", project=spaced).strip()
        self.assertIn(quote("with space"), url)
        with urllib.request.urlopen(url, timeout=10) as response:
            self.assertIn("Spaced", response.read().decode())


if __name__ == "__main__":
    unittest.main()
