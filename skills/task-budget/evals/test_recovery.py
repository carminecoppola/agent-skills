import unittest
from pathlib import Path

import test_budget
from record import Record
from recovery import validate, resume_prompt


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        fixture = test_budget.FocusedTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.path = Path("private.json")
        budget = test_budget.Budget(test_budget.snapshot(20, 40), 5)
        self.record = Record(budget, ["private task"], self.path, Path("metrics.json"), "model", "focused")
        self.record.focused = fixture.tools
        fixture.tools.run("replace_block", {"old": "old", "new": "new"})
        self.record.turn = 1
        self.record.item({"type": "fileChange", "id": "a", "status": "completed",
                          "changes": [{"path": "policy.py"}]})
        self.record.exit_code = 2
        self.record.note("interrupted")

    def test_validate_and_prepare_without_replay(self):
        state = validate(self.path)
        self.assertIn("policy.py", resume_prompt(state))
        self.assertIn("private task", resume_prompt(state))
        self.assertNotIn("private task", Path("metrics.json").read_text())
        self.assertNotIn("policy.py", Path("metrics.json").read_text())
        self.record.exit_code = 0
        self.record.note("completed")
        with self.assertRaises(ValueError):
            resume_prompt(validate(self.path))

    def test_changed_dependency(self):
        Path("check.py").write_text("changed")
        with self.assertRaises(ValueError):
            validate(self.path)

    def test_unconfirmed_requires_review(self):
        self.record.note("Stato da verificare")
        with self.assertRaises(ValueError):
            resume_prompt(validate(self.path))
