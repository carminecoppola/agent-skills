"""Offline tests. All child processes use the local Python interpreter."""
import errno
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from watchdog import Triplet, cleanup, supervise


@unittest.skipUnless(os.name == "posix", "POSIX process groups")
class WatchdogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.block = Triplet(self.root)

    def test_real_layout_and_private_outputs(self):
        self.block.preflight()
        for arm in "NAC":
            with self.subTest(arm=arm):
                folder = self.block.folder(arm)
                code = """from pathlib import Path
import sys
from bench import RUN_CASES, prepare
folder = Path(sys.argv[1])
if sys.argv[2] != "N":
    folder.mkdir()
    prepare(RUN_CASES["refactor-v2"], folder / "work")
    (folder / "run.json").write_text("simulated")
    (folder / "metrics.json").write_text("simulated")
    (folder / "resume.md").write_text("simulated")
assert not sys.stdin.read()
print(Path.cwd())
print("diagnostic", file=sys.stderr)
"""
                cmd = [sys.executable, "-B", "-c", code, str(folder), arm]
                with patch.dict(os.environ, {"PYTHONPATH": str(Path(__file__).resolve().parent)}):
                    result = self.block.run(arm, cmd)
                self.assertEqual(result["exit_code"], 0)
                self.assertFalse(result["cleanup_required"])
                logs = self.block.logs(arm)
                self.assertEqual((logs / "stdout").read_text().strip(), str(self.block.cwd(arm)))
                self.assertEqual((logs / "stderr").read_text().strip(), "diagnostic")
                self.block.check_fixture(folder / "work")
                for path in folder.glob("*.json"):
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(ValueError):
            self.block.run("N", ["unused"])

    def test_old_layout_rejected_without_child(self):
        self.block.preflight()
        with patch("watchdog.subprocess.Popen") as spawn:
            with self.assertRaisesRegex(ValueError, "Keep logs outside"):
                supervise(["unused"], self.root, self.block.logs("A"))
            spawn.assert_not_called()

    def test_preflight_failure_in_last_arm_blocks_first(self):
        with patch("watchdog.os.fsync", side_effect=[None] * 5 + [OSError("disk full")]):
            with self.assertRaises(OSError):
                self.block.preflight()
        with patch("watchdog.subprocess.Popen") as spawn:
            with self.assertRaises(ValueError):
                self.block.run("N", ["unused"])
            spawn.assert_not_called()

    def test_pending_drift_blocks_first_launch(self):
        for fault in ("chmod", "symlink", "collision", "log", "fixture", "hardlink", "hidden"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temp:
                block = Triplet(Path(temp).resolve())
                block.preflight()
                log = block.logs("C") / "stderr"
                if fault == "chmod":
                    block.cwd("A").chmod(0o755)
                elif fault == "symlink":
                    log.unlink()
                    log.symlink_to(block.logs("A") / "stderr")
                elif fault == "collision":
                    block.folder("C").mkdir()
                elif fault == "log":
                    log.write_text("existing")
                elif fault == "fixture":
                    (block.cwd("N") / "check.py").write_text("changed")
                elif fault == "hardlink":
                    os.link(log, block.base / "other")
                else:
                    (block.cwd("A") / ".hidden").touch()
                with patch("watchdog.subprocess.Popen") as spawn:
                    with self.assertRaises(ValueError):
                        block.run("N", ["unused"])
                    spawn.assert_not_called()
                if fault == "log":
                    self.assertEqual(log.read_text(), "existing")

    def test_drift_between_arms_blocks_second(self):
        self.block.preflight()
        self.block.run("N", [sys.executable, "-B", "-c", "pass"])
        (self.root / "AGENTS.md").write_text("unexpected")
        with patch("watchdog.subprocess.Popen") as spawn:
            with self.assertRaises(ValueError):
                self.block.run("A", ["unused"])
            spawn.assert_not_called()

    def test_order_and_failed_exit(self):
        with self.assertRaises(ValueError):
            self.block.run("N", ["unused"])
        self.block.preflight()
        with self.assertRaises(ValueError):
            self.block.run("A", ["unused"])
        result = self.block.run("N", [sys.executable, "-B", "-c", "raise SystemExit(7)"])
        self.assertEqual(result["exit_code"], 7)
        with self.assertRaises(ValueError):
            self.block.run("A", ["unused"])

    def test_uncertain_cleanup_preserves_logs_and_blocks_next_arm(self):
        for number in (errno.EPERM, errno.EIO):
            with self.subTest(errno=number), tempfile.TemporaryDirectory() as temp:
                block = Triplet(Path(temp).resolve())
                block.preflight()
                cmd = [sys.executable, "-B", "-c",
                       "import sys; print('partial'); print('diagnostic', file=sys.stderr)"]
                with patch("watchdog.os.killpg", side_effect=OSError(number, "probe denied")) as kill:
                    with self.assertRaisesRegex(RuntimeError, errno.errorcode[number]):
                        block.run("N", cmd)
                    self.assertEqual(kill.call_count, 1)
                    self.assertEqual(kill.call_args.args[1], 0)
                logs = block.logs("N")
                self.assertEqual((logs / "stdout").read_text(), "partial\n")
                self.assertEqual((logs / "stderr").read_text(), "diagnostic\n")
                self.assertIn(errno.errorcode[number], (logs / "cleanup-error.txt").read_text())
                self.assertFalse(block.ready)
                with patch("watchdog.subprocess.Popen") as spawn:
                    with self.assertRaises(ValueError):
                        block.run("A", ["unused"])
                    spawn.assert_not_called()

    def test_no_signal_after_leader_exit_or_reuse(self):
        proc = Mock(pid=1234, returncode=0)
        with patch("watchdog.os.killpg") as kill:
            with self.assertRaisesRegex(RuntimeError, "still present"):
                cleanup(proc, False)
            kill.assert_called_once_with(proc.pid, 0)
        proc.kill.assert_not_called()

    def test_leader_exits_between_term_and_escalation(self):
        proc = Mock(pid=1234, returncode=None)
        proc.wait.side_effect = [subprocess.TimeoutExpired("child", 1), 0]
        with patch("watchdog.os.waitid", side_effect=[None, object()]), \
                patch("watchdog.os.getpgid", return_value=proc.pid), \
                patch("watchdog.os.killpg", side_effect=[None, ProcessLookupError(errno.ESRCH, "gone")]) as kill:
            self.assertTrue(cleanup(proc, True))
            self.assertEqual(kill.call_args_list, [call(proc.pid, signal.SIGTERM), call(proc.pid, 0)])

    def test_group_disappears_during_signal(self):
        proc = Mock(pid=1234, returncode=None)
        gone = ProcessLookupError(errno.ESRCH, "gone")
        with patch("watchdog.os.waitid", return_value=None), \
                patch("watchdog.os.getpgid", return_value=proc.pid), \
                patch("watchdog.os.killpg", side_effect=[gone, gone]) as kill:
            self.assertTrue(cleanup(proc, True))
            self.assertEqual(kill.call_args_list, [call(proc.pid, signal.SIGTERM), call(proc.pid, 0)])
            proc.wait.assert_called_once_with(timeout=2)

    def test_unverified_owner_blocks_signals(self):
        proc = Mock(pid=1234, returncode=None)
        for error in (ChildProcessError(errno.ECHILD, "reaped"), PermissionError(errno.EPERM, "denied")):
            with self.subTest(errno=error.errno), patch("watchdog.os.waitid", side_effect=error), \
                    patch("watchdog.os.killpg") as kill:
                with self.assertRaises(type(error)):
                    cleanup(proc, True)
                kill.assert_not_called()
        with patch("watchdog.os.waitid", return_value=None), \
                patch("watchdog.os.getpgid", return_value=5678), patch("watchdog.os.killpg") as kill:
            with self.assertRaisesRegex(RuntimeError, "original group"):
                cleanup(proc, True)
            kill.assert_not_called()

    def test_denied_probe_after_term_blocks_next_arm(self):
        self.block.preflight()
        proc = Mock(pid=1234, returncode=None)

        def wait(timeout):
            if proc.wait.call_count == 1:
                raise subprocess.TimeoutExpired("child", timeout)
            proc.returncode = 2
            return 2

        proc.wait.side_effect = wait
        with patch("watchdog.subprocess.Popen", return_value=proc) as spawn, \
                patch("watchdog.os.waitid", return_value=None), \
                patch("watchdog.os.getpgid", return_value=proc.pid), \
                patch("watchdog.os.killpg", side_effect=[None, PermissionError(errno.EPERM, "denied")]) as kill:
            with self.assertRaisesRegex(RuntimeError, "EPERM"):
                self.block.run("N", ["unused"], seconds=1)
            with self.assertRaises(ValueError):
                self.block.run("A", ["unused"])
            self.assertEqual(spawn.call_count, 1)
            self.assertEqual(kill.call_args_list, [call(proc.pid, signal.SIGTERM), call(proc.pid, 0)])
            proc.kill.assert_not_called()
        self.assertIn("EPERM", (self.block.logs("N") / "cleanup-error.txt").read_text())

    def test_denied_term_never_escalates_or_kills_by_pid(self):
        proc = Mock(pid=1234, returncode=None)
        with patch("watchdog.os.waitid", return_value=None), \
                patch("watchdog.os.getpgid", return_value=proc.pid), \
                patch("watchdog.os.killpg", side_effect=PermissionError(errno.EPERM, "denied")) as kill:
            with self.assertRaises(PermissionError):
                cleanup(proc, True)
            kill.assert_called_once_with(proc.pid, signal.SIGTERM)
            proc.kill.assert_not_called()

    def test_timeout_preserves_partial_logs_and_stops_group(self):
        self.block.preflight()
        code = """import signal, subprocess, sys
child = subprocess.Popen([sys.executable, "-B", "-c", "import time; time.sleep(30)"])
def stop(*args):
    raise SystemExit(2)
signal.signal(signal.SIGTERM, stop)
print("partial", flush=True)
print("diagnostic", file=sys.stderr, flush=True)
try:
    child.wait()
finally:
    # Do not re-enter Popen.wait from a signal handler holding its lock.
    child.wait(timeout=2)
"""
        result = self.block.run("N", [sys.executable, "-B", "-c", code], seconds=1)
        self.assertTrue(result["timeout"] and result["cleanup_required"])
        self.assertEqual(result["exit_code"], 2)
        self.assertEqual((self.block.logs("N") / "stdout").read_text(), "partial\n")
        self.assertEqual((self.block.logs("N") / "stderr").read_text(), "diagnostic\n")
        with self.assertRaises(ValueError):
            self.block.run("A", ["unused"])

    def test_escalation_when_child_ignores_term(self):
        self.block.preflight()
        code = "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(30)"
        result = self.block.run("N", [sys.executable, "-B", "-c", code], seconds=1)
        self.assertTrue(result["timeout"])
        self.assertEqual(result["exit_code"], -9)
