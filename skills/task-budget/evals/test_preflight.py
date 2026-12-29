import unittest
from unittest.mock import patch
from argparse import Namespace
from pathlib import Path

from budget import preflight
import test_budget


class PreflightTests(unittest.TestCase):
    def setUp(self):
        fixture = test_budget.FocusedTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.args = Namespace(adaptive="files", write=False, isolated=False, reference=[fixture.reference],
                              edit_file=None, test_file=None, stage=None, max_test_runs=None)

    @patch("budget.report")
    def test_scopes_and_permissions(self, report):
        tools, mode, elapsed = preflight(self.args)
        self.assertEqual(mode, "focused-read")
        self.assertGreaterEqual(elapsed, 0)
        self.assertEqual([x["name"] for x in tools.settings()["dynamicTools"]], ["read_files"])
        with self.assertRaises(ValueError):
            tools.run("replace_block", {"old": "test", "new": "other"})
        self.args.write = True
        with self.assertRaises(ValueError):
            preflight(self.args)
        self.args.reference = []
        self.args.adaptive = "workspace"
        self.assertEqual(preflight(self.args)[1], "write")
        self.args.write = False
        self.assertEqual(preflight(self.args)[1], "read")
        self.args.adaptive = "text"
        self.assertEqual(preflight(self.args)[1], "isolated")

    def test_oversized_input_fails_without_fallback(self):
        path = Path("large")
        path.write_text("x" * 12001)
        self.args.reference = [path]
        with self.assertRaises(ValueError):
            preflight(self.args)
