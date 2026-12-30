import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from bench import CASES, RUN_CASES, command, hash_text, inputs, prepare, verify
from refactor_review import scope, verify_reviewed


class RefactorV2(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name).resolve() / "work"
        self.case = RUN_CASES["refactor-v2"]
        prepare(self.case, self.work)
        self.app = self.work / "app.py"
        self.app.write_text("def normalize(s):\n    return s.strip().lower()\n\n"
                            "def key(s):\n    return normalize(s)\n\n"
                            "def label(s):\n    return '[' + normalize(s) + ']'\n")

    def test_revision(self):
        old = CASES["refactor"]
        self.assertEqual(inputs(self.case), inputs(old))
        self.assertEqual(self.case.oracle, old.oracle)
        self.assertEqual(hash_text(self.case.oracle), "f1034b93aa54b3578db1a4ab0f8fd5013c8c4db081045d5764b658e086d1b755")
        self.assertEqual(hash_text(self.case.prompt), "3ab06883a5ffad69d480c64686b008c7a6fe6d690570d4678ef2c99fcb468e11")
        for arm in "AC":
            self.assertEqual(command(self.case, arm, self.work, "model", 70000)[-1], self.case.prompt)

    def test_distinct_verdicts(self):
        for name, old, new, expected in (
            ("correct", "", "", (True, True, True, True, True)),
            ("wrong name", "normalize", "_normalize", (True, True, True, False, False)),
            ("duplicated", "return normalize(s)", "return s.strip().lower()", (True, True, False, False, True)),
            ("wrong behavior", ".lower()", ".upper()", (False, False, True, True, False)),
        ):
            with self.subTest(name=name):
                original = self.app.read_text()
                self.app.write_text(original.replace(old, new))
                result = verify_reviewed(self.work)
                keys = ("public", "behavior_sample", "shared_helper", "exact_name", "oracle")
                self.assertEqual(tuple(result[k] for k in keys), expected)
                self.app.write_text(original)

    def test_no_bytecode(self):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        for arm in "NA":
            with self.subTest(arm=arm):
                subprocess.run([sys.executable, "check.py"], cwd=self.work, env=env, check=True, timeout=10)
                self.assertIsNone(scope(self.work))
        # Focused runs the test with -E -s -B and a minimal environment.
        subprocess.run([sys.executable, "-E", "-s", "-B", "check.py"], cwd=self.work,
                       env={"HOME": str(self.work)}, check=True, timeout=10)
        self.assertIsNone(scope(self.work))

    def test_runtime_evidence(self):
        subprocess.run([sys.executable, "-E", "check.py"], cwd=self.work, check=True, timeout=10)
        cache = next((self.work / "__pycache__").iterdir())
        original = cache.read_bytes()
        with self.assertRaises(ValueError):
            scope(self.work)
        self.assertFalse(verify(self.case, self.work))
        result = verify_reviewed(self.work, observed_test=True)
        self.assertTrue(result["public"])
        self.assertTrue(result["oracle"])
        self.assertEqual(result["runtime_artifact"]["path"], str(cache.relative_to(self.work)))
        self.assertEqual(cache.read_bytes(), original)
        cache.write_bytes(original + b"unexpected")
        with self.assertRaises(ValueError):
            scope(self.work, observed_test=True)
        cache.write_bytes(original)
        (cache.parent / "hidden.py").write_text("pass")
        with self.assertRaises(ValueError):
            scope(self.work, observed_test=True)

    def test_scope_violations(self):
        for filename in ("extra.py", ".hidden", "app.pyc"):
            extra = self.work / filename
            extra.write_text("pass")
            with self.assertRaises(ValueError):
                scope(self.work, observed_test=True)
            extra.unlink()
        (self.work / "check.py").write_text("pass")
        with self.assertRaises(ValueError):
            scope(self.work, observed_test=True)

    def test_linked_target(self):
        other = self.work.parent / "outside.py"
        self.app.rename(other)
        os.link(other, self.app)
        with self.assertRaises(ValueError):
            scope(self.work)
        self.app.unlink()
        try:
            self.app.symlink_to(other)
        except OSError as exc:
            self.skipTest(str(exc))
        with self.assertRaises(ValueError):
            scope(self.work)
