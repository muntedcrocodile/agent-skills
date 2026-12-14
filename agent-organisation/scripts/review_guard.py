"""Local, transactional PR review ledger. See references/review-guard.md."""
import argparse
import json
from pathlib import Path
import re
import sqlite3
import sys


EVENTS = ("first", "review", "verify", "clean", "findings", "fix", "push",
          "retarget", "check", "handoff", "merge", "unknown")
PASS_EVENTS = ("first", "review", "verify", "clean", "findings")
CAP = 10


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pr_key(url):
    require(isinstance(url, str) and re.fullmatch(
        r"https://[\w.-]+(?::[0-9]+)?/[\w.-]+/[\w.-]+/pull/[1-9][0-9]*/?", url),
        "expected a full HTTPS PR URL")
    return url.rstrip("/").lower()


def snapshot(data, pr):
    require(isinstance(data, dict) and pr_key(data.get("url")) == pr,
            "snapshot belongs to another PR")
    result = {}
    for key in ("baseRefOid", "headRefOid"):
        value = data.get(key)
        require(isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{40}", value),
                f"invalid {key}")
        result[key] = value.lower()
    name = data.get("baseRefName")
    require(isinstance(name, str) and name.strip(), "missing baseRefName")
    result["baseRefName"] = name
    for key in ("additions", "deletions", "changedFiles"):
        value = data.get(key)
        require(type(value) is int and value >= 0, f"invalid {key}")
        result[key] = value
    result["lines"] = result["additions"] + result["deletions"]
    return result


def advance(state, action, current, pass_id):
    """Mutate only this PR. A freeze persists even if a later diff shrinks."""
    if state is None:
        first = action == "first"
        state = dict(baseline=current if first else None, current=current,
                     passes=[], rounds=0 if first else None, phase="unreviewed",
                     freeze=None if first else "unknown history")
    changed = current != state["current"]
    state["current"] = current
    baseline = state["baseline"]
    if not state["freeze"]:
        if 100 * current["lines"] > 130 * baseline["lines"]:
            state["freeze"] = "growth exceeds 30%"
        elif action == "unknown":
            state["freeze"] = "unknown history"
        elif changed:
            state["phase"] = "needs review"

    at_cap = state["rounds"] is not None and state["rounds"] >= CAP
    if at_cap and (changed or action == "fix" or
                   (action == "review" and pass_id not in state["passes"])):
        state["freeze"] = state["freeze"] or "another round required at cap"

    if state["freeze"]:
        return state, "freeze", state["freeze"]

    phase = state["phase"]
    if action in ("first", "review"):
        if pass_id in state["passes"]:
            if phase != "reviewing" or pass_id != state["passes"][-1]:
                return state, "hold", "stale or completed pass"
        elif action == "first" and state["rounds"]:
            return state, "hold", "baseline already recorded"
        elif phase == "reviewing":
            return state, "hold", "finish active pass first"
        else:
            state["passes"].append(pass_id)
            state["rounds"] += 1
            state["phase"] = "reviewing"
    elif action in ("verify", "clean", "findings"):
        if phase != "reviewing" or pass_id != state["passes"][-1]:
            return state, "hold", "no matching active pass for this diff"
        if action == "clean":
            state["phase"] = "clean"
        elif action == "findings":
            state["phase"] = "needs fix"
            if at_cap:
                state["freeze"] = "unresolved findings at cap"
                return state, "freeze", state["freeze"]
    elif action == "fix":
        if phase == "reviewing":
            return state, "hold", "finish active pass first"
        state["phase"] = "needs review"
    elif action in ("handoff", "merge") and phase != "clean":
        return state, "hold", "current diff has no clean review"
    return state, "allow", action


