"""Reproduce the two reviewed refactor solutions offline, without account traces."""
import ast
import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from bench import RUN_CASES, inputs, prepare, verify, hash_text
from corpus import CASES
from refactor_review import verify_reviewed


EVIDENCE = Path(__file__).with_name("runs") / "refactor-385ee07"


class RefactorEvidence(unittest.TestCase):
    def test_native_negative_evidence(self):
        # The first run failed scope on its original workspace. This replay
        # checks only the reviewed source patch, with no supplied bytecode.
        for revision, name, digest, exact in (
                ("d279e7a", "refactor", "43bd6e82d487d267a6dce5a3697ab3642eeddebd045843fa5332fe2fb6bb00f5", False),
                ("2d850e5", "refactor-v2", "d6ed1d067ddadc9bc73c3fe1090d88b3ca801f22987a25a51b564d67bcbf18cc", True)):
            with self.subTest(revision=revision), tempfile.TemporaryDirectory() as temp:
                case = RUN_CASES[name]
                prompt = ("3ab06883a5ffad69d480c64686b008c7a6fe6d690570d4678ef2c99fcb468e11" if exact
                          else "8162a34f8037563e1c7296c99c3e4c142521566dee1fa034bf3454daff356960")
                self.assertEqual(hash_text(case.prompt), prompt)
                self.assertEqual(hash_text(case.oracle),
                                 "f1034b93aa54b3578db1a4ab0f8fd5013c8c4db081045d5764b658e086d1b755")
                work = Path(temp) / "work"
                prepare(case, work)
                patch = EVIDENCE.parent / ("native-" + revision) / "refactor.patch"
                contents = patch.read_bytes().replace(b"\r\n", b"\n")
                self.assertEqual(hashlib.sha256(contents).hexdigest(), digest)
                subprocess.run(["git", "apply", "--no-index", "-"], input=contents,
                               cwd=work, check=True, timeout=10)
                result = verify_reviewed(work)
                self.assertTrue(result["public"] and result["behavior_sample"] and result["shared_helper"])
                self.assertEqual(result["exact_name"], exact)
                self.assertFalse(result["oracle"])
                # Diagnostic only. Do not substitute this check for the original verdict.
                direct = """import sys
sys.path.insert(0, '.')
import app
for s in ('', ' Hi ', 'ß', '\tOK'):
    assert app.key(s) == app.normalize(s) == s.strip().lower()
    assert app.label(s) == '[' + app.key(s) + ']'
"""
                probe = subprocess.run([sys.executable, "-I", "-B", "-c", direct],
                                       cwd=work, capture_output=True, timeout=10)
                self.assertEqual(probe.returncode == 0, exact)
                if not exact:
                    self.assertIn(b"AttributeError", probe.stderr)

    def test_reviewed_patches(self):
        case = CASES["refactor"]
        self.assertEqual(hash_text(case.prompt), "8162a34f8037563e1c7296c99c3e4c142521566dee1fa034bf3454daff356960")
        self.assertEqual(hash_text(case.oracle), "f1034b93aa54b3578db1a4ab0f8fd5013c8c4db081045d5764b658e086d1b755")
        self.assertEqual({name: hash_text(text) for name, text in inputs(case).items()}, {
            "app.py": "c12be1fc8e3bfd2300ee0d9cbc3eaa195e482ef5f8d425f0d30fdd7fb76b5e01",
            "check.py": "d827ad77f67f6385df6672829f4bcad4ddcaf18d358c1b0868e2fba3ac618e6a",
        })
        patches = {
            "A": "e9bf3dff59c6ed9c24f2e29ebef913fd319397b4878a178205d5c60304a95e75",
            "C": "bef4de48d23e376578dfe1ebe9ccda334931a9e314cc5c01ecf09b2e4fb22950",
        }
        trees = {}
        with tempfile.TemporaryDirectory() as temp:
            for arm, digest in patches.items():
                with self.subTest(arm=arm):
                    work = Path(temp) / arm
                    prepare(case, work)
                    patch = EVIDENCE / arm / "refactor.patch"
                    contents = patch.read_bytes().replace(b"\r\n", b"\n")
                    self.assertEqual(hashlib.sha256(contents).hexdigest(), digest)
                    subprocess.run(["git", "apply", "--no-index", "-"], input=contents,
                                   cwd=work, check=True, timeout=10)
                    self.assertTrue(verify(case, work))
                    subprocess.run([sys.executable, "-I", "-B", "-c",
                                    "import sys; sys.path.insert(0, '.'); import check"],
                                   cwd=work, check=True, timeout=10)
                    tree = ast.parse((work / "app.py").read_text(encoding="utf-8"))
                    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
                    self.assertEqual(set(functions), {"key", "label", "normalize"})
                    for name in ("key", "label"):
                        calls = [node.func for node in ast.walk(functions[name]) if isinstance(node, ast.Call)]
                        self.assertEqual([func.id for func in calls if isinstance(func, ast.Name)], ["normalize"])
                        self.assertFalse(any(isinstance(func, ast.Attribute) and func.attr in ("strip", "lower")
                                             for func in calls))
                    trees[arm] = ast.dump(tree)
        if len(trees) == 2:
            self.assertEqual(trees["A"], trees["C"])
