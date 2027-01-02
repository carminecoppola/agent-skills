"""Check what a user reads when a limit is coarse or a session cannot start."""
import io
import json
import os
import queue
import re
import subprocess
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from test_budget import Budget, snapshot
import budget
from recovery import resume_prompt
from summary import coarse, display

SCRIPTS = Path(budget.__file__).parent
SERVER = """#!{python}
import json, sys
for raw in sys.stdin:
    msg = json.loads(raw)
    if "id" not in msg:
        continue
    if msg["method"] == {reject!r}:
        print(json.dumps(dict(id=msg["id"], error=dict(code=-1, message="SECRET token"))), flush=True)
    elif {reject!r} == "close":
        sys.exit(1)
    else:
        print(json.dumps(dict(id=msg["id"], result=dict(
            thread=dict(id="t", ephemeral=True), model="test"))), flush=True)
"""


class CoarseQuota(unittest.TestCase):
    def warnings(self, used, fraction=5):
        return list(coarse(Budget({"primary": snapshot(used, 0)["primary"]}, fraction)))

    def test_warns_only_when_the_share_at_least_doubles(self):
        for used, share in ((20, None), (50, None), (80, None), (90, "10%"), (95, "20%"), (98, "50%")):
            with self.subTest(used=used):
                found = self.warnings(used)
                self.assertEqual(len(found), 0 if share is None else 1)
                if share:
                    self.assertIn(f"{share} of what is left instead of 5%", found[0])
        self.assertEqual(self.warnings(95.5), [])
        self.assertEqual(self.warnings(95, 100), [])

    def test_shown_before_the_session_only(self):
        for status, expected in (("check", True), ("start", True), ("completed", False)):
            with self.subTest(status=status), redirect_stderr(io.StringIO()) as output:
                display(Budget(snapshot(95, 40), 5), status)
                self.assertEqual("stops at 96% used" in output.getvalue(), expected)


class Failures(unittest.TestCase):
    def check(self, path):
        return subprocess.run([sys.executable, "-B", str(SCRIPTS / "budget.py"), "--check"], capture_output=True,
                              text=True, encoding="utf-8", timeout=30,
                              env={**os.environ, "PATH": str(path), "PYTHONIOENCODING": "utf-8"})

    def test_missing_cli(self):
        with TemporaryDirectory() as folder:
            result = self.check(folder)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Codex CLI not found on PATH", result.stderr)

    @unittest.skipIf(os.name == "nt", "The fake CLI is a POSIX script")
    def test_server_failures_name_the_step_and_hide_raw_errors(self):
        for reject, expected in (("initialize", "Codex rejected initialize"), ("close", "--doctor"),
                                 ("account/rateLimits/read", "Check that codex is signed in")):
            with self.subTest(reject=reject), TemporaryDirectory() as folder:
                server = Path(folder) / "codex"
                server.write_text(SERVER.format(python=sys.executable, reject=reject))
                server.chmod(0o700)
                result = self.check(folder)
                self.assertEqual(result.returncode, 1)
                self.assertIn(expected, result.stderr)
                self.assertNotIn("SECRET", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_unanswered_request(self):
        client = budget.Client.__new__(budget.Client)
        client.send, client.next = Mock(return_value=1), Mock(side_effect=queue.Empty)
        with self.assertRaisesRegex(RuntimeError, "did not answer initialize"):
            client.call("initialize", {})

    def test_explanations_do_not_expose_contents_or_folders(self):
        cases = (FileNotFoundError(2, "No such file or directory", "/private folder/app.py"),
                 json.JSONDecodeError("SECRET", "SECRET", 0), UnicodeDecodeError("utf-8", b"SECRET", 0, 1, "SECRET"),
                 SyntaxError("SECRET"), KeyError("SECRET"), TypeError("SECRET"), queue.Empty(),
                 subprocess.TimeoutExpired("SECRET", 1))
        for error in cases:
            with self.subTest(type(error).__name__):
                text = budget.explain(error)
                self.assertTrue(text)
                self.assertNotIn("SECRET", text)
                self.assertNotIn("private folder", text)
        self.assertIn("app.py", budget.explain(cases[0]))


class Language(unittest.TestCase):
    def test_scripts_are_in_english(self):
        italian = re.compile(r"[àèéìòù]|\b(?:della|nessun[oa]?|richied\w+|soglia|turno|uscita|proposta)\b", re.I)
        for path in [*SCRIPTS.glob("*.py"), SCRIPTS / "report.html"]:
            with self.subTest(path.name):
                self.assertEqual(italian.findall(path.read_text(encoding="utf-8")), [])

    def test_older_unconfirmed_checkpoints_still_need_review(self):
        for status in ("In progress", "Unconfirmed", "In corso", "Stato da verificare"):
            with self.subTest(status), self.assertRaisesRegex(ValueError, "manual review"):
                resume_prompt({"exit_code": None, "status": status})


if __name__ == "__main__":
    unittest.main()
