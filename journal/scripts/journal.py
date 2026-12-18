#!/usr/bin/env python3
"""Keep a per-project journal of tracked items with statuses in the central journal service."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import functools
import getpass
import http.client
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys
import time
from urllib.parse import quote, urlsplit
import uuid

STATUSES = ("TODO", "DOING", "DONE", "IGNORED", "REOCCURED")
ADD_STATUSES = ("TODO", "DOING", "DONE")
COLLAPSED = ("DONE", "IGNORED")
# The skill's own .env, beside SKILL.md. resolve() follows the symlinks that
# Claude Code, Codex and OpenCode use, so every harness finds the same file.
SKILL_ENV = Path(__file__).resolve().parent.parent / ".env"
CLIENT_SETTINGS = ("JOURNAL_URL", "JOURNAL_TOKEN", "JOURNAL_HOST")
MAX_ENV = 64 * 1024
MAX_RESPONSE = 64 * 1024 * 1024
MAX_PROJECT_ID = 1024
# Field limits the service enforces. Keys have none: they are slugged and cut to 64 characters.
LIMITS = {"key": 65536, "title": 1000, "detail": 65536, "where": 4096, "note": 65536, "display_name": 200,
          "request_id": 64, "tag": 100}
MAX_TAGS = 50
TRUNCATED = " …[truncated]"
# Harness variables that identify an agent, thread or session. Anything whose
# name suggests a credential is never captured, even if it matches below.
SECRET_MARKERS = ("TOKEN", "KEY", "SECRET", "PASS", "AUTH", "COOKIE")
KNOWN_ID_ENV = ("AI_AGENT", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_CHILD_SESSION", "T3CODE_THREAD_ID")
ID_VALUE = re.compile(r"[\w.:@/+-]{1,200}")
# Forges whose owner and repository names are case-insensitive.
CASELESS_FORGES = ("github.com", "gitlab.com", "codeberg.org")
DEFAULT_PORTS = {"http": "80", "https": "443", "ssh": "22", "git+ssh": "22", "ssh+git": "22", "git": "9418"}
# Every response from the journal service carries this header.
SERVICE_HEADER = "X-Agent-Journal"
# The service's own errors that mean "this change can never apply"; anything else is not dropped.
REJECT_CODES = ("missing_field", "invalid_field", "field_too_long", "invalid_status", "not_found", "invalid_json",
                "invalid_project", "invalid_entry", "too_large")
DOWN_SECONDS = 60
MAX_ATTEMPTS = 3


class ConfigError(Exception):
    pass


class Unavailable(Exception):
    """The service could not be reached or failed on its side; writes may be queued."""


class ServerError(Unavailable):
    """The service answered 5xx."""


class AuthError(Exception):
    """The service rejected the token (401/403); never queued."""


class ServiceMismatch(Exception):
    """JOURNAL_URL answered, but not like the journal service; never queued or dropped."""


class RequestError(Exception):
    """The service refused this change for good (its own validation or not-found error)."""

    def __init__(self, message: str, status: int, code: str = "") -> None:
        super().__init__(message)
        self.status, self.code = status, code


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:64] or "item"


def git(where: Path, *arguments: str) -> str | None:
    try:
        result = subprocess.run(["git", "-C", str(where), *arguments], capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


# --- Configuration -----------------------------------------------------------

def read_env_file(path: Path, names: tuple[str, ...]) -> dict[str, str]:
    """Read only the named variables from a private .env; never echo the file's contents."""
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0))
    except FileNotFoundError:
        return {}
    except OSError:
        raise ConfigError(f"Cannot read {path}.") from None
    with os.fdopen(descriptor, "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ConfigError(f"{path} must be a regular file.")
        if (hasattr(os, "geteuid") and info.st_uid != os.geteuid()) or info.st_mode & 0o077:
            raise ConfigError(f"{path} must be owned by you with mode 0600 (chmod 600 {path}).")
        raw = source.read(MAX_ENV + 1)
    if len(raw) > MAX_ENV:
        raise ConfigError(f"{path} is too large.")
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeError:
        raise ConfigError(f"{path} is not UTF-8.") from None
    values: dict[str, str] = {}
    for line in lines:
        line = line.strip()
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        name, separator, value = line.partition("=")
        name = name.strip()
        if not separator or name not in names:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[name] = value
    return values


def env_file() -> Path:
    return Path(os.environ.get("JOURNAL_ENV_FILE") or SKILL_ENV)


def setting(name: str, names: tuple[str, ...]) -> str | None:
    """Prefer the process environment, then the skill's own .env."""
    return os.environ.get(name) or read_env_file(env_file(), names).get(name) or None


def load_config() -> tuple[str, str]:
    names = ("JOURNAL_URL", "JOURNAL_TOKEN")
    url, token = (setting(name, CLIENT_SETTINGS) for name in names)
    if not url or not token:
        missing = " and ".join(n for n, v in zip(names, (url, token)) if not v)
        raise ConfigError(f"The journal service is not configured: set {missing} in the environment or in "
                          f"{env_file()} (mode 0600). See journal/.env.example.")
    if not re.match(r"^https?://[^/\s]+", url):
        raise ConfigError("JOURNAL_URL must be an http:// or https:// base URL.")
    if any(c in token for c in "\r\n"):
        raise ConfigError("JOURNAL_TOKEN must be a single line.")
    return url.rstrip("/"), token


# --- Project identity --------------------------------------------------------

@functools.lru_cache(maxsize=None)
def tailscale_name() -> str | None:
    """This machine's Tailscale node name (first DNS label), which is unique on the tailnet."""
    try:
        result = subprocess.run(["tailscale", "status", "--self", "--json"], capture_output=True, text=True,
                                timeout=3, check=True)
        name = json.loads(result.stdout)["Self"]["DNSName"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None
    return name.split(".")[0] or None if isinstance(name, str) else None


def hostname() -> str:
    """JOURNAL_HOST, else the Tailscale node name, else the OS hostname; lowercase."""
    name = setting("JOURNAL_HOST", CLIENT_SETTINGS) or tailscale_name() or socket.gethostname() or "localhost"
    name = name.strip().lower()
    if not name or not re.fullmatch(r"[a-z0-9._-]+", name):
        raise ConfigError("JOURNAL_HOST must be a plain host name (letters, digits, '.', '_' or '-').")
    return name


def local_id(path: Path, host: str | None = None) -> str:
    return f"local/{host or hostname()}{path.as_posix()}"


def normalise_remote(url: str, base: Path | None = None, host: str | None = None) -> str | None:
    """Map a Git remote URL to host[:port]/owner/repo; local path remotes map to local/<host>/<path>."""
    url = url.strip()
    if not url:
        return None
    scheme = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*)://(.*)$", url)
    scp = re.match(r"^(?:[^@/]+@)?([^:/]+):(.*)$", url)
    if scheme and scheme.group(1).lower() != "file":
        name = scheme.group(1).lower()
        authority, _, path = re.split(r"[?#]", scheme.group(2), maxsplit=1)[0].partition("/")
        authority = authority.rpartition("@")[2]
        if authority.startswith("["):
            server, _, rest = authority[1:].partition("]")
            server, port = f"[{server}]", rest[1:] if rest.startswith(":") else ""
        else:
            server, _, port = authority.partition(":")
        server = server.lower()
        bare = server
        if port and port != DEFAULT_PORTS.get(name):
            server = f"{server}:{port}"
    elif scp and not scheme:
        server = bare = scp.group(1).lower()
        path = re.split(r"[?#]", scp.group(2), maxsplit=1)[0]
    else:
        raw = re.sub(r"^file://[^/]*", "", url) if scheme else url
        location = Path(raw)
        if not location.is_absolute():
            location = (base or Path.cwd()) / location
        location = Path(os.path.normpath(location))
        text = re.sub(r"\.git/*$", "", location.as_posix().rstrip("/")) or "/"
        return local_id(Path(text), host)
    segments = [segment for segment in path.split("/") if segment and segment != "."]
    if not bare or not segments or ".." in segments:
        return None
    last = re.sub(r"\.git$", "", segments[-1])
    if last:
        segments[-1] = last
    else:
        segments.pop()
    if not segments:
        return None
    project = "/".join([server, *segments])
    return project.lower() if bare in CASELESS_FORGES else project


def project_identity(start: Path) -> tuple[str, str]:
    """Return (project id, display name) for any path inside a project."""
    start = start.resolve()
    if start.is_file():
        start = start.parent
    top = git(start, "rev-parse", "--show-toplevel")
    if top is None:
        return local_id(start), start.name or hostname()
    remotes = (git(start, "remote") or "").split()
    if remotes:
        name = "origin" if "origin" in remotes else sorted(remotes)[0]
        url = git(start, "remote", "get-url", name)
        project = normalise_remote(url, Path(top)) if url else None
        if project:
            return project, project.rsplit("/", 1)[-1]
    # The common dir is shared by every linked worktree, so they all map to the main one.
    common = git(start, "rev-parse", "--git-common-dir")
    main = Path(top)
    if common:
        common_path = (start / common).resolve()
        main = common_path.parent if common_path.name == ".git" else common_path
    main = main.resolve()
    return local_id(main), main.name or hostname()


def validate_project_id(project: str) -> str:
    """Project ids are '/'-separated segments; no empty, '.' or '..' segments and no control characters."""
    if not isinstance(project, str) or not project or len(project) > MAX_PROJECT_ID:
        raise ValueError("invalid project id")
    segments = project.split("/")
    if len(segments) > 64 or any(s in ("", ".", "..") for s in segments):
        raise ValueError("invalid project id")
    if any(ord(c) < 32 or ord(c) == 127 for c in project):
        raise ValueError("invalid project id")
    return project


def encode_project(project: str) -> str:
    return "/".join(quote(segment, safe="") for segment in project.split("/"))


def page_url(base: str, project: str) -> str:
    return f"{base}/p/{encode_project(project)}/"


# --- Attribution -------------------------------------------------------------

def harness_ids(environ: dict[str, str] | None = None) -> dict[str, str]:
    """Known agent/thread/session ids from the environment; never credentials."""
    found = {}
    for name, value in (os.environ if environ is None else environ).items():
        upper = name.upper()
        if any(marker in upper for marker in SECRET_MARKERS):
            continue
        known = (name in KNOWN_ID_ENV
                 or (upper.startswith("CODEX_") and ("THREAD" in upper or "SESSION" in upper))
                 or (upper.startswith("OPENCODE") and "SESSION" in upper))
        if known and ID_VALUE.fullmatch(value or ""):
            found[name] = value
    return dict(sorted(found.items()))


def parent_command() -> str | None:
    """Name of the program that ran this script (the agent harness or its shell)."""
    parent = os.getppid()
    try:
        return Path(f"/proc/{parent}/comm").read_text().strip() or None
    except OSError:
        pass
    try:
        result = subprocess.run(["ps", "-o", "comm=", "-p", str(parent)], capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def user_name() -> str | None:
    try:
        return getpass.getuser()
    except (KeyError, OSError):
        return None


def capture_origin(where: Path, by: str | None = None) -> dict:
    origin: dict = {"host": hostname()}
    if user_name():
        origin["user"] = user_name()
    try:
        origin["cwd"] = os.getcwd()
    except OSError:
        pass
    top = git(where, "rev-parse", "--show-toplevel")
    if top:
        origin["worktree"] = top
        branch = git(where, "branch", "--show-current")
        if branch:
            origin["branch"] = branch
        commit = git(where, "rev-parse", "--verify", "-q", "HEAD")
        if commit:
            origin["commit"] = commit
    label = (by or os.environ.get("JOURNAL_BY") or "").strip()
    if label:
        origin["by"] = label[:200]
    parent = parent_command()
    if parent:
        origin["parent"] = parent[:200]
    ids = harness_ids()
    if ids:
        origin["env"] = ids
    return origin


# --- HTTP client -------------------------------------------------------------

class _ConnectTimeout:
    """Use a short timeout to connect and the longer one to wait for the answer."""
    connect_timeout = 3.0

    def connect(self) -> None:
        answer, self.timeout = self.timeout, self.connect_timeout
        try:
            super().connect()
        finally:
            self.timeout = answer
        self.sock.settimeout(answer)


class _HTTP(_ConnectTimeout, http.client.HTTPConnection):
    pass


class _HTTPS(_ConnectTimeout, http.client.HTTPSConnection):
    pass


class Client:
    def __init__(self, base: str, token: str, timeout: float | None = None, connect_timeout: float | None = None) -> None:
        self.base = base.rstrip("/")
        parts = urlsplit(self.base)
        self.secure, self.host, self.port, self.prefix = parts.scheme == "https", parts.hostname, parts.port, parts.path
        self.token = token
        self.timeout = timeout or float(os.environ.get("JOURNAL_TIMEOUT") or 10)
        self.connect_timeout = connect_timeout or float(os.environ.get("JOURNAL_CONNECT_TIMEOUT") or 3)

    def request(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Authorization": "Bearer " + self.token, "Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        connection = (_HTTPS if self.secure else _HTTP)(self.host, self.port, timeout=self.timeout)
        connection.connect_timeout = min(self.connect_timeout, self.timeout)
        try:
            connection.request(method, self.prefix + path, body=data, headers=headers)
            response = connection.getresponse()
            raw = response.read(MAX_RESPONSE + 1)
            code, reason, ours = response.status, response.reason, response.getheader(SERVICE_HEADER) == "1"
        except (OSError, http.client.HTTPException) as error:
            raise Unavailable(str(error) or type(error).__name__) from None
        finally:
            connection.close()
        if code in (401, 403):
            raise AuthError(f"The journal service rejected the token (HTTP {code}); check JOURNAL_TOKEN.")
        if code >= 500:
            raise ServerError(f"HTTP {code}")
        try:
            value = json.loads(raw) if ours and len(raw) <= MAX_RESPONSE else None
        except ValueError:
            value = None
        if not isinstance(value, dict):
            raise ServiceMismatch(f"{self.base} did not answer like the journal service (HTTP {code} {reason}); "
                                  "check JOURNAL_URL. Queued changes were kept.")
        if code >= 300:
            if value.get("error") in REJECT_CODES:
                raise RequestError(value.get("message") or f"HTTP {code}", code, value["error"])
            raise ServiceMismatch(f"The journal service at {self.base} refused the request (HTTP {code}: "
                                  f"{value.get('message', reason)}); check JOURNAL_URL. Queued changes were kept.")
        return value

    def project(self, project: str, action: str) -> str:
        return f"/api/projects/{encode_project(project)}/{action}"


def send(client: Client, item: dict) -> dict:
    """Send one write (live or queued) to the service."""
    action = {"add": "entries", "set": "status"}[item["action"]]
    return client.request("POST", client.project(item["project_id"], action), item["payload"])


# --- Offline queue -----------------------------------------------------------
# queue.lock guards the queue files and is never held during network I/O.
# flush.lock lets one process at a time drain the queue; others skip the flush.

def state_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local/state")
    return Path(base) / "agent-journal"


def _private_open(path: Path, flags: int) -> int:
    descriptor = os.open(path, flags | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), 0o600)
    os.fchmod(descriptor, 0o600)
    return descriptor


@contextmanager
def locked(name: str = "queue.lock", blocking: bool = True):
    """Yield (state directory, whether the lock was acquired)."""
    directory = state_dir()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(directory, 0o700)
    descriptor = _private_open(directory / name, os.O_RDWR | os.O_CREAT)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
            acquired = True
        except BlockingIOError:
            acquired = False
        yield directory, acquired
    finally:
        os.close(descriptor)


def _read_lines(path: Path) -> list[str]:
    try:
        descriptor = _private_open(path, os.O_RDONLY)
    except FileNotFoundError:
        return []
    with os.fdopen(descriptor, "r", encoding="utf-8") as source:
        return [line for line in source.read().splitlines() if line.strip()]


def _write_lines(path: Path, items: list[dict]) -> None:
    if not items:
        path.unlink(missing_ok=True)
        return
    temporary = path.with_name(path.name + ".tmp")
    descriptor = _private_open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    with os.fdopen(descriptor, "w", encoding="utf-8") as target:
        target.write("".join(json.dumps(item) + "\n" for item in items))
        target.flush()
        os.fsync(target.fileno())
    os.replace(temporary, path)


def _append(path: Path, item: dict) -> None:
    descriptor = _private_open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
    with os.fdopen(descriptor, "w", encoding="utf-8") as target:
        target.write(json.dumps(item) + "\n")
        target.flush()
        os.fsync(target.fileno())


def read_queue(directory: Path) -> list[dict]:
    """Call with queue.lock held. Unreadable lines move to rejected.jsonl and leave the queue."""
    items, broken = [], False
    for line in _read_lines(directory / "queue.jsonl"):
        try:
            item = json.loads(line)
            if (not isinstance(item, dict) or item.get("action") not in ("add", "set")
                    or not isinstance(item.get("payload"), dict) or not isinstance(item.get("project_id"), str)):
                raise ValueError
        except ValueError:
            reject(directory, {"raw": line}, "unreadable queue line")
            broken = True
            continue
        if not item["payload"].get("request_id"):
            item["payload"]["request_id"] = uuid.uuid4().hex
            broken = True
        items.append(item)
    if broken:
        write_queue(directory, items)
    return items


def write_queue(directory: Path, items: list[dict]) -> None:
    _write_lines(directory / "queue.jsonl", items)


def enqueue(directory: Path, item: dict) -> None:
    _append(directory / "queue.jsonl", item)


def reject(directory: Path, item: dict, reason: str) -> None:
    _append(directory / "rejected.jsonl", {**item, "rejected": reason, "rejected_at": now()})
    print(f"journal: dropped a queued change ({reason}); kept in {directory / 'rejected.jsonl'}. "
          "`journal.py replay-rejected` queues it again.", file=sys.stderr)


def queue_waiting(directory: Path) -> bool:
    try:
        return (directory / "queue.jsonl").stat().st_size > 0
    except FileNotFoundError:
        return False


def recently_down(directory: Path) -> bool:
    try:
        return time.time() - (directory / "down").stat().st_mtime < DOWN_SECONDS
    except FileNotFoundError:
        return False


def mark_down(directory: Path) -> None:
    os.close(_private_open(directory / "down", os.O_WRONLY | os.O_CREAT))
    os.utime(directory / "down")


def mark_up(directory: Path) -> None:
    (directory / "down").unlink(missing_ok=True)


def _settle(directory: Path, request_id: str, attempts: int | None = None) -> None:
    """Remove a sent item from the queue, or record a failed attempt, by request id."""
    with locked():
        items = read_queue(directory)
        if attempts is None:
            items = [item for item in items if item["payload"]["request_id"] != request_id]
        else:
            for item in items:
                if item["payload"]["request_id"] == request_id:
                    item["attempts"] = attempts
        write_queue(directory, items)


def flush(client: Client, directory: Path) -> dict[str, dict]:
    """Send queued writes in order; returns {request_id: result or {"error": message}}.
    Skips if another process is flushing. Stops, keeping the rest, if the service is still down."""
    results: dict[str, dict] = {}
    with locked("flush.lock", blocking=False) as (_, acquired):
        if not acquired:
            return results
        with locked():
            items = read_queue(directory)
        for item in items:
            request_id = item["payload"]["request_id"]
            try:
                results[request_id] = send(client, item)
                print(f"journal: sent queued change: {results[request_id].get('message', '')}", file=sys.stderr)
            except RequestError as error:
                results[request_id] = {"error": str(error)}
                with locked():
                    reject(directory, item, str(error))
            except ServerError as error:
                attempts = item.get("attempts", 0) + 1
                if attempts < MAX_ATTEMPTS:
                    _settle(directory, request_id, attempts)
                    mark_down(directory)
                    raise
                results[request_id] = {"error": f"failed {attempts} times ({error})"}
                with locked():
                    reject(directory, item, f"the service failed {attempts} times ({error})")
            except Unavailable:
                mark_down(directory)
                raise
            _settle(directory, request_id)
        if items:
            mark_up(directory)
    return results


# --- Commands ----------------------------------------------------------------

def write(arguments: argparse.Namespace, project: str, name: str, base: str, client: Client) -> int:
    payload: dict = {"display_name": name, "origin": capture_origin(arguments.project, arguments.by),
                     "request_id": uuid.uuid4().hex}
    if arguments.command == "add":
        payload.update(key=arguments.key, title=arguments.title, detail=arguments.detail, where=arguments.where,
                       status=arguments.status, note=arguments.note, tags=arguments.tag)
    else:
        payload.update(key=arguments.key, status=arguments.status, note=arguments.note)
    item = {"action": arguments.command, "project_id": project, "payload": payload}
    queued = f"queued {slug(arguments.key)}; the journal service is unreachable"

    def park(directory: Path) -> None:
        item["payload"]["at"] = item["queued_at"] = now()
        enqueue(directory, item)

    with locked() as (directory, _):
        backlog, down = queue_waiting(directory), recently_down(directory)
        if backlog or down:
            park(directory)  # keep order behind earlier queued changes
    if down:
        print(queued)
        return 0
    if backlog:
        try:
            outcome = flush(client, directory).get(payload["request_id"])
        except Unavailable:
            outcome = None
        if outcome is None:
            print(queued)
            return 0
        if "error" in outcome:
            raise SystemExit(outcome["error"])
        result = outcome
    else:
        try:
            result = send(client, item)
        except Unavailable:
            mark_down(directory)
            with locked():
                park(directory)
            print(queued)
            return 0
        mark_up(directory)
    print(result["message"])
    print(page_url(base, project))
    return 0


def read(arguments: argparse.Namespace, project: str, base: str, client: Client) -> int:
    flush(client, state_dir())
    if arguments.command in ("path", "render"):
        info = client.request("GET", client.project(project, "info"))
        print(page_url(base, project) if info.get("exists") else f"(no journal for {project})")
        return 0
    query = "?all=1" if arguments.all else ""
    entries = client.request("GET", client.project(project, "entries") + query)["entries"]
    shown = [e for e in entries if arguments.all or e["status"] not in COLLAPSED]
    for entry in shown:
        tags = "".join(f" #{tag}" for tag in entry.get("tags", []))
        where = f' ({entry["where"]})' if entry.get("where") else ""
        print(f'[{entry["status"]}] {entry["key"]}: {entry["title"]}{tags}{where}')
        if arguments.origin and entry.get("origin_summary"):
            print(f'    {entry["origin_summary"]}')
    if not shown:
        print("(no entries)")
    return 0


def replay_rejected() -> int:
    with locked() as (directory, _):
        rejected = []
        for line in _read_lines(directory / "rejected.jsonl"):
            try:
                rejected.append(json.loads(line))
            except ValueError:
                rejected.append({"raw": line})
        movable = [r for r in rejected if isinstance(r, dict) and r.get("action") in ("add", "set")]
        for item in movable:
            # A deliberate replay applies now; the original time stays on record beside it.
            again = {k: v for k, v in item.items() if k not in ("rejected", "rejected_at", "attempts")}
            payload = again["payload"] = dict(again.get("payload") or {})
            again.setdefault("original_at", payload.get("at"))
            payload["at"] = now()
            enqueue(directory, again)
        _write_lines(directory / "rejected.jsonl", [r for r in rejected if r not in movable])
    print(f"moved {len(movable)} rejected change(s) back to the queue; the next journal call sends them")
    return 0


def parser() -> argparse.ArgumentParser:
    main = argparse.ArgumentParser(description=__doc__)
    main.add_argument("--project", type=Path, default=Path.cwd(), help="Any path inside the project (default: cwd)")
    main.add_argument("--by", help="Who is writing, e.g. your thread title and role (default: $JOURNAL_BY)")
    commands = main.add_subparsers(dest="command", required=True)
    commands.add_parser("path", help="Print the journal's live page URL")
    commands.add_parser("id", help="Print this project's journal id")
    listing = commands.add_parser("list", help="Show entries; DONE and IGNORED items only with --all")
    listing.add_argument("--all", action="store_true")
    listing.add_argument("--origin", action="store_true", help="Also show who last wrote each entry")
    add = commands.add_parser("add", help="Add an item, unless an open item with this key/title exists")
    add.add_argument("--key", required=True, help="Short stable slug for the item")
    add.add_argument("--title", required=True)
    add.add_argument("--detail", default="")
    add.add_argument("--where", default="", help="Location such as path/to/file.py:42")
    add.add_argument("--status", default="TODO", choices=ADD_STATUSES)
    add.add_argument("--note")
    add.add_argument("--tag", action="append", default=[], help="Kind of item, e.g. bug, idea, question (repeatable)")
    setter = commands.add_parser("set", help="Change an item's status")
    setter.add_argument("key")
    setter.add_argument("status", choices=STATUSES)
    setter.add_argument("--note")
    for sub in (add, setter):
        sub.add_argument("--by", default=argparse.SUPPRESS, help="Who is writing (same as the global --by)")
    commands.add_parser("render", help="Print the journal's live page URL (pages render live)")
    commands.add_parser("replay-rejected", help="Queue changes the service refused again (after fixing the cause)")
    return main


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        if arguments.command == "replay-rejected":
            return replay_rejected()
        project, name = project_identity(arguments.project)
        if arguments.command == "id":
            print(project)
            return 0
        base, token = load_config()
        client = Client(base, token)
        if arguments.command in ("add", "set"):
            return write(arguments, project, name, base, client)
        return read(arguments, project, base, client)
    except (ConfigError, AuthError, ServiceMismatch, RequestError) as error:
        raise SystemExit(str(error)) from None
    except Unavailable as error:
        raise SystemExit(f"The journal service is unreachable ({error}); nothing was read. Try again later.") from None


if __name__ == "__main__":
    sys.exit(main())
