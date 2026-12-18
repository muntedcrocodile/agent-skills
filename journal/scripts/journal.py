#!/usr/bin/env python3
"""Keep a per-project journal of tracked items with statuses in the central journal service."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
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
import urllib.error
from urllib.parse import quote
import urllib.request
import uuid

STATUSES = ("TODO", "DOING", "DONE", "IGNORED", "REOCCURED")
ADD_STATUSES = ("TODO", "DOING", "DONE")
COLLAPSED = ("DONE", "IGNORED")
# The skill's own .env, beside SKILL.md. resolve() follows the symlinks that
# Claude Code, Codex and OpenCode use, so every harness finds the same file.
SKILL_ENV = Path(__file__).resolve().parent.parent / ".env"
MAX_ENV = 64 * 1024
MAX_RESPONSE = 64 * 1024 * 1024
MAX_PROJECT_ID = 1024
# Harness variables that identify an agent, thread or session. Anything whose
# name suggests a credential is never captured, even if it matches below.
SECRET_MARKERS = ("TOKEN", "KEY", "SECRET", "PASS", "AUTH", "COOKIE")
KNOWN_ID_ENV = ("AI_AGENT", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "T3CODE_THREAD_ID")
ID_VALUE = re.compile(r"[\w.:@/+-]{1,200}")


class ConfigError(Exception):
    pass


class Unavailable(Exception):
    """The service could not be reached or failed on its side (5xx); writes may be queued."""


class AuthError(Exception):
    """The service rejected the token (401/403); never queued."""


class RequestError(Exception):
    """The service refused the request (other 4xx), with its message."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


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
    url, token = (setting(name, names) for name in names)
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

def hostname() -> str:
    return socket.gethostname() or "localhost"


def local_id(path: Path, host: str | None = None) -> str:
    return f"local/{host or hostname()}{path.as_posix()}"


def normalise_remote(url: str, base: Path | None = None, host: str | None = None) -> str | None:
    """Map a Git remote URL to host/owner/repo; local path remotes map to local/<host>/<path>."""
    url = url.strip()
    if not url:
        return None
    scheme = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*)://(.*)$", url)
    scp = re.match(r"^(?:[^@/]+@)?([^:/]+):(.*)$", url)
    if scheme and scheme.group(1).lower() != "file":
        authority, _, path = scheme.group(2).partition("/")
        authority = authority.rpartition("@")[2]
        if authority.startswith("["):
            server = authority[1:].partition("]")[0]
        else:
            server = authority.partition(":")[0]
    elif scp and not scheme:
        server, path = scp.group(1), scp.group(2)
    else:
        raw = re.sub(r"^file://[^/]*", "", url) if scheme else url
        location = Path(raw)
        if not location.is_absolute():
            location = (base or Path.cwd()) / location
        location = Path(os.path.normpath(location))
        text = re.sub(r"\.git/*$", "", location.as_posix().rstrip("/")) or "/"
        return local_id(Path(text), host)
    segments = [segment for segment in path.split("/") if segment and segment != "."]
    if not server or not segments or ".." in segments:
        return None
    last = re.sub(r"\.git$", "", segments[-1])
    if last:
        segments[-1] = last
    else:
        segments.pop()
    if not segments:
        return None
    return "/".join([server.lower(), *segments])


def project_identity(start: Path) -> tuple[str, str]:
    """Return (project id, display name) for any path inside a project."""
    start = start.resolve()
    if start.is_file():
        start = start.parent
    host = hostname()
    top = git(start, "rev-parse", "--show-toplevel")
    if top is None:
        return local_id(start, host), start.name or host
    remotes = (git(start, "remote") or "").split()
    if remotes:
        name = "origin" if "origin" in remotes else sorted(remotes)[0]
        url = git(start, "remote", "get-url", name)
        project = normalise_remote(url, Path(top), host) if url else None
        if project:
            return project, project.rsplit("/", 1)[-1]
    # The common dir is shared by every linked worktree, so they all map to the main one.
    common = git(start, "rev-parse", "--git-common-dir")
    main = Path(top)
    if common:
        common_path = (start / common).resolve()
        main = common_path.parent if common_path.name == ".git" else common_path
    main = main.resolve()
    return local_id(main, host), main.name or host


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


def capture_origin(where: Path, by: str | None = None) -> dict:
    origin: dict = {"host": hostname()}
    try:
        origin["user"] = getpass.getuser()
    except (KeyError, OSError):
        pass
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
    ids = harness_ids()
    if ids:
        origin["env"] = ids
    return origin


