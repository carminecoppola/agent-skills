"""Two bounded tools for an isolated, single-file editing session."""
from pathlib import Path

from record import save


def tool(name, description, fields):
    return {
        "type": "function", "name": name, "description": description,
        "inputSchema": {"type": "object", "properties": {key: {"type": "string"} for key in fields},
                        "required": fields, "additionalProperties": False},
    }


class Focused:
    def __init__(self, target, references):
        self.target = target
        self.files = [target, *references]
        self.contents = {}
        self.changed = False
        for path in self.files:
            if path.parent != Path(".") or path.is_symlink() or not path.is_file():
                raise ValueError("Use regular files in the current directory")
            if path.name in self.contents or path.stat().st_size > 12000:
                raise ValueError("Use distinct files of at most 12 KB")
            self.contents[path.name] = path.read_bytes().decode("utf-8")
        if sum(len(text) for text in self.contents.values()) > 12000:
            raise ValueError("Combined context exceeds 12,000 characters")

    def settings(self):
        return {
            "isolatedDynamicTools": True, "dynamicTools": [
                tool("read_files", "Read the authorized files together.", []),
                tool("replace_block", f"Replace one exact, unique block in {self.target.name}.", ["old", "new"]),
            ], "environments": [],
            "baseInstructions": "Make the smallest requested edit. Read the files once, then replace one block.",
            "developerInstructions": "Use only these tools. Tests run separately after review. Summarize briefly.",
        }

    def run(self, name, args):
        if name == "read_files" and args == {}:
            return "\n".join(f"--- {key}\n{text}" for key, text in self.contents.items())
        if name != "replace_block" or set(args) != {"old", "new"}:
            raise ValueError("Unsupported operation")
        old, new = args["old"], args["new"]
        if not isinstance(old, str) or not isinstance(new, str) or not old or old == new:
            raise ValueError("Expected distinct text blocks")
        original = self.contents[self.target.name]
        if self.changed or original.find(old) != original.rfind(old) or old not in original:
            raise ValueError("Expected one unique match and one edit")
        if self.target.is_symlink() or self.target.read_bytes().decode("utf-8") != original:
            raise ValueError("File changed since startup")
        updated = original.replace(old, new, 1)
        if len(updated.encode()) > 12000:
            raise ValueError("Result exceeds 12 KB")
        save(self.target, updated, mode=self.target.stat().st_mode & 0o777)
        self.contents[self.target.name] = updated
        self.changed = True
        return "Edit applied."
