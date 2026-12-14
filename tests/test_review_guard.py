import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "agent-organisation/scripts/review_guard.py"
PR = "https://example.org/org/repo/pull/7"


def snapshot(add=60, delete=40, head=1, **extras):
    return dict(url=PR, baseRefName="main", baseRefOid="b" * 40,
                headRefOid=f"{head:040x}", additions=add, deletions=delete,
                changedFiles=3) | extras


class GuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "ledger.sqlite3"

    def call(self, action, current=None, *, code=0, pass_id=None, history=None, pr=PR):
        # Each event runs in a fresh process, including each parallel reviewer check.
        command = [sys.executable, str(SCRIPT), action, "--pr", pr, "--db", str(self.db)]
        if pass_id:
            command.extend(["--pass-id", pass_id])
        if action in ("first", "recover", "unknown"):
            command.extend(["--evidence", "queue entry 1"])
        if history is not None:
            path = self.db.with_suffix(".json")
            path.write_text(json.dumps(history))
            command.extend(["--history", str(path)])
        result = subprocess.run(command, text=True, capture_output=True,
                                input=json.dumps(current if current is not None else snapshot()))
        self.assertEqual(result.returncode, code, (result.stderr, result.stdout))
        if code != 2:
            return json.loads(result.stdout)

    def test_status_does_not_initialize_and_corruption_stops(self):
        self.call("status", code=2)
        self.assertFalse(self.db.exists())
        self.call("first", pass_id="one")
        with sqlite3.connect(self.db) as db:
            entry = json.loads(db.execute("SELECT entry FROM events").fetchone()[0])
            entry["rounds"] = 0
            db.execute("UPDATE events SET entry=?", (json.dumps(entry),))
        self.call("check", code=2)
        self.call("first", pass_id="reset", code=2)

    def test_growth_checked_at_each_gate(self):
        for index, action in enumerate(("review", "verify", "fix", "handoff", "merge")):
            with self.subTest(action=action):
                pr = PR + str(index)
                self.call("first", snapshot(url=pr), pass_id="a", pr=pr)
                if action != "verify":
                    self.call("clean", snapshot(url=pr), pass_id="a", pr=pr)
                event = self.call(action, snapshot(91, 40, url=pr), pr=pr,
                                  pass_id="b" if action == "review" else "a", code=1)
                self.assertEqual(event["freeze"], "growth exceeds 30%")
                self.assertEqual(event["rounds"], 1)

    def test_concurrent_starts_share_one_round(self):
        command = [sys.executable, str(SCRIPT), "first", "--pr", PR, "--db", str(self.db),
                   "--pass-id", "shared", "--evidence", "intake"]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True) as first, subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as second:
            for process in (first, second):
                process.stdin.write(json.dumps(snapshot()))
                process.stdin.close()
            for process in (first, second):
                self.assertEqual(process.wait(), 0)
                self.assertEqual(json.load(process.stdout)["rounds"], 1)
        self.assertEqual(self.call("status")["passes"], ["shared"])

    def test_growth_retarget_and_sticky_freeze(self):
        self.call("first", pass_id="a")
        equal = snapshot(30, 100, 2, changedFiles=90)
        event = self.call("push", equal)
        self.assertEqual(event["current"]["lines"], 130)
        self.assertEqual(event["baseline"]["changedFiles"], 3)
        above = snapshot(30, 101, 2, baseRefOid="a" * 40, baseRefName="other")
        event = self.call("retarget", above, code=1)
        self.assertEqual(event["decision"], "freeze")
        alert = event["owner_alert"]
        self.assertEqual(alert["pr"], PR)
        self.assertEqual(alert["rounds"], 1)
        self.assertEqual(alert["baseline"]["lines"], 100)
        self.assertEqual(alert["current"]["lines"], 131)
        self.assertIn("unresolved", alert)
        self.assertEqual(alert["options"], ["split", "stop", "continue"])
        self.assertEqual(event["baseline"]["baseRefOid"], "b" * 40)
        self.assertEqual(event["current"]["baseRefOid"], "a" * 40)
        for action in ("push", "fix", "review", "first", "handoff", "merge", "status"):
            event = self.call(action, pass_id="b", code=1)
            self.assertEqual(event["rounds"], 1)
            self.assertEqual(event["freeze"], "growth exceeds 30%")
        with sqlite3.connect(self.db) as db:
            breach = db.execute("SELECT entry FROM events WHERE seq = 3").fetchone()
        self.assertEqual(json.loads(breach[0])["current"]["lines"], 131)

    def test_zero_and_isolated_pr(self):
        self.call("first", snapshot(0, 0), pass_id="a")
        self.call("check", snapshot(0, 0))
        self.call("fix", snapshot(0, 1), code=1)
        other = PR.replace("org/", "other/")
        self.call("first", snapshot(url=other), pass_id="a", pr=other)
        self.call("check", snapshot(url=other), code=2)
        alias = PR.replace("org/repo", "Org/Repo") + "/"
        self.assertEqual(self.call("status", pr=alias, code=1)["rounds"], 1)

    def test_pass_identity_stale_results_and_restart(self):
        self.call("first", pass_id="a")
        for action in ("verify", "review", "verify", "status"):
            self.assertEqual(self.call(action, pass_id="a")["rounds"], 1)
        self.call("review", pass_id="b", code=1)
        self.call("handoff", code=1)
        self.call("findings", pass_id="a")
        self.call("fix")
        new = snapshot(head=2)
        self.call("push", new)
        self.call("review", new, pass_id="a", code=1)
        event = self.call("review", new, pass_id="b")
        self.assertEqual(event["rounds"], 2)
        self.assertEqual(event["baseline"]["headRefOid"], snapshot()["headRefOid"])
        self.call("clean", new, pass_id="a", code=1)
        self.call("clean", new, pass_id="b")
        self.call("handoff", new)
        self.call("merge", snapshot(head=3), code=1)

    def history(self, rounds):
        events = []
        for n in range(1, rounds + 1):
            item = dict(pass_id=str(n), snapshot=snapshot(head=n))
            events.append(dict(item, action="first" if n == 1 else "review"))
            if n < rounds:
                events.append(dict(item, action="findings"))
        return events

    def tenth(self):
        self.call("recover", snapshot(head=9), history=self.history(9))
        self.call("findings", snapshot(head=9), pass_id="9")
        self.call("fix", snapshot(head=9))
        current = snapshot(head=10)
        self.assertEqual(self.call("review", current, pass_id="10")["rounds"], 10)
        self.call("verify", current, pass_id="10")
        return current

    def test_clean_tenth_can_finish_but_no_eleventh(self):
        current = self.tenth()
        self.call("clean", current, pass_id="10")
        self.call("handoff", current)
        self.call("merge", current)
        event = self.call("review", current, pass_id="11", code=1)
        self.assertEqual(event["rounds"], 10)
        self.assertEqual(event["decision"], "freeze")
        self.call("merge", current, code=1)

    def test_tenth_with_findings_freezes_immediately(self):
        current = self.tenth()
        event = self.call("findings", current, pass_id="10", code=1)
        self.assertEqual(event["decision"], "freeze")
        self.call("fix", current, code=1)

    def test_tenth_invalidated_by_rebase(self):
        current = self.tenth()
        self.call("clean", current, pass_id="10")
        self.assertEqual(self.call("push", snapshot(head=11), code=1)["decision"], "freeze")

    def test_tenth_ci_fix_freezes(self):
        current = self.tenth()
        self.call("clean", current, pass_id="10")
        self.assertEqual(self.call("fix", current, code=1)["decision"], "freeze")

    def test_unknown_never_reinitializes(self):
        event = self.call("review", pass_id="a", code=1)
        self.assertIsNone(event["baseline"])
        self.assertIsNone(event["rounds"])
        self.call("first", pass_id="a", code=1)
        self.call("recover", history=self.history(1), code=2)
        self.assertEqual(self.call("status", code=1)["freeze"], "unknown history")

    def test_recover_preserves_earlier_breach_and_actual_rounds(self):
        history = self.history(12)
        history.insert(2, dict(action="push", snapshot=snapshot(100, 31)))
        event = self.call("recover", history=history, code=1)
        self.assertEqual(event["freeze"], "growth exceeds 30%")
        self.assertEqual(event["rounds"], 12)
        self.assertEqual(event["baseline"]["lines"], 100)

    def test_bad_history_rolls_back_and_bad_data_stops(self):
        broken = self.history(2)
        broken[-1]["snapshot"]["additions"] = -1
        self.call("recover", history=broken, code=2)
        self.call("first", pass_id="1")
        for bad in (dict(additions=True), dict(deletions=-1), dict(headRefOid="short"),
                    dict(changedFiles=None), dict(baseRefName="")):
            self.call("push", snapshot() | bad, code=2)
        self.call("first", pass_id="reset", code=1)
        self.call("unknown", code=1)
        self.assertEqual(self.call("check", code=1)["rounds"], 1)


if __name__ == "__main__":
    unittest.main()
