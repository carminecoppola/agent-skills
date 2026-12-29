"""Warm local preflight measurements. No Codex process or network."""
import os
import sys
from argparse import Namespace
from pathlib import Path
from statistics import median
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from budget import preflight


def main():
    original = Path.cwd()
    try:
        os.chdir(HERE / "fixtures" / "decimal")
        with patch("budget.report"):
            for scope in ("text", "files", "workspace"):
                args = Namespace(adaptive=scope, write=False, isolated=False, reference=[],
                                 edit_file=None, test_file=None, stage=None, max_test_runs=None)
                if scope == "files":
                    args.edit_file = [Path("policy.py"), Path("summary.py")]
                    args.reference = [Path("check.py")]
                times = sorted(preflight(Namespace(**vars(args)))[2] for _ in range(1000))
                print(scope, "median ns", median(times), "p95 ns", times[949])
    finally:
        os.chdir(original)


if __name__ == "__main__":
    main()
