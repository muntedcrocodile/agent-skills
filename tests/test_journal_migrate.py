from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_journal import HOST, SCRIPTS, ServiceCase  # noqa: E402

sys.path.insert(0, str(SCRIPTS))
import migrate_legacy  # noqa: E402

MIGRATE = SCRIPTS / "migrate_legacy.py"

# Cards exactly as the old template's card() emitted them.
OLD_PAGE = """<!doctype html>
<html lang="en">
  <body>
    <main>
      <p class="eyebrow">Project journal</p>
      <h1>orphan &amp; co</h1>
      <section aria-labelledby="active">
        <h2 id="active">Active</h2>
        <article class="item s-reoccured">
<header><span class="badge s-reoccured">[REOCCURED]</span> <h3>Upgrade &lt;pinned&gt; deps</h3></header>
<p>Line one
line two with &#x27;quotes&#x27;</p>
<p class="meta"><code>bump-deps</code> · <span class="tag">follow-up</span> · <span class="tag">ci</span> · <code>a.py:1 · b.py:2</code> · seen 2× · updated <time>2026-11-14T10:06:10+00:00</time></p>
<ul class="notes"><li><time>2026-11-14T10:05:00+00:00</time> [DONE] Done in a1b2c3d</li><li><time>2026-11-14T10:06:10+00:00</time> [REOCCURED] Encountered again after being marked DONE</li></ul>
</article>
<article class="item s-doing">
<header><span class="badge s-doing">[DOING]</span> <h3>Try a dark theme</h3></header>
<p class="meta"><code>dark-mode</code> · updated <time>2026-11-14T10:07:00+00:00</time></p>
</article>
      </section>
      <details>
        <summary>Done (0)</summary>
        <p class="empty">No completed items.</p>
      </details>
    </main>
  </body>
</html>
"""


