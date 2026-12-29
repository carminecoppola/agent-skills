"""Compare workspace and focused edits on the same frozen decimal-format bug."""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "evals" / "fixtures" / "decimal"
FILES = ("policy.py", "summary.py")
PROMPT = ("Fix the percentage round-trip bug in policy.py and summary.py only. Accept decimal commas "
          "and one optional trailing percent sign. Preserve exact precision and display negative zero "
          "as zero. Use check.py as the specification. Run the tests after editing and report the result briefly.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("mode", choices=["workspace", "focused", "verify"])
    args = parser.parse_args()
    folder = args.output.resolve()
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        shutil.copyfile(FIXTURE / "check.py", work / "check.py")
        if args.mode == "verify":
            for name in FILES:
                shutil.copyfile(folder / name, work / name)
            code = subprocess.call([sys.executable, "-B", "check.py"], cwd=work, timeout=10)
            trace = folder / "metrics.json"
            data = json.loads(trace.read_text())
            data["verified"] = code == 0
            trace.write_text(json.dumps(data, indent=2) + "\n")
            return code
        folder.mkdir(mode=0o700)
        for name in FILES:
            shutil.copyfile(FIXTURE / name, work / name)
        mode = ["--write"] if args.mode == "workspace" else [
            "--edit-file", "policy.py", "--edit-file", "summary.py", "--test-file", "check.py"]
        command = [sys.executable, "-B", str(ROOT / "scripts" / "budget.py"),
                   "--percent", "5", "--metrics", str(folder / "metrics.json"),
                   "--checkpoint", str(folder / "resume.md"), *mode, PROMPT]
        code = subprocess.call(command, cwd=work)
        for name in FILES:
            shutil.copyfile(work / name, folder / name)
        return code


if __name__ == "__main__":
    sys.exit(main())
