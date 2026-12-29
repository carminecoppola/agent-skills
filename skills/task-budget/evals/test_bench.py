import tempfile
import unittest
from pathlib import Path

from bench import schedule, prepare, verify, command
from corpus import CASES


class CorpusTests(unittest.TestCase):
    def test_schedule(self):
        rows = list(schedule(2, 42))
        self.assertEqual(len(rows), 72)
        self.assertEqual(rows, list(schedule(2, 42)))
        for i in range(0, len(rows), 4):
            self.assertEqual({row["arm"] for row in rows[i:i+4]}, set("ABCD"))

    def test_oracles_reject_frozen_inputs(self):
        for name, case in CASES.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as temp:
                work = Path(temp) / "work"
                prepare(case, work)
                self.assertFalse(verify(case, work))

    def test_oracles_accept_reference_repairs(self):
        repairs = {
            "single": "def clamp(x, low, high):\n    return max(low, min(x, high))\n",
            "refactor": "def normalize(s): return s.strip().lower()\ndef key(s): return normalize(s)\n"
                        "def label(s): return '[' + normalize(s) + ']'\n",
            "debug": "def totals(values, history=None): return sum(values) + sum(history or [])\n",
            "analysis": "7\n",
            "feature": "def unique(values):\n    out = []\n    for value in values:\n"
                       "        if value not in out: out.append(value)\n    return out\n",
            "noise": "def price(x): return x * 1.1\n",
            "distributed": "FACTOR = 100\n",
            "missing": "from codec import encode\ndef pack(x): return encode(x, 'ID')\n",
        }
        for name, case in CASES.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as temp:
                work = Path(temp) / "work"
                prepare(case, work)
                for target in case.targets:
                    text = (Path(__file__).parents[1] / "scripts" / target).read_text() if name == "decimal" else repairs[name]
                    (work / target).write_text(text)
                self.assertTrue(verify(case, work))
                (work / "extra").write_text("unexpected")
                self.assertFalse(verify(case, work))

    def test_negative_controls_and_prompt(self):
        case = CASES["missing"]
        args = [Path("out"), "model", 10000]
        focused = command(case, "C", *args)
        adaptive = command(case, "D", *args)
        self.assertNotIn("codec.py", focused)
        self.assertIn("--write", adaptive)
        self.assertNotIn("--write", focused)
        self.assertEqual(focused[-1], adaptive[-1])
