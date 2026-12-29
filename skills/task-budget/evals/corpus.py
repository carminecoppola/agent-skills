"""Original frozen cases. Public checks are visible, independent checks stay outside the workspace."""
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Case:
    prompt: str
    files: dict
    targets: tuple
    public: str
    oracle: str
    scope: str = "files"
    hidden: tuple = ()


def decimal_case():
    folder = Path(__file__).with_name("fixtures") / "decimal"
    files = {name: (folder / name).read_text(encoding="utf-8") for name in ("policy.py", "summary.py")}
    from paired import PROMPT
    return Case(PROMPT, files, tuple(files), (folder / "check.py").read_text(encoding="utf-8"),
                """from policy import percent
from summary import number
from decimal import Decimal
for value in ('0', '12.30', '99.9999999999999999999999999999999', '-0.00'):
    assert percent(number(Decimal(value)) + '%') == Decimal(value)
assert number(Decimal('-0')) == '0'
for bad in ('abc', '2%%', '1.2,0', 'NaN', '101', '-0.1'):
    try:
        percent(bad)
    except ValueError:
        continue
    raise AssertionError(bad)
""")


def task(prompt, code, check, oracle, **kwargs):
    return Case(prompt + " Run check.py and summarize briefly.", {"app.py": code}, ("app.py",),
                "from app import *\n" + check, "from app import *\n" + oracle, **kwargs)


CASES = {
    "single": task("Fix clamp in app.py to include both endpoints.",
                   "def clamp(x, low, high):\n    return max(low, min(x, high - 1))\n",
                   "assert clamp(3, 0, 3) == 3\n",
                   "assert [clamp(x,-2,2) for x in range(-4,5)] == [-2,-2,-2,-1,0,1,2,2,2]\n"),
    "decimal": decimal_case(),
    "refactor": task("Extract a shared normalize helper in app.py and preserve public behavior.",
                     "def key(s):\n    return s.strip().lower()\n\ndef label(s):\n    return '[' + s.strip().lower() + ']'\n",
                     "assert label(' A ') == '[a]'\n",
                     "for s in ('', ' Hi ', 'ß', '\\tOK'):\n    assert key(s) == normalize(s) == s.strip().lower()\n    assert label(s) == '[' + key(s) + ']'\n"),
    "debug": task("Diagnose the failing assertion and repair the accumulator in app.py.",
                  "def totals(values, history=[]):\n    history.extend(values)\n    return sum(history)\n",
                  "assert totals([1]) == totals([1]) == 1\n",
                  "assert totals([2,-1]) == 1\nassert totals([]) == 0\nassert totals([3], [4]) == 7\n"),
    "analysis": Case("In answer.txt write only the integer returned by value(3).",
                     {"app.py": "def value(x):\n    return x * x - 2\n", "answer.txt": "unknown\n"},
                     ("answer.txt",), "", "assert open('answer.txt').read().strip() == '7'\n"),
    "feature": task("Implement stable deduplication in app.py, including unhashable elements.",
                    "def unique(values):\n    return list(values)\n",
                    "assert unique([1,2,1]) == [1,2]\n",
                    "assert unique([[1],[2],[1]]) == [[1],[2]]\nassert unique(iter('aba')) == ['a','b']\nassert unique([]) == []\n"),
    "noise": Case("Fix app.py so the price includes a 10% surcharge. Run check.py.",
                  {"app.py": "def price(x):\n    return x\n", "notes.txt": "unrelated background\n" * 1500},
                  ("app.py",), "from app import price\nassert price(100) == 110\n",
                  "from app import price\nassert abs(price(2) - 2.2) < 1e-8\nassert price(0) == 0\n",
                  hidden=("notes.txt",)),
    "distributed": Case("Fix the conversion pipeline so convert returns centimeters. Run check.py.",
                        {"app.py": "from units import scale\ndef convert(x):\n    return scale(x)\n",
                         "units.py": "from config import FACTOR\ndef scale(x):\n    return FACTOR * x\n",
                         "config.py": "FACTOR = 10\n"},
                        ("config.py",), "from app import convert\nassert convert(1) == 100\n",
                        "from app import convert\nassert convert(-2) == -200\nassert convert(0.5) == 50\n",
                        scope="workspace", hidden=("units.py", "app.py")),
    "missing": Case("Fix app.py to supply the required argument to encode. Run check.py.",
                    {"app.py": "from codec import encode\ndef pack(x):\n    return encode(x)\n",
                     "codec.py": "def encode(x, prefix):\n    return prefix + str(x)\n"},
                    ("app.py",), "from app import pack\nassert pack(1) == 'ID1'\n",
                    "from app import pack\nassert pack(0) == 'ID0'\nassert pack(-7) == 'ID-7'\n",
                    scope="workspace", hidden=("codec.py",)),
}
