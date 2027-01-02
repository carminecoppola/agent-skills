"""Launch one official Codex TUI using its session-scoped rollout budget."""
import argparse
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

# The pre-release was tested at source level. The stable tag has the same
# accounting and work gate. Recheck those semantics before adding versions.
VERSIONS = {"0.180.0-alpha.5.1", "0.180.0"}
BLOCKED = 3


def units(text):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", text):
        raise argparse.ArgumentTypeError("Use a positive number of native budget units.")
    value = float(text)
    if not math.isfinite(value) or value <= 0 or value >= 2**53:
        raise argparse.ArgumentTypeError("Budget units must be finite, positive and below 2^53.")
    return value


def override(limit):
    return (
        "features.rollout_budget={enabled=true,enforce_limit=true,"
        f"limit_budget={limit!r},reminder_at_context_start=false,"
        "reminder_at_remaining_tokens=[],prefill_token_weight=1.0,sampling_token_weight=1.0}"
    )


def probe(executable, cwd, *args):
    try:
        result = subprocess.run(
            [executable, *args], cwd=cwd, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=10, check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError(f"CLI probe failed ({type(error).__name__})") from None
    if result.returncode:
        raise RuntimeError(f"CLI probe returned exit code {result.returncode}")
    return result.stdout.decode("utf-8", errors="replace")


def preflight(executable, cwd, config):
    version = probe(executable, cwd, "--version").strip().split()
    if len(version) != 2 or version[0] != "codex-cli" or not re.fullmatch(r"[a-zA-Z0-9.\-]{1,48}", version[1]):
        raise RuntimeError("unrecognized Codex CLI version")
    if version[1] not in VERSIONS:
        raise RuntimeError(f"unreviewed Codex CLI {version[1]}")
    help_text = probe(executable, cwd, "--help")
    if not all(re.search(rf"(?<!\S){flag}(?=\s|$)", help_text)
               for flag in ("--no-daemon", "--config")):
        raise RuntimeError("missing embedded TUI or configuration support")
    features = probe(executable, cwd, "-c", config, "features", "list")
    rows = [row for row in map(str.split, features.splitlines()) if row[:1] == ["rollout_budget"]]
    if len(rows) != 1 or rows[0][1:] != ["under", "development", "true"]:
        raise RuntimeError("rollout_budget unavailable, disabled or changed")
    return version[1]


def add_arguments(parser):
    budget = parser.add_mutually_exclusive_group()
    budget.add_argument("--budget-units", type=units, help="Positive native rollout budget")
    budget.add_argument("--percent", help="Unsupported for native enforcement")
    parser.add_argument("--doctor", action="store_true", help="Probe capabilities without a TUI")
    parser.add_argument("-C", "--cd", type=Path, help="Project directory")
    parser.add_argument("-m", "--model", help="Model for this invocation")
    parser.add_argument("--no-alt-screen", action="store_true")
    parser.add_argument("prompt", nargs="?", help="Optional initial prompt")


def launch(options):
    if options.percent is not None:
        print("Native mode unavailable for account percentages. Use task-budget advisory "
              "for guidance or select an explicit --budget-units limit.", file=sys.stderr)
        return BLOCKED
    if options.budget_units is None and not options.doctor:
        print("An explicit --budget-units limit is required.", file=sys.stderr)
        return 2
    if options.doctor and options.prompt is not None:
        print("Use --doctor without a prompt.", file=sys.stderr)
        return 2
    if options.model is not None and not options.model.strip():
        print("Empty model name.", file=sys.stderr)
        return 2
    try:
        found = shutil.which("codex")
        if not found:
            raise RuntimeError("Codex CLI not found on PATH")
        executable = os.path.abspath(found)
        cwd = options.cd.resolve(strict=True) if options.cd else Path.cwd()
        if not cwd.is_dir():
            raise RuntimeError("project directory unavailable")
        config = override(options.budget_units if options.budget_units is not None else 30.0)
        version = preflight(executable, cwd, config)
        if options.doctor:
            print(f"Codex {version} · CLI accepted rollout_budget · TUI enforcement unverified")
            return 0
        args = [executable, "--no-daemon", "-c", config]
        if options.cd:
            args.extend(["--cd", str(cwd)])
        if options.model:
            args.extend(["--model", options.model])
        if options.no_alt_screen:
            args.append("--no-alt-screen")
        if options.prompt is not None:
            args.extend(["--", options.prompt])
        print(f"Codex {version} · requesting native enforcement · {options.budget_units!r} units "
              "for this session · overshoot possible", file=sys.stderr, flush=True)
        if os.name == "nt":
            return subprocess.call(args)
        return os.execv(executable, args)
    except (OSError, RuntimeError) as error:
        detail = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        print(f"Native mode unavailable ({detail}). Use task-budget advisory for guidance.",
              file=sys.stderr)
        return BLOCKED
