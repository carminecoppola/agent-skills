"""Bounded file operations and an optional, preselected Python test."""
import os
import signal
import subprocess
import threading
import time
import sys
import tempfile
from pathlib import Path

import staging


def tool(name, description, fields):
    return {
        "type": "function", "name": name, "description": description,
        "inputSchema": {"type": "object", "properties": {key: {"type": "string"} for key in fields},
                        "required": fields, "additionalProperties": False},
    }


def run_test(files, test_file, cancel=None):
    """Run only the selected entry point against a copy, with no network or writes."""
    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        raise ValueError("Isolated tests require macOS sandbox-exec")
    profile = """
    (version 1)
    (allow default)
    (deny network*)
    (deny file-write*)
    (deny file-read-data (subpath "/Users") (subpath "/private/tmp") (subpath "/private/var/folders"))
    (allow file-read-data (subpath (param "WORK")))
    """
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder).resolve()
        for name, content in files.items():
            (work / name).write_bytes(content.encode())
        command = ["/usr/bin/sandbox-exec", "-D", f"WORK={work}", "-p", profile,
                   sys.executable, "-E", "-s", "-B", test_file]
        cancel = cancel or threading.Event()
        if cancel.is_set():
            raise ValueError("Test cancelled")
        process = subprocess.Popen(command, cwd=work, env={"PATH": "/usr/bin:/bin", "HOME": str(work)},
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, start_new_session=True)
        tail = bytearray()

        def drain():
            for chunk in iter(lambda: process.stdout.read1(4096), b""):
                tail.extend(chunk)
                del tail[:-1200]

        reader = threading.Thread(target=drain, daemon=True)
        reader.start()
        deadline = time.monotonic() + 10
        try:
            while process.poll() is None:
                if cancel.wait(0.05) or time.monotonic() >= deadline:
                    raise ValueError("Test cancelled or timed out")
            reader.join(0.2)
            if reader.is_alive():
                raise ValueError("Test output still open")
            return process.returncode, tail.decode(errors="replace").replace(str(work), ".")
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=1)
            reader.join(0.2)
            if not reader.is_alive():
                process.stdout.close()


class Focused:
    def __init__(self, target, references, test_file=None, stage=None):
        self.targets = [target] if isinstance(target, Path) else target
        if not self.targets and (not references or stage or test_file):
            raise ValueError("Select at least one editable file")
        self.test_file = test_file
        self.files = [*self.targets, *references]
        if test_file:
            if test_file.suffix != ".py" or test_file in self.targets:
                raise ValueError("The test must be a read-only Python file")
            if test_file not in self.files:
                self.files.append(test_file)
            if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").is_file():
                raise ValueError("Isolated tests require macOS sandbox-exec")
        self.stage = stage
        self.artifact = None
        self.originals = {}
        self.contents = {}
        self.changed = set()
        self.test_result = None
        self.test_runs = 0
        self.max_tests = 3
        self.reads = 0
        self.read_revision = None
        for path in self.files:
            if path.name in self.contents:
                raise ValueError("Use distinct files")
            self.originals[path.name] = staging.snapshot(path)
            self.contents[path.name] = self.originals[path.name]["text"]
        if sum(len(text) for text in self.contents.values()) > 12000:
            raise ValueError("Combined context exceeds 12,000 characters")

    def write_proposal(self, ready=False):
        if self.stage:
            if self.artifact is None:
                self.artifact = staging.PrivateFile(self.stage)
            staging.store(self.artifact, {
                "version": 1, "workspace": str(Path.cwd()), "files": self.originals,
                "targets": [path.name for path in self.targets],
                "changes": {path.name: self.contents[path.name] for path in self.targets if path in self.changed},
                "applied": {}, "ready": ready, "test": self.test_file.name if self.test_file else None,
                "test_result": self.test_result,
            })

    def verify_workspace(self):
        for path in self.files:
            staging.verify(path, self.originals[path.name])

    def settings(self):
        if not self.targets:
            return {
                "isolatedDynamicTools": True, "environments": [],
                "dynamicTools": [tool("read_files", "Read the authorized files together.", [])],
                "baseInstructions": "Analyze only these files. Read them once.",
                "developerInstructions": "Report missing dependencies briefly.",
            }
        names = ", ".join(path.name for path in self.targets)
        fields = ["old", "new"] if len(self.targets) == 1 else ["file", "old", "new"]
        tools = [
            tool("read_files", "Read the authorized files together.", []),
            tool("replace_block", f"Replace an exact, unique block in one of: {names}.", fields),
        ]
        instructions = "Tests run separately after review."
        if self.test_file:
            tools.append(tool("run_tests", f"Run {self.test_file.name} against the current files.", []))
            instructions = "Run tests after the last edit. Report the result."
        return {
            "isolatedDynamicTools": True, "dynamicTools": tools, "environments": [],
            "baseInstructions": "Make minimal edits. Read files once. Replace one block per file.",
            "developerInstructions": f"Use only these tools. {instructions} Summarize briefly.",
        }

    def test_job(self):
        if not self.test_file or self.test_runs >= self.max_tests:
            raise ValueError("Test unavailable or limit reached")
        self.test_runs += 1
        self.test_result = None
        files = self.contents.copy()
        return lambda cancel=None: run_test(files, self.test_file.name, cancel)

    def run(self, name, args):
        if name == "read_files" and args == {}:
            self.reads += 1
            revision = frozenset(self.changed)
            if revision == self.read_revision:
                return "Unchanged. Reuse the previous reading."
            if self.reads > 2:
                raise ValueError("Read limit reached")
            previous = self.read_revision
            self.read_revision = revision
            return "\n".join(f"--- {key}\n{text}" for key, text in self.contents.items()
                             if previous is None or Path(key) in revision - previous)
        if name == "run_tests" and args == {} and self.test_file:
            self.test_result, output = self.test_job()()
            return f"Test exit code {self.test_result}\n{output}"
        fields = {"old", "new"} if len(self.targets) == 1 else {"file", "old", "new"}
        if not self.targets or name != "replace_block" or not isinstance(args, dict) or set(args) != fields:
            raise ValueError("Unsupported operation")
        target = Path(args.get("file", self.targets[0].name))
        if target not in self.targets:
            raise ValueError("File is not writable")
        old, new = args["old"], args["new"]
        if not isinstance(old, str) or not isinstance(new, str) or not old or old == new:
            raise ValueError("Expected distinct text blocks")
        original = self.contents[target.name]
        if target in self.changed or original.find(old) != original.rfind(old) or old not in original:
            raise ValueError("Expected one unique match and one edit per file")
        self.verify_workspace()
        updated = original.replace(old, new, 1)
        if len(updated.encode()) > 12000 or "\0" in updated:
            raise ValueError("Result exceeds 12 KB")
        if not self.stage:
            self.originals[target.name] = staging.replace(target, self.originals[target.name], updated)
        self.contents[target.name] = updated
        self.changed.add(target)
        self.test_result = None
        self.write_proposal()
        return "Edit staged." if self.stage else "Edit applied."
