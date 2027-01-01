"""Local mode selection. Only an explicit managed command can start a controller."""
import argparse
import os
from pathlib import Path
import shutil
import sys

from policy import percent
import launcher

SCRIPTS = Path(__file__).resolve().parent


def fraction(value):
    try:
        result = percent(value)
        if result > 0:
            return result
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Use a percentage above 0 and at most 100.")


def status():
    print("Advisory · current chat · guidance only")
    print("Native · one Codex TUI · rollout units · run codex --doctor to check")
    print("Managed Session · separate controller · observed thresholds")
    print("Focused Editing · managed session · named files")
    print("Codex CLI on PATH:", "yes" if shutil.which("codex") else "no")
    print("Quota and current session: unverified")
    return 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["managed"]:
        controller = str(SCRIPTS / "budget.py")
        return os.execv(sys.executable, [sys.executable, "-B", controller, *args[1:]])

    parser = argparse.ArgumentParser(prog="task-budget", allow_abbrev=False)
    commands = parser.add_subparsers(dest="mode")
    commands.add_parser("status", help="Show local prerequisites without contacting Codex")
    commands.add_parser("managed", help="Run the separate v0.2 controller, including Focused Editing")
    native = commands.add_parser("codex", allow_abbrev=False, help="Start a single budgeted Codex TUI")
    launcher.add_arguments(native)
    advisory = commands.add_parser("advisory", allow_abbrev=False, help="Preview a chat budget")
    advisory.add_argument("--percent", required=True, type=fraction)
    options = parser.parse_args(args)
    if options.mode == "codex":
        return launcher.launch(options)
    if options.mode == "advisory":
        print(f"Advisory · {options.percent}% of remaining account quota at task start")
        print("No quota reading, automatic stop or new session. Use $task-budget in your chat.")
        return 0
    return status()


if __name__ == "__main__":
    sys.exit(main())
