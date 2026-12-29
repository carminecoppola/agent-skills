import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import test_budget
from focused import Focused
import staging


class StagingTests(unittest.TestCase):
    def setUp(self):
        fixture = test_budget.FocusedTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.path = Path("proposal.json")
        self.target = fixture.target
        self.reference = fixture.reference
        self.target.chmod(0o640)
        self.tools = Focused(self.target, [self.reference], stage=self.path)
        self.tools.run("replace_block", {"old": "old", "new": "new"})

    def test_explicit_apply_and_rollback(self):
        self.assertEqual(self.target.read_bytes(), b"old\r\n")
        with self.assertRaises(ValueError):
            staging.apply(self.path)
        self.tools.write_proposal(ready=True)
        staging.apply(self.path)
        self.assertEqual(self.target.read_bytes(), b"new\r\n")
        if os.name == "posix":
            self.assertEqual(self.target.stat().st_mode & 0o777, 0o640)
        with self.assertRaises(ValueError):
            staging.apply(self.path)
        staging.apply(self.path, rollback=True)
        self.assertEqual(self.target.read_bytes(), b"old\r\n")

    def test_reject_stale_reference_or_target(self):
        self.tools.write_proposal(ready=True)
        self.reference.write_text("changed")
        with self.assertRaises(ValueError):
            staging.apply(self.path)
        self.assertEqual(self.target.read_bytes(), b"old\r\n")

    def test_reject_late_user_edit(self):
        self.tools.write_proposal(ready=True)
        staging.apply(self.path)
        self.target.write_text("user")
        with self.assertRaises(ValueError):
            staging.apply(self.path, rollback=True)
        self.assertEqual(self.target.read_text(), "user")

    def test_forged_path_and_hardlink(self):
        data = staging.load(self.path)
        data["files"]["../unsafe"] = {}
        self.path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            staging.load(self.path)
        os.link(self.target, "duplicate")
        with self.assertRaises(ValueError):
            Focused(self.target, [])

    def test_failure_leaves_original_and_no_temp(self):
        self.tools.write_proposal(ready=True)
        before = set(Path.cwd().iterdir())
        with patch("record.os.replace", side_effect=OSError):
            with self.assertRaises(OSError):
                staging.apply(self.path)
        self.assertEqual(before, set(Path.cwd().iterdir()))
        self.assertEqual(self.target.read_bytes(), b"old\r\n")

    def test_external_proposal_replacement_is_preserved(self):
        self.path.write_text("external")
        with self.assertRaises(ValueError):
            self.tools.write_proposal(ready=True)
        self.assertEqual(self.path.read_text(), "external")

    def test_partial_apply_records_only_completed_changes(self):
        second = Path("two.py")
        second.write_text("before")
        bundle = Path("multi.json")
        tools = Focused([self.target, second], [], stage=bundle)
        for file, old in (("policy.py", "old"), ("two.py", "before")):
            tools.run("replace_block", {"file": file, "old": old, "new": "new"})
        tools.write_proposal(ready=True)
        replace = staging.replace

        def fail_second(path, expected, text):
            if path == second:
                raise OSError("failure")
            return replace(path, expected, text)

        with patch("staging.replace", side_effect=fail_second), self.assertRaises(OSError):
            staging.apply(bundle)
        self.assertEqual(set(staging.load(bundle)["applied"]), {"policy.py"})
        staging.apply(bundle, rollback=True)
        self.assertEqual(self.target.read_bytes(), b"old\r\n")
        self.assertEqual(second.read_text(), "before")
