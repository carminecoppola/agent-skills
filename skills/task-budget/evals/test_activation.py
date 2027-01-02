from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import activation


class ActivationTests(unittest.TestCase):
    def invoke(self, *args):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            with patch("os.execv") as launch, patch("subprocess.run") as run:
                try:
                    code = activation.main(args)
                except SystemExit as error:
                    code = error.code
                launch.assert_not_called()
                run.assert_not_called()
        return code, output.getvalue()

    def test_advisory_never_launches(self):
        code, message = self.invoke("advisory", "--percent", "5%")
        self.assertEqual(code, 0)
        self.assertIn("5% of remaining", message)
        self.assertIn("No quota reading", message)
        for value in ("0", "nan", "101", "-1", "inf"):
            with self.subTest(value=value):
                self.assertEqual(self.invoke("advisory", "--percent", value)[0], 2)

    def test_status_is_local(self):
        code, message = self.invoke("status")
        self.assertEqual(code, 0)
        self.assertIn("unverified", message)

    def test_managed_and_focused_delegate_without_rewriting(self):
        for args in (["--check"], ["--percent", "5", "--edit-file", "app.py", "Fix the bug"]):
            with patch("os.execv") as launch:
                activation.main(["managed", *args])
                launch.assert_called_once_with(
                    sys.executable, [sys.executable, "-B", str(SCRIPTS / "budget.py"), *args]
                )

    @unittest.skipIf(sys.platform == "win32", "POSIX symlink installation")
    def test_symlink_install_and_remove(self):
        with tempfile.TemporaryDirectory() as directory:
            link = Path(directory) / "task-budget"
            link.symlink_to(SCRIPTS / "task-budget")
            result = subprocess.run([sys.executable, str(link), "status"], cwd=directory,
                                    capture_output=True, check=True, timeout=5)
            self.assertIn(b"Advisory", result.stdout)
            link.unlink()
            self.assertTrue((SCRIPTS / "task-budget").is_file())
            self.assertEqual(list(Path(directory).iterdir()), [])
