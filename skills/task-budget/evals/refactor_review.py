"""Offline review for refactor-v2 only. Never change the submitted workspace."""
import ast
import hashlib
import importlib.util
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from bench import RUN_CASES, prepare, verify


CASE = RUN_CASES["refactor-v2"]
BEHAVIOR = """import sys
sys.path.insert(0, ".")
import app
original = {}
exec(sys.argv[1], original)
for value in ("", " Hi ", "ß", "\\tOK", "  A  ", "ÇÉ", "  "):
    for name in ("key", "label"):
        assert getattr(app, name)(value) == original[name](value)
"""


def regular(path):
    info = path.lstat()
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= 100000


def scope(work, *, observed_test=False):
    """Return the reviewed runtime evidence, or reject any unexplained change."""
    app = work / "app.py"
    check = work / "check.py"
    cache = work / "__pycache__"
    if work.is_symlink() or not work.is_dir():
        raise ValueError("Invalid workspace")
    names = {path.name for path in work.iterdir()}
    if names not in ({"app.py", "check.py"}, {"app.py", "check.py", "__pycache__"}):
        raise ValueError("Unexpected workspace entries")
    if not regular(app) or not regular(check) or check.read_bytes() != CASE.public.encode():
        raise ValueError("Invalid target or changed public check")
    if not cache.exists() and not cache.is_symlink():
        return None
    expected = Path(importlib.util.cache_from_source(str(app), optimization=""))
    if (not observed_test or sys.implementation.name != "cpython" or sys.pycache_prefix
            or cache.is_symlink() or not cache.is_dir() or expected.parent != cache
            or set(cache.iterdir()) != {expected} or not regular(expected)):
        raise ValueError("Unexplained cache entry")
    # Recompile without importing the submission or loading any supplied bytecode.
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "app.py"
        source.write_bytes(app.read_bytes())
        timestamp = app.stat().st_mtime_ns
        os.utime(source, ns=(timestamp, timestamp))
        # On CPython 3.10, prior imports can change marshal reference sharing.
        # Compile in a fresh interpreter, without importing the submitted module.
        reference = Path(tmp) / "reference.pyc"
        subprocess.run([sys.executable, "-I", "-B", "-c",
                        "import py_compile, sys; "
                        "py_compile.compile(sys.argv[1], cfile=sys.argv[2], dfile=sys.argv[3], "
                        "optimize=0, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP, "
                        "doraise=True)", str(source), str(reference), str(app.resolve())],
                       cwd=tmp, check=True, timeout=10)
        actual = expected.read_bytes()
        if actual != reference.read_bytes():
            raise ValueError("Bytecode does not match the reviewed source")
    return {"path": str(expected.relative_to(work)), "sha256": hashlib.sha256(actual).hexdigest()}


def structure(source):
    """Report use of one shared helper separately from the required identifier."""
    tree = ast.parse(source)
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    helpers = []
    for name in ("key", "label"):
        if name not in functions:
            break
        calls = [node.func for node in ast.walk(functions[name]) if isinstance(node, ast.Call)]
        if len(calls) != 1 or not isinstance(calls[0], ast.Name):
            break
        helpers.append(calls[0].id)
    shared = (len(helpers) == 2 and helpers[0] == helpers[1]
              and helpers[0] in functions.keys() - {"key", "label"})
    return {"shared_helper": shared, "exact_name": shared and helpers[0] == "normalize"}


def verify_reviewed(work, *, observed_test=False):
    """Only after human review. Keep the original oracle strict on a fresh copy."""
    artifact = scope(work, observed_test=observed_test)
    source = (work / "app.py").read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        clean = Path(tmp) / "work"
        prepare(CASE, clean)
        (clean / "app.py").write_bytes(source)
        public = subprocess.run([sys.executable, "-I", "-B", "-c",
                                 "import sys; sys.path.insert(0, '.'); import check"],
                                cwd=clean, timeout=10, capture_output=True)
        behavior = subprocess.run([sys.executable, "-I", "-B", "-c", BEHAVIOR, CASE.files["app.py"]],
                                  cwd=clean, timeout=10, capture_output=True)
        return {"runtime_artifact": artifact, **structure(source), "public": public.returncode == 0,
                "behavior_sample": behavior.returncode == 0, "oracle": verify(CASE, clean)}
