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
