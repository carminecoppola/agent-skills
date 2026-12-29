import json
import os
import sys
import unittest
from decimal import Decimal, localcontext
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import Mock, patch

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from budget import run_session, run_turn
from policy import Budget, percent, threshold
from summary import remaining, save_report
from record import Record
from analyze import summarize
from focused import Focused
from fixtures.decimal.check import Percentages


def window(used, duration=300):
    return {"usedPercent": used, "windowDurationMins": duration, "resetsAt": 4102444800}


def snapshot(primary, secondary):
    return {"limitId": "codex", "primary": window(primary), "secondary": window(secondary, 10080)}


class FocusedTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(folder.name)
        self.target = Path("policy.py")
        self.reference = Path("check.py")
        self.target.write_bytes(b"old\r\n")
        self.reference.write_text("test")
        self.tools = Focused(self.target, [self.reference])

    def test_edit_once_and_preserve_reference(self):
        self.assertIn("test", self.tools.run("read_files", {}))
        self.tools.run("replace_block", {"old": "old", "new": "new"})
        self.assertEqual(self.target.read_bytes(), b"new\r\n")
        self.assertEqual(self.reference.read_text(), "test")
        with self.assertRaises(ValueError):
            self.tools.run("replace_block", {"old": "new", "new": "other"})

    def test_multiple_files_and_test_invalidation(self):
        extra = Path("summary.py")
        extra.write_text("before")
        with patch("focused.sys.platform", "darwin"), patch.object(Path, "is_file", return_value=True):
            tools = Focused([self.target, extra], [], self.reference)
        with patch("focused.run_test", return_value=(0, "OK")) as runner:
            tools.run("replace_block", {"file": "policy.py", "old": "old", "new": "new"})
            tools.run("run_tests", {})
            self.assertEqual(tools.test_result, 0)
            tools.run("replace_block", {"file": "summary.py", "old": "before", "new": "after"})
            self.assertIsNone(tools.test_result)
            tools.run("run_tests", {})
            self.assertEqual(runner.call_count, 2)
            self.assertEqual(tools.test_result, 0)
            self.assertEqual(extra.read_text(), "after")
            with self.assertRaises(ValueError):
                tools.run("run_tests", {"command": "other"})
            with self.assertRaises(ValueError):
                tools.run("replace_block", {"file": "check.py", "old": "test", "new": "other"})
            self.assertEqual(self.reference.read_text(), "test")

    def test_test_script_cannot_be_writable(self):
        with self.assertRaises(ValueError):
            Focused([self.target, self.reference], [], self.reference)

    def test_reject_ambiguous_stale_or_unauthorized_edits(self):
        self.target.write_text("aaa")
        tools = Focused(self.target, [self.reference])
        with self.assertRaises(ValueError):
            tools.run("replace_block", {"old": "aa", "new": "x"})
        with self.assertRaises(ValueError):
            tools.run("replace_block", {"old": "aaa", "new": "x", "path": "check.py"})
        with self.assertRaises(ValueError):
            self.tools.run("replace_block", {"old": "old", "new": "new"})
        self.assertEqual(self.target.read_text(), "aaa")

    @unittest.skipIf(os.name == "nt", "Symlink creation can require elevated Windows privileges")
    def test_reject_symlink_and_parent_path(self):
        link = Path("link.py")
        link.symlink_to(self.target)
        for path in (link, Path("../policy.py")):
            with self.assertRaises(ValueError):
                Focused(path, [])


