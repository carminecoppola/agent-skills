"""Private, local proposals. Only explicit apply/rollback touches the workspace."""
import difflib
import json
import os
import stat
from pathlib import Path

from record import PrivateFile, save


def snapshot(path):
    if (path.parent != Path(".") or not path.name or path.is_symlink()
            or not path.is_file() or any(ord(c) < 32 for c in path.name)):
        raise ValueError("Use regular files in the current directory")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as source:
        info = os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_size > 12000 or info.st_mode & 0o7000):
            raise ValueError("Expected a small regular file without links or special permissions")
        content = source.read(12001)
        if len(content) > 12000 or b"\0" in content:
            raise ValueError("Expected small text files")
        return {"text": content.decode("utf-8"), "mode": stat.S_IMODE(info.st_mode),
                "identity": [info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns]}


def verify(path, expected):
    if snapshot(path) != expected:
        raise ValueError("Workspace changed since capture")


def replace(path, expected, text):
    if not isinstance(text, str) or len(text.encode()) > 12000 or "\0" in text:
        raise ValueError("Invalid replacement")
    save(path, text, mode=expected["mode"], before_replace=lambda: verify(path, expected))
    return snapshot(path)


def store(artifact, data):
    artifact.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def load(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
        raise ValueError("Invalid local proposal")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["version"] != 1 or data["workspace"] != str(Path.cwd()):
        raise ValueError("Wrong proposal version or workspace")
    files = data["files"]
    if not files or not data["changes"] or not set(data["changes"]) <= set(data["targets"]) <= set(files):
        raise ValueError("Invalid proposal scope")
    if not set(data["applied"]) <= set(data["changes"]):
        raise ValueError("Invalid applied scope")
    for name in files:
        if Path(name).name != name or Path(name).resolve() == path.resolve():
            raise ValueError("Invalid proposal path")
    return data


def diff(data):
    for name, new in data["changes"].items():
        old = data["files"][name]["text"]
        for line in difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                         "a/" + name, "b/" + name):
            print(line, end="")
            if not line.endswith("\n"):
                print("\n\\ No newline at end of file")


def apply(path, *, rollback=False):
    artifact = PrivateFile(path, existing=True)
    data = load(path)
    artifact.verify()
    if not rollback and (data["ready"] is not True or data["applied"] or
                         (data["test"] and data["test_result"] != 0)):
        raise ValueError("Proposal incomplete, unverified or already applied")
    if rollback and not data["applied"]:
        raise ValueError("No recorded edits to roll back")
    for name, original in data["files"].items():
        verify(Path(name), data["applied"].get(name, original))
    changes = data["changes"]
    if any(not isinstance(value, str) or len(value.encode()) > 12000 or "\0" in value
           for value in changes.values()):
        raise ValueError("Invalid proposal text")
    for name in list(data["applied"] if rollback else changes):
        artifact.verify()
        original = data["files"][name]
        if rollback:
            restored = replace(Path(name), data["applied"][name], original["text"])
            data["files"][name] = restored
            del data["applied"][name]
            data["ready"] = False
        else:
            data["applied"][name] = replace(Path(name), original, changes[name])
        store(artifact, data)
    return data