class MigrationTests(ServiceCase):
    def setUp(self) -> None:
        super().setUp()
        self.legacy = self.project / ".agent-journal/journal.json"
        self.legacy.parent.mkdir()
        self.data = {"project": "demo", "entries": [
            {"key": "leak", "title": "Leak", "detail": "d", "where": "x.py:1", "tags": ["bug"],
             "created": "2026-11-01T00:00:00+00:00", "occurrences": 1, "status": "DONE", "updated": "2026-11-02T00:00:00+00:00",
             "history": [{"at": "2026-11-01T00:00:00+00:00", "status": "TODO"},
                         {"at": "2026-11-02T00:00:00+00:00", "status": "DONE", "note": "fixed"}]},
            {"key": "idea", "title": "Idea", "detail": "", "where": "", "tags": ["idea"],
             "created": "2026-11-03T00:00:00+00:00", "occurrences": 1, "status": "TODO", "updated": "2026-11-03T00:00:00+00:00",
             "history": [{"at": "2026-11-03T00:00:00+00:00", "status": "TODO"}]}]}
        self.save()

    def save(self) -> None:
        self.legacy.write_text(json.dumps(self.data))

    def migrate(self, *arguments: str) -> str:
        result = subprocess.run([sys.executable, str(MIGRATE), *arguments], capture_output=True, text=True, env=self.env)
        if result.returncode != 0:
            self.fail(result.stderr)
        return result.stdout

    def dump(self) -> list[str]:
        with closing(sqlite3.connect(self.db)) as connection:
            return list(connection.iterdump())

    def test_import_is_idempotent_and_catches_late_writes(self) -> None:
        self.assertIn("2 new entries", self.migrate("diff", str(self.legacy)))
        self.assertIn("would import", self.migrate("import", str(self.legacy), "--dry-run"))
        self.assertEqual(self.entries(), [])
        output = self.migrate("import", str(self.legacy), "--by", "1: Importer")
        self.assertIn("-> project id example.com/team/demo: 2 added, 0 updated, 0 unchanged", output)
        entries = {e["key"]: e for e in self.entries()}
        self.assertEqual(entries["leak"]["status"], "DONE")
        origin = entries["leak"]["origin"]
        self.assertEqual(origin["migrated_from"], f"{HOST}:{self.legacy.resolve()}")
        self.assertEqual((origin["host"], origin["by"]), (HOST, "1: Importer"))
        self.assertIn("user", origin)
        self.assertEqual(len(entries["leak"]["history"]), 2)
        self.assertIn("migrated from", self.project_page())
        self.assertIn("by 1: Importer", self.project_page())
        before = self.dump()
        self.assertIn("0 added, 0 updated, 2 unchanged", self.migrate("import", str(self.legacy)))
        self.assertEqual(self.dump(), before)
        self.assertIn("up to date", self.migrate("diff", str(self.legacy)))

        # An agent still on the old skill writes to the legacy file after the switch-over.
        self.data["entries"][0]["history"].append({"at": "2026-12-01T00:00:00+00:00", "status": "REOCCURED", "note": "again"})
        self.data["entries"][0].update(status="REOCCURED", updated="2026-12-01T00:00:00+00:00", occurrences=2,
                                       detail="new detail", tags=["bug", "regression"])
        self.data["entries"].append({"key": "late", "title": "Late", "detail": "", "where": "", "tags": [],
                                     "created": "2026-12-02T00:00:00+00:00", "occurrences": 1, "status": "TODO",
                                     "updated": "2026-12-02T00:00:00+00:00",
                                     "history": [{"at": "2026-12-02T00:00:00+00:00", "status": "TODO"}]})
        self.save()
        diff = self.migrate("diff", str(self.legacy))
        self.assertIn("1 new entries, 1 changed entries", diff)
        self.assertIn("+ entry late [TODO] Late", diff)
        self.assertIn("+ history leak 2026-12-01T00:00:00+00:00 [REOCCURED] again", diff)
        self.assertIn("1 added, 1 updated, 1 unchanged", self.migrate("import", str(self.legacy)))
        leak = {e["key"]: e for e in self.entries()}["leak"]
        self.assertEqual((leak["status"], leak["occurrences"], leak["detail"], leak["tags"]),
                         ("REOCCURED", 2, "new detail", ["bug", "regression"]))
        self.assertEqual(len(leak["history"]), 3)
        before = self.dump()
        self.assertIn("0 added, 0 updated, 3 unchanged", self.migrate("import", str(self.legacy)))
        self.assertEqual(self.dump(), before)

    def test_merge_with_live_entries_keeps_both_histories(self) -> None:
        self.cli("add", "--key", "leak", "--title", "Leak", "--note", "live")
        self.migrate("import", str(self.legacy))
        leak = {e["key"]: e for e in self.entries()}["leak"]
        self.assertEqual(leak["created"], "2026-11-01T00:00:00+00:00")
        self.assertEqual([h.get("note") for h in leak["history"]], [None, "fixed", "live"])
        self.assertEqual(leak["status"], "TODO")
        self.assertIn("0 added, 0 updated, 2 unchanged", self.migrate("import", str(self.legacy)))

    def test_entry_status_newer_than_its_history(self) -> None:
        self.data["entries"][1].update(status="DONE", updated="2026-11-04T00:00:00+00:00")
        self.save()
        self.migrate("import", str(self.legacy))
        idea = {e["key"]: e for e in self.entries()}["idea"]
        self.assertEqual(idea["status"], "DONE")
        self.assertEqual([(h["at"], h["status"]) for h in idea["history"]],
                         [("2026-11-03T00:00:00+00:00", "TODO"), ("2026-11-04T00:00:00+00:00", "DONE")])
        self.assertIn("0 added, 0 updated, 2 unchanged", self.migrate("import", str(self.legacy)))

    def test_over_long_fields_are_truncated_and_reported(self) -> None:
        self.data["entries"][0]["title"] = "T" * 2000
        self.data["entries"][0]["history"][1]["note"] = "n" * 70000
        self.data["entries"][0]["key"] = "K" * 300
        self.save()
        output = self.migrate("import", str(self.legacy))
        self.assertIn("truncated " + "k" * 64 + ": title truncated from 2000 characters", output)
        self.assertIn("note at 2026-11-02T00:00:00+00:00 truncated from 70000 characters", output)
        self.assertIn("2 added", output)
        entry = {e["key"]: e for e in self.entries()}["k" * 64]
        self.assertEqual(len(entry["title"]), 1000)
        self.assertTrue(entry["title"].endswith(" …[truncated]"))
        self.assertIn("0 added, 0 updated, 2 unchanged", self.migrate("import", str(self.legacy)))

    def test_diff_with_project_id(self) -> None:
        output = self.migrate("diff", str(self.legacy), "--project-id", "local/archive/demo")
        self.assertIn("-> project id local/archive/demo: 2 new entries", output)
        self.migrate("import", str(self.legacy), "--project-id", "local/archive/demo")
        self.assertIn("project id local/archive/demo: up to date", self.migrate("diff", str(self.legacy), "--project-id", "local/archive/demo"))
        self.assertEqual(self.entries(), [])

    def test_project_dir_and_isolation(self) -> None:
        other = self.repo("other", "https://example.com/team/other.git")
        self.migrate("import", str(self.legacy), "--project-dir", str(other))
        self.assertEqual(self.entries(), [])
        self.assertEqual(len(self.entries(other)), 2)

    def test_html_import(self) -> None:
        page_dir = self.base / "journal-orphan"
        page_dir.mkdir()
        (page_dir / "index.html").write_text(OLD_PAGE)
        name, entries = migrate_legacy.parse_page(OLD_PAGE)
        self.assertEqual(name, "orphan & co")
        first = entries[0]
        self.assertEqual((first["key"], first["title"], first["status"], first["occurrences"]),
                         ("bump-deps", "Upgrade <pinned> deps", "REOCCURED", 2))
        self.assertEqual(first["detail"], "Line one\nline two with 'quotes'")
        self.assertEqual((first["where"], first["tags"]), ("a.py:1 · b.py:2", ["follow-up", "ci"]))
        self.assertEqual([h["status"] for h in first["history"]], ["DONE", "REOCCURED"])
        self.assertEqual(entries[1]["history"], [{"at": "2026-11-14T10:07:00+00:00", "status": "DOING"}])
        project = "local/archive/journal-orphan"
        self.assertIn("2 added", self.migrate("import-html", str(page_dir), "--project-id", project))
        before = self.dump()
        self.assertIn("0 added, 0 updated, 2 unchanged", self.migrate("import-html", str(page_dir), "--project-id", project))
        self.assertEqual(self.dump(), before)
        status, body = self.page("/p/local/archive/journal-orphan/")
        self.assertEqual(status, 200)
        self.assertIn("<h1>orphan &amp; co</h1>", body)
        self.assertIn("Upgrade &lt;pinned&gt; deps", body)
        with self.assertRaises(ValueError):
            migrate_legacy.parse_page("<html><h1>Report</h1></html>")
        with self.assertRaises(ValueError):
            migrate_legacy.parse_page(OLD_PAGE.replace("<p class=\"meta\"><code>dark-mode", "<p class=\"meta\"><b>dark-mode"))


if __name__ == "__main__":
    unittest.main()