def record(db, pr, previous, action, data, pass_id, evidence, *, replay=False):
    require(action in EVENTS, "invalid history event")
    if action in PASS_EVENTS:
        require(isinstance(pass_id, str) and pass_id.strip(), "missing pass ID")
    state, decision, reason = advance(previous, action, snapshot(data, pr), pass_id)
    # Historical passes may predate enforcement. Count them without permitting more.
    if replay and decision == "freeze" and action == "review" and pass_id not in state["passes"]:
        state["passes"].append(pass_id)
        state["rounds"] += 1
    event = dict(state, pr=pr, action=action, pass_id=pass_id, evidence=evidence,
                 decision=decision, reason=reason)
    if decision == "freeze":
        event["owner_alert"] = {
            "pr": pr, "reason": reason, "rounds": state["rounds"],
            "baseline": state["baseline"], "current": state["current"],
            "unresolved": "Fill from queue, including CI and evidence gaps",
            "options": ["split", "stop", "continue"],
            "instruction": "Alert owner directly and wait for explicit go",
        }
    db.execute("INSERT INTO events(pr, entry) VALUES (?, ?)", (pr, json.dumps(event)))
    return event


def run(db, args):
    pr = pr_key(args.pr)
    if args.action != "status":
        require(not sys.stdin.isatty(), "supply a JSON PR snapshot on stdin")
        data = json.load(sys.stdin)
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS events "
                   "(seq INTEGER PRIMARY KEY, pr TEXT NOT NULL, entry TEXT NOT NULL)")
        db.execute("CREATE INDEX IF NOT EXISTS by_pr ON events(pr, seq)")
    row = db.execute("SELECT entry FROM events WHERE pr=? ORDER BY seq DESC LIMIT 1",
                     (pr,)).fetchone()
    previous = json.loads(row[0]) if row else None
    if row:
        require(isinstance(previous, dict) and previous.get("pr") == pr, "invalid ledger entry")
        require(snapshot(dict(previous["current"], url=pr), pr) == previous["current"],
                "invalid current snapshot")
        baseline = previous["baseline"]
        if baseline is None:
            require(previous["freeze"] and previous["rounds"] is None, "missing baseline")
        else:
            require(snapshot(dict(baseline, url=pr), pr) == baseline, "invalid baseline")
            require(previous["rounds"] == len(set(previous["passes"])) > 0,
                    "inconsistent pass history")
    if args.action == "status":
        require(previous, "missing ledger entry, reconstruct or flag unknown")
        return previous
    if args.action == "recover":
        require(previous is None, "cannot replace existing ledger")
        history = json.loads(args.history.read_text(encoding="utf-8"))
        require(isinstance(history, list) and history, "empty history")
        for index, item in enumerate(history):
            require(isinstance(item, dict) and (item.get("action") == "first") == (index == 0),
                    "history must begin with exactly one first review")
            previous = record(db, pr, previous, item.get("action"), item.get("snapshot"),
                              item.get("pass_id"), args.evidence, replay=True)
            require(previous["decision"] != "hold", "inconsistent history")
        return record(db, pr, previous, "check", data, None, args.evidence)
    return record(db, pr, previous, args.action, data, args.pass_id, args.evidence)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=(*EVENTS, "recover", "status"))
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--pr", required=True)
    parser.add_argument("--pass-id")
    parser.add_argument("--evidence", help="reference to intake or reconstruction evidence")
    parser.add_argument("--history", type=Path, help="ordered JSON events for recover")
    args = parser.parse_args()
    if args.action in ("first", "recover", "unknown") and not (args.evidence or "").strip():
        parser.error("--evidence is required")
    if (args.action == "recover") != bool(args.history):
        parser.error("use --history only and always with recover")
    if not args.db.is_absolute():
        parser.error("--db must be an absolute persistent path")
    try:
        path = args.db.as_uri() + ("?mode=ro" if args.action == "status" else "")
        with sqlite3.connect(path, uri=True) as db:
            result = run(db, args)
        print(json.dumps(result, sort_keys=True))
        return 0 if result["decision"] == "allow" else 1
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