# --- HTTP client -------------------------------------------------------------

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Client:
    def __init__(self, base: str, token: str, timeout: float | None = None) -> None:
        self.base = base.rstrip("/")
        self.token = token
        self.timeout = timeout or float(os.environ.get("JOURNAL_TIMEOUT") or 10)
        self.opener = urllib.request.build_opener(NoRedirect())

    def request(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Authorization": "Bearer " + self.token, "Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                raw = response.read(MAX_RESPONSE + 1)
        except urllib.error.HTTPError as error:
            try:
                detail = json.loads(error.read(65536) or b"{}")
            except (ValueError, OSError):
                detail = {}
            message = detail.get("message") if isinstance(detail, dict) else None
            if error.code in (401, 403):
                raise AuthError(f"The journal service rejected the token (HTTP {error.code}); check JOURNAL_TOKEN.") from None
            if error.code >= 500:
                raise Unavailable(f"HTTP {error.code}") from None
            raise RequestError(message or f"The journal service refused the request (HTTP {error.code}).", error.code) from None
        except (urllib.error.URLError, OSError, http.client.HTTPException) as error:
            reason = getattr(error, "reason", error)
            raise Unavailable(str(reason) or type(error).__name__) from None
        if len(raw) > MAX_RESPONSE:
            raise Unavailable("response too large")
        try:
            value = json.loads(raw)
        except ValueError:
            raise Unavailable("invalid response") from None
        if not isinstance(value, dict):
            raise Unavailable("invalid response")
        return value

    def project(self, project: str, action: str) -> str:
        return f"/api/projects/{encode_project(project)}/{action}"


def send(client: Client, item: dict) -> dict:
    """Send one write (live or queued) to the service."""
    action = {"add": "entries", "set": "status"}[item["action"]]
    return client.request("POST", client.project(item["project_id"], action), item["payload"])


# --- Offline queue -----------------------------------------------------------

def state_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local/state")
    return Path(base) / "agent-journal"


def _private_open(path: Path, flags: int) -> int:
    descriptor = os.open(path, flags | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), 0o600)
    os.fchmod(descriptor, 0o600)
    return descriptor


@contextmanager
def queue_lock():
    directory = state_dir()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(directory, 0o700)
    descriptor = _private_open(directory / "queue.lock", os.O_RDWR | os.O_CREAT)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield directory
    finally:
        os.close(descriptor)


def read_queue(directory: Path) -> list[dict]:
    path = directory / "queue.jsonl"
    try:
        descriptor = _private_open(path, os.O_RDONLY)
    except FileNotFoundError:
        return []
    with os.fdopen(descriptor, "r", encoding="utf-8") as source:
        lines = source.read().splitlines()
    items = []
    for line in lines:
        if not line.strip():
            continue
        try:
            item = json.loads(line)
            if not isinstance(item, dict) or item.get("action") not in ("add", "set"):
                raise ValueError
            items.append(item)
        except ValueError:
            reject(directory, {"raw": line}, "unreadable queue line")
    return items


def write_queue(directory: Path, items: list[dict]) -> None:
    path = directory / "queue.jsonl"
    if not items:
        path.unlink(missing_ok=True)
        return
    temporary = directory / "queue.jsonl.tmp"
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


def enqueue(directory: Path, item: dict) -> None:
    _append(directory / "queue.jsonl", item)


def reject(directory: Path, item: dict, reason: str) -> None:
    _append(directory / "rejected.jsonl", {**item, "rejected": reason, "rejected_at": now()})
    print(f"journal: dropped a queued change ({reason}); kept in {directory / 'rejected.jsonl'}", file=sys.stderr)


def flush(client: Client, directory: Path) -> None:
    """Send queued writes in order. Stops (keeping the rest) if the service is still unreachable."""
    remaining = read_queue(directory)
    if not remaining:
        return
    try:
        while remaining:
            item = remaining[0]
            try:
                result = send(client, item)
                print(f"journal: sent queued change: {result.get('message', '')}", file=sys.stderr)
            except RequestError as error:
                reject(directory, item, str(error))
            remaining.pop(0)
    finally:
        write_queue(directory, remaining)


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
    with queue_lock() as directory:
        try:
            flush(client, directory)
            result = send(client, item)
        except Unavailable:
            item["payload"]["at"] = now()
            item["queued_at"] = item["payload"]["at"]
            enqueue(directory, item)
            print(f"queued {slug(arguments.key)}; the journal service is unreachable")
            return 0
    print(result["message"])
    print(page_url(base, project))
    return 0


def read(arguments: argparse.Namespace, project: str, base: str, client: Client) -> int:
    with queue_lock() as directory:
        flush(client, directory)
    if arguments.command in ("path", "render"):
        client.request("GET", client.project(project, "info"))
        print(page_url(base, project))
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


def parser() -> argparse.ArgumentParser:
    main = argparse.ArgumentParser(description=__doc__)
    main.add_argument("--project", type=Path, default=Path.cwd(), help="Any path inside the project (default: cwd)")
    main.add_argument("--by", help="Who is writing, e.g. your thread title and role (default: $JOURNAL_BY)")
    commands = main.add_subparsers(dest="command", required=True)
    commands.add_parser("path", help="Print the journal's live page URL")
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
    return main


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        project, name = project_identity(arguments.project)
        base, token = load_config()
        client = Client(base, token)
        if arguments.command in ("add", "set"):
            return write(arguments, project, name, base, client)
        return read(arguments, project, base, client)
    except ConfigError as error:
        raise SystemExit(str(error)) from None
    except AuthError as error:
        raise SystemExit(str(error)) from None
    except RequestError as error:
        raise SystemExit(str(error)) from None
    except Unavailable as error:
        raise SystemExit(f"The journal service is unreachable ({error}); nothing was read. Try again later.") from None


if __name__ == "__main__":
    sys.exit(main())
