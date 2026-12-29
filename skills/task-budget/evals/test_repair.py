import json
import unittest
from pathlib import Path
from unittest.mock import patch

import test_budget
from guard import Guard
from policy import Budget
from repair import Repair


class RepairTests(unittest.TestCase):
    def setUp(self):
        fixture = test_budget.FocusedTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.file = fixture.target
        self.file.write_text("def unused():\n    return 'secret'\n\ndef add(a, b):\n    return a - b\n")
        self.stage = Path("bundle.json")
        self.guard = Guard(Budget(test_budget.snapshot(20, 40), 5))
        self.guard.start()
        with patch("focused.sys.platform", "darwin"), patch.object(Path, "is_file", return_value=True):
            self.repair = Repair([self.file], [], fixture.reference, self.stage, "Fix add")
        self.repair.answers.append("def add(a, b):\n    return a + b")

    def test_extract_and_apply_only_after_pass(self):
        self.assertNotIn("secret", self.repair.prompt)
        self.assertNotIn("check.py", self.repair.prompt)
        with patch("focused.run_test", return_value=(0, "OK")) as run:
            self.repair.verify_proposal(True, None, self.guard)
        self.assertIn("return a + b", run.call_args.args[0]["policy.py"])
        self.assertIn("return a + b", self.file.read_text())
        self.assertEqual(self.repair.test_runs, 1)

    def test_failure_leaves_read_only_proposal(self):
        with patch("focused.run_test", return_value=(1, "failed")):
            self.repair.verify_proposal(True, None, self.guard)
        self.assertIn("a - b", self.file.read_text())
        self.assertFalse(json.loads(self.stage.read_text())["ready"])

    def test_deadline_during_test_blocks_application(self):
        def finish_after_deadline(*args):
            self.guard.max_seconds = 1
            self.guard.started -= 2
            return 0, "OK"

        with patch("focused.run_test", side_effect=finish_after_deadline):
            result, _ = self.repair.verify_proposal(True, None, self.guard)
        self.assertEqual(result, 2)
        self.assertEqual(self.guard.reason, "time")
        self.assertIn("a - b", self.file.read_text())
        self.assertFalse(json.loads(self.stage.read_text())["ready"])

    def test_reject_unexpected_code(self):
        for text in ("def add(a): return a", "def add(a,b): return 1\nprint(0)",
                     "def other(a,b): return 1", "def add(a,b): return open('a')",
                     "@decorator\ndef add(a,b): return a"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.repair.proposed(text)

    def test_return_annotation_presence_is_part_of_signature(self):
        for original, proposed in (("", " -> None"), (" -> None", ""), (" -> int", " -> str")):
            with self.subTest(original=original, proposed=proposed):
                source = f"def add(a, b){original}: return a - b\n"
                self.file.write_text(source)
                with patch("focused.sys.platform", "darwin"), patch.object(Path, "is_file", return_value=True):
                    repair = Repair([self.file], [], self.repair.test_file, self.stage, "Fix add")
                repair.answers.append(f"def add(a, b){proposed}: return a + b")
                with patch("focused.run_test", return_value=(0, "OK")) as run, \
                        self.assertRaisesRegex(ValueError, "Signature"):
                    repair.verify_proposal(True, None, self.guard)
                run.assert_not_called()
                self.assertFalse(self.stage.exists())
                self.assertEqual(self.file.read_text(), source)
                self.assertIn("return a + b", repair.proposed(
                    f"def add(a, b){original}: return a + b")[self.file.name])

    def test_stale_source(self):
        self.file.write_text("user change")
        with self.assertRaises(ValueError):
            self.repair.verify_proposal(True, None, self.guard)
        self.assertEqual(self.file.read_text(), "user change")
