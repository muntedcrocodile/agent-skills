#!/usr/bin/env python3
"""Merge legacy per-checkout journals (.agent-journal/journal.json, or pages rendered by the old
template) into the journal service. Merging is idempotent, so it can be re-run to catch late writes."""
from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import journal as client  # noqa: E402

BATCH = 200
ARTICLE = re.compile(
    r'<article class="item s-[a-z]+">\n'
    r'<header><span class="badge s-[a-z]+">\[(?P<status>[A-Z]+)\]</span> <h3>(?P<title>[^<]*)</h3></header>\n'
    r'(?:<p>(?P<detail>[^<]*)</p>\n)?'
    r'<p class="meta">(?P<meta>.*?)</p>\n'
    r'(?:<ul class="notes">(?P<notes>.*?)</ul>\n)?'
    r'</article>', re.S)
META = re.compile(
    r'<code>(?P<key>[^<]*)</code>(?P<tags>(?: · <span class="tag">[^<]*</span>)*)'
    r'(?: · <code>(?P<where>[^<]*)</code>)?(?: · seen (?P<occurrences>\d+)×)?'
    r' · updated <time>(?P<updated>[^<]*)</time>$')
TAG = re.compile(r'<span class="tag">([^<]*)</span>')
NOTE = re.compile(r'<li><time>(?P<at>[^<]*)</time> \[(?P<status>[A-Z]+)\] (?P<note>[^<]*)</li>')


def origin_for(path: Path, by: str | None) -> dict:
    """Where the rows came from, plus who ran the import."""
    origin = {"migrated_from": f"{client.hostname()}:{path.resolve()}", "host": client.hostname()}
    if client.user_name():
        origin["user"] = client.user_name()
    label = (by or os.environ.get("JOURNAL_BY") or "").strip()
    if label:
        origin["by"] = label[:200]
    return origin


def cut(value: str, limit: int) -> str:
    return value[:limit - len(client.TRUNCATED)] + client.TRUNCATED


def fit(entries: list[dict]) -> list[str]:
    """Shorten fields over the service's limits instead of failing the batch; returns what was cut."""
    notes = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        key = client.slug(str(entry.get("key", "")))
        for field in ("title", "detail", "where"):
            value = entry.get(field)
            if isinstance(value, str) and len(value) > client.LIMITS[field]:
                entry[field] = cut(value, client.LIMITS[field])
                notes.append(f"{key}: {field} truncated from {len(value)} characters")
        tags = entry.get("tags")
        if isinstance(tags, list):
            if len(tags) > client.MAX_TAGS:
                notes.append(f"{key}: kept the first {client.MAX_TAGS} of {len(tags)} tags")
                tags = entry["tags"] = tags[:client.MAX_TAGS]
            for index, tag in enumerate(tags):
                if isinstance(tag, str) and len(tag) > client.LIMITS["tag"]:
                    tags[index] = tag[:client.LIMITS["tag"]]
                    notes.append(f"{key}: tag truncated from {len(tag)} characters")
        for row in entry.get("history") or []:
            note = row.get("note") if isinstance(row, dict) else None
            if isinstance(note, str) and len(note) > client.LIMITS["note"]:
                row["note"] = cut(note, client.LIMITS["note"])
                notes.append(f"{key}: note at {row.get('at')} truncated from {len(note)} characters")
    return notes


def legacy_root(path: Path, project_dir: Path | None) -> Path:
    if project_dir:
        return project_dir
    path = path.resolve()
    if path.parent.name != ".agent-journal":
        raise SystemExit(f"{path} is not inside an .agent-journal directory; pass --project-dir.")
    return path.parent.parent


def read_json(path: Path) -> list[dict]:
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise SystemExit(f"{path} is not a journal.json file.")
    return data["entries"]


def parse_page(text: str) -> tuple[str | None, list[dict]]:
    """Read the cards the old journal template emitted; raises if any card is in an unknown format."""
    if '<p class="eyebrow">Project journal</p>' not in text:
        raise ValueError("not a page rendered by the old journal template")
    heading = re.search(r"<h1>([^<]*)</h1>", text)
    total = text.count('<article class="item')
    entries = []
    for card in ARTICLE.finditer(text):
        meta = META.search(card["meta"])
        if meta is None:
            continue
        status = card["status"]
        updated = html.unescape(meta["updated"])
        history = [{"at": html.unescape(n["at"]), "status": n["status"], "note": html.unescape(n["note"])}
                   for n in NOTE.finditer(card["notes"] or "")]
        # The page only shows history rows with notes; keep the final state as its own row.
        if not any(row["at"] == updated and row["status"] == status for row in history):
            history.append({"at": updated, "status": status})
        entries.append({
            "key": html.unescape(meta["key"]), "title": html.unescape(card["title"]),
            "detail": html.unescape(card["detail"] or ""), "where": html.unescape(meta["where"] or ""),
            "tags": [html.unescape(tag) for tag in TAG.findall(meta["tags"])],
            "occurrences": int(meta["occurrences"] or 1), "status": status, "updated": updated,
            "created": min(row["at"] for row in history), "history": history})
    if len(entries) != total:
        raise ValueError(f"parsed {len(entries)} of {total} cards; the page uses an unknown format")
    return (html.unescape(heading.group(1)) if heading else None), entries


