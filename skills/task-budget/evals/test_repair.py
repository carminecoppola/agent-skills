import json
import unittest
from pathlib import Path
from unittest.mock import patch

import test_budget
from repair import Repair


class RepairTests(unittest.TestCase):
    def setUp(self):
        fixture = test_budget.FocusedTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.file = fixture.target
        self.file.write_text("def unused():\n    return 'secret'\n\ndef add(a, b):\n    return a - b\n")
        self.stage = Path("bundle.json")
        with patch("focused.sys.platform", "darwin"), patch.object(Path, "is_file", return_value=True):
            self.repair = Repair([self.file], [], fixture.reference, self.stage, "Fix add")
        self.repair.answers.append("def add(a, b):\n    return a + b")

    def test_extract_and_apply_only_after_pass(self):
        self.assertNotIn("secret", self.repair.prompt)
        self.assertNotIn("check.py", self.repair.prompt)
        with patch("focused.run_test", return_value=(0, "OK")) as run:
            self.repair.verify_proposal(True, None)
        self.assertIn("return a + b", run.call_args.args[0]["policy.py"])
        self.assertIn("return a + b", self.file.read_text())
        self.assertEqual(self.repair.test_runs, 1)

    def test_failure_leaves_read_only_proposal(self):
        with patch("focused.run_test", return_value=(1, "failed")):
            self.repair.verify_proposal(True, None)
        self.assertIn("a - b", self.file.read_text())
        self.assertFalse(json.loads(self.stage.read_text())["ready"])

    def test_reject_unexpected_code(self):
        for text in ("def add(a): return a", "def add(a,b): return 1\nprint(0)",
                     "def other(a,b): return 1", "def add(a,b): return open('a')",
                     "@decorator\ndef add(a,b): return a"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.repair.proposed(text)

    def test_stale_source(self):
        self.file.write_text("user change")
        with self.assertRaises(ValueError):
            self.repair.verify_proposal(True, None)
        self.assertEqual(self.file.read_text(), "user change")
