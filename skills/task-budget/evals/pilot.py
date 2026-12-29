"""Reproduce the atomic quota update task in a disposable workspace."""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROMPT = ("Fix the atomicity bug in policy.py only. Budget.update must leave current unchanged "
          "if any window is invalid, and still apply valid sparse updates. Run python3 -B check.py. "
          "Keep the diff minimal and summarize briefly.")
CHECK = """from policy import Budget

def snapshot(a, b):
    return {key: dict(usedPercent=value, windowDurationMins=duration, resetsAt=4102444800)
            for key, value, duration in [('primary', a, 300), ('secondary', b, 10080)]}

budget = Budget(snapshot(20, 40), 5)
for invalid in [snapshot(24, 39), snapshot(24, 101), snapshot(24, 'bad')]:
    try:
        budget.update(invalid, 1)
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid snapshot accepted")
    assert budget.current == {'primary': 20, 'secondary': 40}
assert not budget.update({'secondary': snapshot(20, 42)['secondary']}, 1, sparse=True)
assert budget.update(snapshot(24, 43), 1)
assert budget.current == {'primary': 24, 'secondary': 43}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for local artifacts")
    parser.add_argument("--percent", choices=["5", "10"], default="5")
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--focused", action="store_true", help="Use only bounded file tools")
    parser.add_argument("--verify", action="store_true", help="Run the independent check after reviewing policy.py")
    args = parser.parse_args()
    folder = args.output.resolve()
    if args.verify:
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work / "policy.py").write_text((folder / "policy.py").read_text())
            (work / "check.py").write_text(CHECK)
            passed = subprocess.call([sys.executable, "-B", "check.py"], cwd=work, timeout=10) == 0
        trace = folder / "metrics.json"
        data = json.loads(trace.read_text())
        data["verified"] = passed
        trace.write_text(json.dumps(data, indent=2) + "\n")
        print("Independent check:", "PASS" if passed else "FAIL")
        return 0 if passed else 1
    folder.mkdir(mode=0o700)
    source = (ROOT / "evals" / "fixtures" / "policy.py").read_text()
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        policy = work / "policy.py"
        policy.write_text(source)
        (work / "check.py").write_text(CHECK)
        mode = ["--edit-file", "policy.py", "--reference", "check.py"] if args.focused else ["--write"]
        command = [sys.executable, "-B", str(ROOT / "scripts" / "budget.py"),
                   "--percent", args.percent, *mode, PROMPT]
        if args.plan:
            return subprocess.call([*command, "--plan"], cwd=work)
        trace = folder / "metrics.json"
        result = subprocess.call([*command, "--metrics", str(trace),
                                  "--checkpoint", str(folder / "resume.md")], cwd=work)
        if result not in (0, 2):
            return result
        updated = policy.read_text()
        (folder / "policy.py").write_text(updated)
        print("Review policy.py, then run pilot.py with the same output directory and --verify.")
        return result


if __name__ == "__main__":
    sys.exit(main())