def submit(project: str, name: str, origin: dict, entries: list[dict], dry_run: bool) -> dict:
    for note in fit(entries):
        print(f"  truncated {note}")
    base, token = client.load_config()
    service = client.Client(base, token, timeout=60)
    report: dict = {"added": [], "updated": [], "unchanged": 0}
    for start in range(0, len(entries), BATCH):
        part = service.request("POST", service.project(project, "import"), {
            "display_name": name, "origin": origin, "entries": entries[start:start + BATCH], "dry_run": dry_run})
        report["added"] += part["added"]
        report["updated"] += part["updated"]
        report["unchanged"] += part["unchanged"]
    return report


def summary(report: dict) -> str:
    return f"{len(report['added'])} added, {len(report['updated'])} updated, {report['unchanged']} unchanged"


def show_differences(source: Path, project: str, report: dict) -> None:
    rows = sum(len(item["history"]) for item in report["added"] + report["updated"])
    if not report["added"] and not report["updated"]:
        print(f"{source} -> project id {project}: up to date")
        return
    print(f"{source} -> project id {project}: {len(report['added'])} new entries, {len(report['updated'])} changed entries, "
          f"{rows} history rows not yet in the service")
    for item in report["added"]:
        print(f"  + entry {item['key']} [{item['status']}] {item['title']} ({len(item['history'])} history rows)")
    for item in report["updated"]:
        for at, status, note in item["history"]:
            print(f"  + history {item['key']} {at} [{status}]" + (f" {note}" if note else ""))
        if item["fields"]:
            print(f"  ~ {item['key']}: {', '.join(item['fields'])}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    importing = commands.add_parser("import", help="Merge one legacy journal.json into the service")
    importing.add_argument("path", type=Path)
    importing.add_argument("--project-dir", type=Path, help="Project root (default: the directory holding .agent-journal)")
    importing.add_argument("--project-id", help="Use this project id instead of deriving it")
    importing.add_argument("--dry-run", action="store_true")
    diff = commands.add_parser("diff", help="Report legacy entries and history rows not yet in the service")
    diff.add_argument("paths", type=Path, nargs="+")
    diff.add_argument("--project-dir", type=Path, help="Project root, when diffing a single file")
    diff.add_argument("--project-id", help="Use this project id instead of deriving it (single file)")
    page = commands.add_parser("import-html", help="Merge a page published by the old journal template")
    page.add_argument("page", type=Path, help="Published page directory (or its index.html)")
    page.add_argument("--project-id", required=True)
    page.add_argument("--dry-run", action="store_true")
    for sub in (importing, page):
        sub.add_argument("--by", help="Who is importing (default: $JOURNAL_BY)")
    arguments = parser.parse_args(argv)
    by = getattr(arguments, "by", None)
    try:
        if arguments.command == "import-html":
            path = arguments.page / "index.html" if arguments.page.is_dir() else arguments.page
            project = client.validate_project_id(arguments.project_id)
            try:
                name, entries = parse_page(path.read_text())
            except ValueError as error:
                raise SystemExit(f"{path}: {error}") from None
            report = submit(project, name or project.rsplit("/", 1)[-1], origin_for(path, by), entries, arguments.dry_run)
            print(f"{'would import' if arguments.dry_run else 'imported'} {path} -> project id {project}: {summary(report)}")
            return 0
        if arguments.command == "diff" and (arguments.project_dir or arguments.project_id) and len(arguments.paths) > 1:
            raise SystemExit("--project-dir and --project-id apply to a single file.")
        for path in ([arguments.path] if arguments.command == "import" else arguments.paths):
            if getattr(arguments, "project_id", None):
                project, name = client.validate_project_id(arguments.project_id), arguments.project_id.rsplit("/", 1)[-1]
            else:
                project, name = client.project_identity(legacy_root(path, arguments.project_dir))
            dry_run = arguments.command == "diff" or arguments.dry_run
            report = submit(project, name, origin_for(path, by), read_json(path), dry_run)
            if arguments.command == "diff":
                show_differences(path, project, report)
            else:
                print(f"{'would import' if dry_run else 'imported'} {path} -> project id {project}: {summary(report)}")
        return 0
    except ValueError as error:
        raise SystemExit(str(error)) from None
    except (client.ConfigError, client.AuthError, client.RequestError, client.ServiceMismatch) as error:
        raise SystemExit(str(error)) from None
    except client.Unavailable as error:
        raise SystemExit(f"The journal service is unreachable ({error}).") from None


if __name__ == "__main__":
    sys.exit(main())
