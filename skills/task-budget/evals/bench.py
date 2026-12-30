"""One frozen benchmark run at a time. Default action prints an offline schedule."""
import argparse
import hashlib
import json
import platform
import random
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from corpus import CASES

ROOT = Path(__file__).resolve().parents[1]

# Keep the historical case and the randomized corpus intact.
RUN_CASES = {
    **CASES,
    "refactor-v2": replace(
        CASES["refactor"],
        prompt="Extract a shared normalize helper in app.py and preserve public behavior. "
               "The helper must be named exactly normalize. Run check.py and summarize briefly.",
    ),
}


def schedule(repeats, seed):
    rng = random.Random(seed)
    for repeat in range(1, repeats + 1):
        for name in CASES:
            arms = list("ABCD")
            rng.shuffle(arms)
            for arm in arms:
                yield {"case": name, "arm": arm, "repeat": repeat}


def inputs(case):
    return {**case.files, **({"check.py": case.public} if case.public else {})}


def prepare(case, work):
    work.mkdir()
    for name, text in inputs(case).items():
        (work / name).write_bytes(text.encode())


def command(case, arm, folder, model, tokens):
    prompt = case.prompt
    if arm == "B":
        prompt += "\n\n" + (ROOT / "SKILL.md").read_text(encoding="utf-8")
    cmd = [sys.executable, "-B", str(ROOT / "scripts" / "budget.py"), "--model", model, "--effort", "low",
           "--percent", "5", "--max-seconds", "120", "--max-tokens", str(tokens),
           "--metrics", str(folder / "metrics.json"), "--checkpoint", str(folder / "resume.md")]
    if arm == "D":
        cmd.extend(["--adaptive", case.scope])
    if arm in "AB" or (arm == "D" and case.scope == "workspace"):
        cmd.append("--write")
    else:
        for name in case.targets:
            cmd.extend(["--edit-file", name])
        for name in case.files:
            if name not in case.targets and name not in case.hidden:
                cmd.extend(["--reference", name])
        if case.public:
            cmd.extend(["--test-file", "check.py", "--max-test-runs", "2"])
    return [*cmd, prompt]


def hash_text(text):
    return hashlib.sha256(text.encode()).hexdigest()


def verify(case, work):
    """Run only after manually reviewing generated files. The oracle is outside the task."""
    expected = inputs(case)
    if {p.name for p in work.iterdir()} != set(expected):
        return False
    with tempfile.TemporaryDirectory() as temp:
        clean = Path(temp)
        for name, original in expected.items():
            source = work / name
            if source.is_symlink() or not source.is_file() or source.stat().st_size > 100000:
                return False
            content = source.read_bytes()
            if name not in case.targets and content != original.encode():
                return False
            (clean / name).write_bytes(content)
        try:
            return subprocess.call([sys.executable, "-I", "-B", "-c",
                                    "import sys; sys.path.insert(0, '.')\n" + case.oracle],
                                   cwd=clean, timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
        except subprocess.TimeoutExpired:
            return False


def execute(args):
    folder = args.folder.resolve()
    folder.mkdir(mode=0o700)
    work = folder / "work"
    case = RUN_CASES[args.case]
    prepare(case, work)
    cmd = command(case, args.arm, folder, args.model, args.max_tokens)
    if args.read_reserve:
        cmd[-1:-1] = ["--read-reserve", str(args.read_reserve)]
    meta = {"case": args.case, "arm": args.arm, "repeat": args.repeat, "order": args.order,
            "model_requested": args.model, "cli": subprocess.check_output(["codex", "--version"], text=True).strip(),
            "os": platform.system(), "python": platform.python_version(),
            "concurrent": args.concurrent, "prompt_sha256": hash_text(cmd[-1]),
            "input_sha256": {name: hash_text(text) for name, text in inputs(case).items()},
            "oracle_sha256": hash_text(case.oracle), "tool_scope": case.scope if args.arm == "D" else
            "workspace" if args.arm in "AB" else "files", "max_tokens": args.max_tokens,
            "controller_sha256": {p.name: hash_text(p.read_text(encoding="utf-8"))
                                  for p in sorted((ROOT / "scripts").glob("*.py"))}}
    path = folder / "run.json"
    path.write_text(json.dumps(meta, indent=2))
    started = time.monotonic()
    try:
        meta["exit_code"] = subprocess.call(cmd, cwd=work)
    finally:
        meta["elapsed_ms"] = round((time.monotonic() - started) * 1000)
        path.write_text(json.dumps(meta, indent=2))
    return meta["exit_code"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--live", action="store_true", help="Consume real Codex quota for ONE run")
    parser.add_argument("--verify-reviewed", action="store_true", help="Execute reviewed code offline")
    parser.add_argument("--case", choices=RUN_CASES)
    parser.add_argument("--arm", choices=list("ABCD"))
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--model")
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--read-reserve", type=int)
    parser.add_argument("--order", type=int)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--concurrent", choices=["yes", "no", "unknown"], default="unknown")
    args = parser.parse_args()
    if args.live and args.verify_reviewed:
        parser.error("Choose one operation")
    if args.verify_reviewed:
        if not args.folder:
            parser.error("Specify --folder")
        path = args.folder / "run.json"
        meta = json.loads(path.read_text())
        if "verified" in meta:
            parser.error("Verification already recorded")
        case = RUN_CASES[meta["case"]]
        if meta["oracle_sha256"] != hash_text(case.oracle):
            parser.error("Oracle changed")
        meta["verified"] = verify(case, args.folder / "work")
        print("Independent verification", "PASS" if meta["verified"] else "FAIL")
        path.write_text(json.dumps(meta, indent=2))
        return 0 if meta["verified"] else 1
    if args.live:
        if not all((args.case, args.arm, args.folder, args.model, args.max_tokens, args.order)):
            parser.error("Specify case, arm, folder, model, max tokens and order")
        if min(args.repeat, args.order, args.max_tokens) <= 0:
            parser.error("Positive repetition, order and token threshold required")
        if args.read_reserve is not None and (args.read_reserve <= 0 or args.arm != "C"):
            parser.error("--read-reserve requires a positive value and arm C")
        return execute(args)
    if args.repeats <= 0:
        parser.error("Use positive repetitions")
    print(json.dumps(list(schedule(args.repeats, args.seed)), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
