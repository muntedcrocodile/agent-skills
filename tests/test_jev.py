from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "jev/scripts/jev.py"
spec = importlib.util.spec_from_file_location("jev", SCRIPT)
jev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(jev)

FAKE_KEY = "sk-or-test-only-not-a-real-key"
REQUEST = {"state": "The sky is blue.", "questions": {"q": {"type": "noul", "instructions": "Is the sky blue?"}}}


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class RecordingOpener:
    def __init__(self):
        self.headers = None

    def open(self, request, timeout):
        self.headers = dict(request.header_items())
        body = {"model": "typesafe/jev-1.14", "answers": {"q": {"type": "noul", "noul": 0.9}}}
        return FakeResponse(json.dumps(body).encode())


class JevCredentialTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.env = self.base / ".env"

    def write_env(self, text: str, mode: int = 0o600) -> None:
        self.env.write_text(text)
        self.env.chmod(mode)

    def test_skill_env_sits_beside_skill_md(self) -> None:
        self.assertEqual(jev.SKILL_ENV, ROOT.resolve() / "jev/.env")

    def test_reads_only_the_named_key_with_export_and_quotes(self) -> None:
        self.write_env(f"# comment\nOTHER_SECRET=nope\nexport OPENROUTER_API_KEY='{FAKE_KEY}'\n")
        self.assertEqual(jev.env_file_key(self.env), FAKE_KEY)

    def test_missing_file_or_empty_value_gives_no_key(self) -> None:
        self.assertIsNone(jev.env_file_key(self.base / "absent.env"))
        self.write_env("OPENROUTER_API_KEY=\n")
        self.assertIsNone(jev.env_file_key(self.env))

    def test_environment_takes_precedence_over_file(self) -> None:
        self.write_env("OPENROUTER_API_KEY=from-file\n")
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "from-env"}):
            self.assertEqual(jev.credential(self.env), "from-env")
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(jev.credential(self.env), "from-file")

    def test_group_or_world_readable_file_is_refused_without_echoing_it(self) -> None:
        for mode in (0o640, 0o604, 0o660):
            with self.subTest(mode=oct(mode)):
                self.write_env(f"OPENROUTER_API_KEY={FAKE_KEY}\n", mode)
                with self.assertRaises(jev.JevError) as caught:
                    jev.env_file_key(self.env)
                self.assertEqual(caught.exception.details["error"], "insecure_credential_file")
                self.assertNotIn(FAKE_KEY, json.dumps(caught.exception.details))

    def test_non_regular_file_is_refused(self) -> None:
        fifo = self.base / "fifo.env"
        os.mkfifo(fifo, 0o600)
        with self.assertRaises(jev.JevError) as caught:
            jev.env_file_key(fifo)
        self.assertEqual(caught.exception.details["error"], "insecure_credential_file")

    def test_symlinked_skill_directory_resolves_to_real_skill_env(self) -> None:
        """Claude Code, Codex and OpenCode expose the skill through symlinks or copies."""
        real = self.base / "checkout/jev"
        (real / "scripts").mkdir(parents=True)
        (real / "scripts/jev.py").write_bytes(SCRIPT.read_bytes())
        (real / ".env").write_text(f"OPENROUTER_API_KEY={FAKE_KEY}\n")
        (real / ".env").chmod(0o600)
        harness = self.base / "harness/skills"
        harness.mkdir(parents=True)
        (harness / "jev").symlink_to(real, target_is_directory=True)
        code = ("import runpy, sys; m = runpy.run_path(sys.argv[1]); "
                "print(m['SKILL_ENV']); print(m['credential']() == sys.argv[2])")
        environment = {k: v for k, v in os.environ.items() if k != "OPENROUTER_API_KEY"}
        result = subprocess.run([sys.executable, "-I", "-c", code, str(harness / "jev/scripts/jev.py"), FAKE_KEY],
                                capture_output=True, text=True, check=True, env=environment)
        self.assertEqual(result.stdout.split(), [str(real.resolve() / ".env"), "True"])

    def test_cli_uses_file_key_without_printing_it(self) -> None:
        self.write_env(f"OPENROUTER_API_KEY={FAKE_KEY}\n")
        request = self.base / "request.json"
        request.write_text(json.dumps(REQUEST))
        opener = RecordingOpener()
        stdout, stderr = io.StringIO(), io.StringIO()
        real_decide = jev.decide
        with patch.dict(os.environ, {}, clear=True), patch.object(jev, "SKILL_ENV", self.env), \
                patch.object(jev, "decide", lambda *a, **k: real_decide(*a, opener=opener)), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = jev.main(["--input", str(request)])
        self.assertEqual(code, 0)
        self.assertEqual(opener.headers["Authorization"], "Bearer " + FAKE_KEY)
        self.assertEqual(json.loads(stdout.getvalue())["response"]["answers"]["q"]["noul"], 0.9)
        self.assertNotIn(FAKE_KEY, stdout.getvalue() + stderr.getvalue())

    def test_missing_credential_error_names_file_not_key(self) -> None:
        with patch.dict(os.environ, {}, clear=True), patch.object(jev, "SKILL_ENV", self.base / "absent.env"):
            stderr = io.StringIO()
            request = self.base / "request.json"
            request.write_text(json.dumps(REQUEST))
            with contextlib.redirect_stderr(stderr):
                self.assertEqual(jev.main(["--input", str(request)]), 1)
        details = json.loads(stderr.getvalue())
        self.assertEqual(details["error"], "missing_credential")
        self.assertIn(".env", details["hint"])


if __name__ == "__main__":
    unittest.main()
