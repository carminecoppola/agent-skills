"""Local recovery notes and an opt-in, content-free measurement trace."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from policy import margin


def save(path, text, mode=0o600, before_replace=None):
    file = tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", newline="", delete=False)
    try:
        with file:
            file.write(text)
        os.chmod(file.name, mode)
        if before_replace:
            before_replace()
        os.replace(file.name, path)
    finally:
        Path(file.name).unlink(missing_ok=True)


class PrivateFile:
    """Track a controller-owned artifact across atomic replacements."""
    def __init__(self, path, *, existing=False):
        self.path = path
        if not existing:
            path.touch(mode=0o600, exist_ok=False)
        self.identity = self.stat()

    def stat(self):
        info = self.path.lstat()
        if self.path.is_symlink() or not self.path.is_file() or info.st_nlink != 1:
            raise ValueError("Invalid private artifact")
        return (info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size)

    def verify(self):
        if self.stat() != self.identity:
            raise ValueError("Private artifact changed externally")

    def write(self, text):
        save(self.path, text, before_replace=self.verify)
        self.identity = self.stat()


class Record:
    def __init__(self, budget, prompts, checkpoint, metrics, model, mode):
        self.budget = budget
        self.prompts = prompts
        self.checkpoint = PrivateFile(checkpoint) if checkpoint else None
        self.metrics = PrivateFile(metrics) if metrics else None
        self.start = time.monotonic()
        self.turn = 0
        self.actions = {}
        self.focused = None
        self.exit_code = None
        self.last = ""
        self.data = {
            "schema": 1, "model": model, "mode": mode, "budget": str(budget.fraction),
            "planned": len(prompts), "events": [],
        }
        self.event("baseline")

    def event(self, kind, **details):
        event = {"ms": round((time.monotonic() - self.start) * 1000),
                 "turn": self.turn, "kind": kind, **details}
        if kind in ("baseline", "quota", "read"):
            event["used"] = {key: str(value) for key, value in self.budget.current.items()}
        self.data["events"].append(event)
        if self.metrics:
            self.metrics.write(json.dumps(self.data, indent=2) + "\n")

    def item(self, item):
        if not self.checkpoint:
            return
        kind = item["type"]
        if kind == "fileChange":
            paths = ", ".join(change["path"] for change in item["changes"])
            self.actions[item["id"]] = f"Edit ({item['status']}) · {paths}"
        elif kind == "commandExecution":
            self.actions[item["id"]] = (
                f"Command ({item['status']}, exit {item.get('exitCode')}) · {item['command']}"
            )
        elif kind == "agentMessage":
            self.last = item["text"]
        else:
            return
        self.note("In progress")

    def note(self, status):
        if not self.checkpoint:
            return
        actions = "\n".join(self.actions.values()) or "No edit or command reported."
        pending = self.prompts[self.turn:] if status in ("completed", "completed_after_request") else self.prompts[self.turn - 1:]
        next_step = pending[0] if pending else "Check the result and the tests before continuing."
        if self.data["mode"] == "repair" and self.exit_code is not None:
            proposal = next((e for e in reversed(self.data["events"]) if e["kind"] == "proposal"), None)
            if self.exit_code:
                next_step = "Check the limit and the local test. Review the proposal, if any, before trying again."
            elif proposal and proposal["applied"]:
                next_step = "Repair applied. Review the diff and run any missing project checks."
            else:
                next_step = "Review the proposal with --diff. Use --apply only after the review."
        quota = "\n".join(f"{label} · {current}% used, threshold {target}%"
                          for label, _, current, target in self.budget.readings())
        if self.checkpoint.path.suffix == ".json":
            from recovery import digest
            tools = self.focused
            files = {name: digest(value) for name, value in tools.originals.items()} if tools else {}
            verification = ("Test not requested" if not tools or not tools.test_file else
                            "Final test missing" if tools.test_result is None else
                            f"Final test · exit {tools.test_result}")
            state = {
                "version": 1, "workspace": str(Path.cwd()), "mode": self.data["mode"],
                "status": status, "exit_code": self.exit_code, "goal": self.prompts[0],
                "actions": list(self.actions.values()), "last_message": self.last,
                "verification": verification, "next_step": next_step, "files": files,
                "staged": bool(tools and tools.stage), "limits": self.data.get("limits"),
                "events": self.data["events"],
            }
            self.checkpoint.write(json.dumps(state, indent=2, ensure_ascii=False) + "\n")
            return
        text = f"""# Task Budget · Recovery note

Status · {status} | Turn {self.turn}/{len(self.prompts)}
{quota}

## Goal
{self.prompts[0]}

## Actions reported by Codex
{actions}

## Last completed message
{self.last or "No completed message."}

## Manual recovery
Check the local changes and command results. Use this note in a new session.
{next_step}
"""
        self.checkpoint.write(text)


def preview(budget, prompts, mode, model, history=None):
    """Conservative scope guidance. Never convert tokens into plan percentages."""
    margins = [margin(target, initial) for _, initial, _, target in budget.readings()]
    tight = min(margins) <= 1
    print(f"Priority · {prompts[0]}", file=sys.stderr)
    if mode == "repair":
        scope = "Selected functions, one isolated turn and one local test on a copy."
    elif mode == "isolated":
        scope = "Analysis of the supplied text. Checking it against the project needs files and tools."
    elif mode == "focused-read":
        scope = "Analysis of the authorized files only, without edits."
    elif mode == "focused-test":
        scope = "One edit per authorized file, with a sandboxed Python test."
    elif mode == "focused":
        scope = "One focused edit per authorized file. Verify and test after the review."
    elif mode == "write":
        scope = "Diagnosis and a focused test. The fix and wider checks depend on the margin."
    else:
        scope = "Read-only diagnosis and checks. Edits need a session with write access."
    print(scope, file=sys.stderr)
    if tight:
        print("Margin of one point or less. A single change can use it up.", file=sys.stderr)
    if len(prompts) > 1:
        print(f"Follow-up messages that depend on the readings in between: {len(prompts)-1}.", file=sys.stderr)
    samples = []
    for path in history or []:
        data = json.loads(path.read_text())
        events = data["events"]
        if data["model"] != model or data["mode"] != mode or data["planned"] != len(prompts):
            continue
        if events[-1]["kind"] == "finish":
            if events[-1]["status"] == "completed" and events[-1]["turn"] == len(prompts) and events[-1].get("tokens") is not None:
                samples.append(events[-1]["tokens"])
    if len(samples) == 1:
        print(f"History · One comparable session used {samples[0]} tokens. "
              "Not enough data for an estimate.", file=sys.stderr)
    elif samples:
        print(f"History · {len(samples)} sessions with the same model, mode and number of turns, "
              f"{min(samples)}–{max(samples)} tokens. Quota use uncertain.", file=sys.stderr)
    else:
        print("No usage estimate · No comparable history.", file=sys.stderr)