class BudgetTests(unittest.TestCase):
    def test_tiny_fraction_does_not_stop_at_baseline(self):
        with localcontext() as ctx:
            ctx.prec = 8
            budget = Budget(snapshot(20, 40), "1e-30")
            self.assertEqual(budget.targets["primary"], Decimal("20." + "0" * 30 + "8"))
            self.assertFalse(budget.update(snapshot(20, 40), 1))
            self.assertTrue(budget.update(snapshot(21, 40), 1))
            self.assertEqual(ctx.prec, 8)

    def test_precision_bound_and_exact_margin(self):
        with self.assertRaises(ValueError):
            percent("1e-1000000000")
        self.assertEqual(percent("0e-1000000000"), 0)
        self.assertEqual(percent("1.000e-100"), Decimal("1e-100"))
        start = Decimal("99." + "9" * 100)
        target = threshold(start, "1e-100")
        self.assertEqual(remaining(start, target), "Restano 0," + "0" * 201 + "1 punti")

    def test_invalid_second_window_does_not_change_first(self):
        budget = Budget(snapshot(20, 40), 5)
        with self.assertRaises(ValueError):
            budget.update(snapshot(24, 39), 1)
        self.assertEqual(budget.current, budget.initial)

    def test_recovery_and_private_data_exclusion(self):
        with TemporaryDirectory() as folder:
            note, trace = Path(folder) / "resume.md", Path(folder) / "metrics.json"
            budget = Budget(snapshot(20, 40), 5)
            record = Record(budget, ["private task", "next step"], note, trace, "model", "write")
            record.turn = 1
            record.item({"type": "fileChange", "id": "a", "status": "completed",
                         "changes": [{"path": "private.py"}]})
            record.item({"type": "commandExecution", "id": "b", "command": "run private tests",
                         "status": "completed", "exitCode": 0})
            record.note("interrupted")
            self.assertIn("private.py", note.read_text())
            self.assertIn("run private tests", note.read_text())
            self.assertIn("private task", note.read_text())
            self.assertNotIn("private", trace.read_text())
            self.assertNotIn("next step", trace.read_text())

    def test_timing_and_quality(self):
        def trace(kind, used, verified):
            return {"budget": "5", "planned": 1, "verified": verified, "events": [
                {"kind": "baseline", "used": {"primary": "20"}},
                {"kind": kind, "used": {"primary": used}},
                {"kind": "finish", "turn": 1, "status": "completed"},
            ]}
        result = summarize([trace("quota", "25", True), trace("read", "24", True),
                            trace("read", "23", None), trace("read", "22", False),
                            trace("read", "21", True)])
        self.assertEqual(result["first_seen_after_turn"], 1)
        self.assertEqual(result["first_seen_during_turn"], 1)
        self.assertEqual(result["overshoots"], 1)
        self.assertFalse(result["per_run"][1]["success"])
        self.assertTrue(result["per_run"][-1]["success"])
        self.assertEqual(result["verified_within_budget"], 1)
        self.assertEqual(result["unverified"], 1)

    def test_invalid_budget_text(self):
        for value in ("abc", "", "NaN", "Infinity", "-1", "101"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                percent(value)
        self.assertEqual(percent("12.5"), 12.5)

    def test_followups_stop_at_original_limit(self):
        for fraction, used in [(5, 24), (10, 28)]:
            with self.subTest(fraction=fraction):
                client = Mock()
                client.send.side_effect = [1, 2]
                client.next.side_effect = [
                    {"id": n, "result": {"turn": {"id": str(n)}}} if started else
                    {"method": "turn/completed", "params": {
                        "threadId": "thread", "turn": {"id": str(n), "status": "completed"},
                    }}
                    for n in (1, 2) for started in (True, False)
                ]
                client.call.side_effect = [
                    {"rateLimits": snapshot(used - 1, 40)}, {"rateLimits": snapshot(used, 40)}
                ]
                budget = Budget(snapshot(20, 40), fraction)
                code, status, _ = run_session(client, "thread", budget, ["a", "b", "c"])
                self.assertEqual((code, status), (2, "completed"))
                self.assertEqual(client.send.call_count, 2)
                self.assertEqual(budget.targets["primary"], used)

    def test_regression_cases(self):
        for a, b, c, d, fraction, expected in json.loads((HERE / "cases.json").read_text()):
            with self.subTest(initial=(a, b), current=(c, d)):
                budget = Budget(snapshot(a, b), fraction)
                self.assertEqual(budget.update(snapshot(c, d), 1), expected)

    def test_sparse_event_retains_initial_threshold(self):
        budget = Budget(snapshot(20, 40), 5)
        self.assertFalse(budget.update({"primary": window(23)}, 1, sparse=True))
        self.assertTrue(budget.update({"primary": window(24)}, 2, sparse=True))
        self.assertEqual(budget.current["secondary"], 40)

    def test_expired_window_even_when_omitted(self):
        budget = Budget(snapshot(20, 40), 5)
        with self.assertRaises(ValueError):
            budget.update({}, 4102444800, sparse=True)

    def test_report_distinguishes_completion_and_excess(self):
        budget = Budget(snapshot(20, 40), 5)
        budget.update(snapshot(25, 40), 1)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "report.html"
            save_report(path, budget, "completed", None)
            report = path.read_text()
            self.assertIn("Turno completato", report)
            self.assertIn("Superata di 1 punto", report)
            self.assertIn("Restano 3 punti", report)
            with self.assertRaises(FileExistsError):
                save_report(path, budget, "check", None)

    def test_turn_completed_during_interrupt(self):
        client = Mock()
        client.send.side_effect = [1, 2]
        client.next.side_effect = [
            {"id": 1, "result": {"turn": {"id": "t"}}},
            {"method": "account/rateLimits/updated", "params": {"rateLimits": snapshot(20, 43)}},
            {"method": "turn/completed", "params": {
                "threadId": "thread", "turn": {"id": "t", "status": "completed"},
            }},
        ]
        status, _ = run_turn(client, "thread", Budget(snapshot(20, 40), 5), "review")
        self.assertEqual(status, "completed_after_request")

    def test_interrupt_only_once_and_wait_for_confirmation(self):
        for fraction, used in [(5, 25), (10, 29)]:
            with self.subTest(fraction=fraction):
                self.assert_interrupt(fraction, used)

    def assert_interrupt(self, fraction, used):
        client = Mock()
        client.send.side_effect = [1, 2]
        event = {"method": "account/rateLimits/updated", "params": {"rateLimits": snapshot(used, 40)}}
        client.next.side_effect = [
            {"id": 1, "result": {"turn": {"id": "t"}}},
            event, event, {"id": 2, "result": {}},
            {"method": "turn/completed", "params": {
                "threadId": "thread", "turn": {"id": "t", "status": "interrupted"},
            }},
        ]
        budget = Budget(snapshot(20, 40), fraction)
        status, _ = run_turn(client, "thread", budget, "review")
        self.assertEqual(status, "interrupted")
        self.assertEqual(client.send.call_count, 2)
        client.send.assert_called_with("turn/interrupt", {"threadId": "thread", "turnId": "t"})
        self.assertEqual(budget.current["primary"] - budget.targets["primary"], 1)


if __name__ == "__main__":
    unittest.main()
