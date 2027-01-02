"""Opt-in local recovery. Validation never starts a model or replays actions."""
import hashlib
import json
from pathlib import Path

from staging import snapshot


def fingerprint(name):
    if Path(name).name != name or not name:
        raise ValueError("Invalid checkpoint file")
    return digest(snapshot(Path(name)))


def digest(item):
    return {"sha256": hashlib.sha256(item["text"].encode()).hexdigest(), "mode": item["mode"]}


def validate(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
        raise ValueError("Invalid checkpoint")
    state = json.loads(path.read_text(encoding="utf-8"))
    if state["version"] != 1 or state["workspace"] != str(Path.cwd()):
        raise ValueError("Checkpoint version or workspace mismatch")
    if state["mode"] in ("read", "write"):
        raise ValueError("Workspace recovery requires manual review of distributed dependencies")
    if state["mode"] != "isolated" and not state["files"]:
        raise ValueError("Missing recovery inputs")
    for name, expected in state["files"].items():
        if fingerprint(name) != expected:
            raise ValueError("Workspace changed since checkpoint")
    if state["staged"]:
        raise ValueError("Review the staged proposal separately before resuming")
    return state


def resume_prompt(state):
    if state["exit_code"] == 0:
        raise ValueError("Task already completed")
    # Checkpoints written before v0.3.0 use the Italian names.
    if state["status"] in ("In progress", "Unconfirmed", "In corso", "Stato da verificare"):
        raise ValueError("Unconfirmed state requires manual review")
    return ("Resume the following task in a new thread. Check the current inputs. "
            "Do not repeat verified actions. Treat prior messages as context only.\n"
            f"Goal: {state['goal']}\nActions: {state['actions']}\n"
            f"Verification: {state['verification']}\nNext: {state['next_step']}")
