"""One isolated generation, followed by local validation and a staged test."""
import ast
import re
import sys

import staging
from focused import Focused


def functions(text):
    tree = ast.parse(text)
    result = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name in result:
                raise ValueError("Duplicate definitions")
            result[node.name] = node
    return result


def segment(text, node):
    return ast.get_source_segment(text, node)


def signature(node):
    returns = ast.dump(node.returns) if node.returns is not None else None
    return ast.dump(node.args), returns


class Repair(Focused):
    def __init__(self, targets, references, test, stage, task, names=None):
        super().__init__(targets, references, test, stage)
        if not test or not stage or any(path.suffix != ".py" for path in targets):
            raise ValueError("Use Python targets, a trusted test and a new stage file")
        self.selected = {}
        self.imports = {}
        self.answers = []
        requested = set(names or re.findall(r"\b[A-Za-z_]\w*\b", task))
        snippets = []
        for path in targets:
            source = self.contents[path.name]
            definitions = functions(source)
            chosen = [node for name, node in definitions.items() if name in requested]
            if not chosen:
                raise ValueError("Name a function in each target or use --function")
            for node in chosen:
                if not isinstance(node, ast.FunctionDef) or node.decorator_list or node.name in self.selected:
                    raise ValueError("Expected distinct, undecorated top-level functions")
                self.selected[node.name] = (path, node)
            used = {n.id for node in chosen for n in ast.walk(node) if isinstance(n, ast.Name)}
            imports = []
            allowed = set()
            for node in ast.parse(source).body:
                if isinstance(node, ast.Import):
                    allowed.update(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    allowed.add(node.module)
                else:
                    continue
                if any((a.asname or a.name.split(".")[0]) in used for a in node.names):
                    imports.append(segment(source, node))
            self.imports[path] = allowed & sys.stdlib_module_names
            snippets.append("\n".join([path.name, *imports, *(segment(source, n) for n in chosen)]))
        if names and requested != set(self.selected):
            raise ValueError("Unknown function")
        if len(self.selected) > 4:
            raise ValueError("Select at most four functions")
        self.prompt = ("Return only the corrected Python functions, no Markdown or explanation. "
                       "Keep signatures. Put any imports inside functions.\n" + task + "\n" + "\n".join(snippets))
        if len(self.prompt) > 3000:
            raise ValueError("Reduce the task or function selection to 3,000 characters")

    def proposed(self, text):
        if not text or len(text) > 12000:
            raise ValueError("Missing or oversized response")
        nodes = ast.parse(text).body
        if (len(nodes) != len(self.selected) or any(not isinstance(n, ast.FunctionDef) for n in nodes)
                or {n.name for n in nodes} != set(self.selected)):
            raise ValueError("Expected exactly the requested functions")
        updated = self.contents.copy()
        for node in nodes:
            path, original = self.selected[node.name]
            if (node.decorator_list or signature(node) != signature(original)
                    or getattr(node, "type_params", []) or getattr(original, "type_params", [])):
                raise ValueError("Signature or decorator changed")
            allowed = self.imports[path]
            for part in ast.walk(node):
                if isinstance(part, (ast.Global, ast.Nonlocal, ast.ClassDef)):
                    raise ValueError("Unsupported scope change")
                if isinstance(part, ast.Import) and any(a.name not in allowed for a in part.names):
                    raise ValueError("Unsupported import")
                if isinstance(part, ast.ImportFrom) and (part.module not in allowed or part.level
                                                         or any(a.name == "*" for a in part.names)):
                    raise ValueError("Unsupported import")
                if isinstance(part, ast.Name) and (part.id.startswith("__") or part.id in {"eval", "exec", "open", "compile"}):
                    raise ValueError("Unsupported operation")
                if isinstance(part, ast.Attribute) and part.attr.startswith("__"):
                    raise ValueError("Unsupported attribute")
            old = segment(self.contents[path.name], original)
            new = segment(text, node)
            if updated[path.name].count(old) != 1:
                raise ValueError("Ambiguous source")
            updated[path.name] = updated[path.name].replace(old, new, 1)
        for path in self.targets:
            source = updated[path.name]
            if len(source.encode()) > 12000:
                raise ValueError("Result exceeds 12 KB")
            compile(source, path.name, "exec")
        return updated

    def verify_proposal(self, apply_tested, record, guard):
        if len(self.answers) != 1:
            raise ValueError("Expected a single completed answer")
        self.verify_workspace()
        self.contents = self.proposed(self.answers[0])
        self.changed = {p for p in self.targets if self.contents[p.name] != self.originals[p.name]["text"]}
        if not self.changed:
            raise ValueError("No changes proposed")
        self.write_proposal()
        if guard.check():
            return 2, "Test locale saltato · limite osservato"
        if record:
            record.event("test_start")
        self.test_result, output = self.test_job()()
        if record:
            record.event("test", exit_code=self.test_result)
        self.verify_workspace()
        ready = self.test_result == 0 and not guard.check()
        self.write_proposal(ready=ready)
        if ready and guard.check():
            self.write_proposal(ready=False)
            ready = False
        if ready and apply_tested:
            self.artifact.verify()
            staging.apply(self.stage)
        if record:
            record.event("proposal", ready=ready, applied=ready and apply_tested)
            record.item({"type": "fileChange", "id": "local-repair",
                         "status": "completed" if ready and apply_tested else "staged",
                         "changes": [{"path": str(path)} for path in self.targets if path in self.changed]})
        return (0 if ready else 2), output
