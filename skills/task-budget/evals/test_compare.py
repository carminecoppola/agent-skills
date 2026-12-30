import unittest

from compare import compare, distribution
from analyze import evaluate


def run(arm, total, verified=True, **changes):
    meta = {"arm": arm, "case": "single", "repeat": 1, "order": 1, "concurrent": "unknown",
            "model_requested": "model", "cli": "cli", "python": "python", "os": "os",
            "controller_sha256": {}, "oracle_sha256": "oracle", "input_sha256": {},
            "max_tokens": 100, "prompt_sha256": "prompt", **changes}
    trace = {"schema": 2, "budget": "5", "planned": 1, "verified": verified,
             "limits": {"targets": {"primary": "22"}, "max_tokens": 100},
             "events": [{"kind": "baseline", "used": {"primary": "20"}},
                        {"kind": "tokens", "tokens": total, "input": total - 2, "output": 2,
                         "cached": 10, "reasoning": 1},
                        {"kind": "read", "used": {"primary": "21"}},
                        {"kind": "finish", "turn": 1, "status": "completed", "exit_code": 0}]}
    return meta, evaluate(trace)


class CompareTests(unittest.TestCase):
    def test_redacted_quota_preserves_verdict_without_exposing_readings(self):
        trace = {"schema": 2, "planned": 1, "verified": True, "budget": "5",
                 "quota_redacted": {"timing": "unreached", "final_read": True},
                 "limits": {"max_tokens": 100},
                 "events": [{"kind": "baseline"}, {"kind": "tokens", "tokens": 80},
                            {"kind": "read"}, {"kind": "finish", "turn": 1, "status": "completed"}]}
        result = evaluate(trace)
        self.assertTrue(result["success"])
        self.assertTrue(result["quota_redacted"])
        self.assertIsNone(result["initial"])
        self.assertIsNone(result["last_observed"])
        self.assertEqual(result["excess_pp"], {})
        for bad in ({"events": trace["events"][:2] + trace["events"][3:]},
                    {"quota_redacted": {}}, {"limits": {"targets": {}}},
                    {"events": [{"kind": "baseline", "used": {}}] + trace["events"][1:]}):
            with self.assertRaises(ValueError):
                evaluate({**trace, **bad})

    def test_pair_only_when_correct(self):
        report = compare([run("A", 80), run("C", 40), run("D", 20, False)])
        self.assertEqual(report["paired_vs_A"][0]["saving_pct"], 50)
        self.assertIsNone(report["paired_vs_A"][1]["saving_pct"])
        self.assertEqual(report["groups"][1]["observations"]["total"]["median"], 40)

    def test_mismatch_and_duplicate_rejected(self):
        for other in (run("D", 40, cli="new"), run("A", 40), run("C", 40, oracle_sha256="different")):
            with self.assertRaises(ValueError):
                compare([run("A", 80), other])

    def test_missing_and_dispersion(self):
        self.assertIsNone(distribution([None]))
        self.assertEqual(distribution([1, 2, 8])["median_absolute_deviation"], 1)
        meta, _ = run("C", 20)
        report = compare([(meta, {"status": "missing_trace", "verified": None, "success": False})])
        self.assertEqual(report["groups"][0]["unknown"], 1)

    def test_reserve_and_token_excess(self):
        result = evaluate({"schema": 2, "budget": "5", "planned": 1, "verified": True,
                           "limits": {"targets": {"primary": "21"}, "max_tokens": 10},
                           "events": [{"kind": "baseline", "used": {"primary": "20"}},
                                      {"kind": "tokens", "tokens": 12},
                                      {"kind": "read", "used": {"primary": "22"}},
                                      {"kind": "finish", "turn": 1, "status": "completed", "exit_code": 2}]})
        self.assertEqual(result["excess_pp"]["primary"], "1")
        self.assertEqual(result["token_excess"], 2)
        self.assertFalse(result["success"])

    def test_observed_threshold_overrides_success_exit(self):
        for total in (99, 100, 120):
            with self.subTest(total=total):
                candidate = run("C", total)
                result = candidate[1]
                self.assertEqual(result["success"], total < 100)
                self.assertEqual(result["token_excess"], max(0, total - 100))
                pair = compare([run("A", 80), candidate])["paired_vs_A"][0]
                self.assertEqual(pair["both_verified_in_budget"], total < 100)
                if total >= 100:
                    self.assertIsNone(pair["saving_pct"])

    def test_missing_or_inconsistent_usage_excludes_success(self):
        trace = {"schema": 2, "planned": 1, "verified": True, "budget": "5",
                 "limits": {"max_tokens": 100}}
        baseline = {"kind": "baseline", "used": {"primary": "20"}}
        read = {"kind": "read", "used": {"primary": "21"}}
        finish = {"kind": "finish", "turn": 1, "status": "completed", "exit_code": 0}
        for totals in ([], [120, 60], [80, 60]):
            with self.subTest(totals=totals):
                usage = [{"kind": "tokens", "tokens": n} for n in totals]
                result = evaluate({**trace, "events": [baseline, *usage, read, finish]})
                self.assertIs(result["success"], False)
                if totals:
                    self.assertEqual(result["token_excess"], max(0, max(totals) - 100))
        usage = {"kind": "tokens", "tokens": 80}
        result = evaluate({**trace, "events": [baseline, usage, read, {**finish, "tokens": 120}]})
        self.assertFalse(result["success"])
        self.assertEqual(result["token_excess"], 20)
        self.assertFalse(evaluate({**trace, "events": [baseline, usage, finish]})["success"])
