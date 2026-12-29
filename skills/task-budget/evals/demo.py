"""Offline demonstration of a staged repair, interruption and rollback."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

from test_client import CLITests
import budget


def main():
    demo = CLITests()
    try:
        demo.setUp()
        if demo.session("ok") != 0:
            raise RuntimeError("Synthetic run failed")
        with patch.object(sys, "argv", ["budget.py", "--diff", "bundle.json"]):
            budget.main()
        for action in ("--apply", "--rollback"):
            with patch.object(sys, "argv", ["budget.py", action, "bundle.json"]):
                budget.main()
            print(action, demo.target.read_text().strip())
        print("Synthetic trace", json.loads(Path("metrics.json").read_text())["events"][-1])
    finally:
        demo.doCleanups()
    limited = CLITests()
    try:
        limited.setUp()
        limited.args.extend(["--max-tokens", "10"])
        result = limited.session("ok")
        print("Synthetic threshold", result, "ready", json.loads(Path("bundle.json").read_text())["ready"])
        if result != 2 or json.loads(Path("bundle.json").read_text())["ready"]:
            raise RuntimeError("Unexpected guard outcome")
    finally:
        limited.doCleanups()


if __name__ == "__main__":
    main()
