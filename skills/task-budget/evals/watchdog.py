"""POSIX benchmark infrastructure. Preflight starts no processes or model turns."""
import errno
import os
import signal
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from bench import RUN_CASES, inputs, prepare


def private(path, directory=True):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    mode = 0o700 if directory else 0o600
    if (not kind(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != mode or (not directory and info.st_nlink != 1)):
        raise ValueError(f"Unsafe owner, type or permissions: {path.name}")
    if not os.access(path, os.R_OK | os.W_OK | (os.X_OK if directory else 0)):
        raise ValueError(f"Inaccessible path: {path.name}")


def separate(work, logs):
    if work.is_relative_to(logs) or logs.is_relative_to(work):
        raise ValueError("Keep logs outside the fixture and runner cwd")


def present(group):
    try:
        os.killpg(group, 0)
    except OSError as error:
        if error.errno == errno.ESRCH:
            return False
        raise
    return True


def signal_owned_group(proc, sig):
    # This supervisor is the sole waiter. Keep the child waitable until the
    # last signal, so its PID cannot be recycled between validation and killpg.
    if proc.returncode is not None:
        raise RuntimeError("Leader already reaped")
    if os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None:
        return False
    try:
        if os.getpgid(proc.pid) != proc.pid:
            raise RuntimeError("Leader no longer owns the original group")
        os.killpg(proc.pid, sig)
    except OSError as error:
        if error.errno != errno.ESRCH:
            raise
        # The leader can exit between the ownership check and the signal.
        return False
    return True


def cleanup(proc, timed_out):
    if timed_out:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            if not signal_owned_group(proc, sig):
                break
            try:
                proc.wait(timeout=1)
                break
            except subprocess.TimeoutExpired:
                continue
        if proc.returncode is None:
            proc.wait(timeout=2)
    # Once reaped, the numeric PGID is only safe for an observation. A
    # surviving or reused group is ambiguous and must never be signalled.
    if present(proc.pid):
        raise RuntimeError("Process group still present after leader exit")
    return timed_out


def supervise(command, work, logs, seconds=120):
    """Use only the two empty files reserved by preflight. Never truncate a trace."""
    work, logs = Path(work), Path(logs)
    separate(work.resolve(), logs.resolve())
    private(work)
    private(logs)
    if not 0 < seconds <= 120:
        raise ValueError("Invalid deadline")
    if not hasattr(os, "waitid") or signal.getsignal(signal.SIGCHLD) != signal.SIG_DFL:
        raise RuntimeError("Cannot verify exclusive child ownership")
    paths = [logs / name for name in ("stdout", "stderr")]
    for path in paths:
        private(path, False)
        if path.stat().st_size:
            raise ValueError("Existing log")
    flags = os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW
    with os.fdopen(os.open(paths[0], flags), "ab") as out, os.fdopen(os.open(paths[1], flags), "ab") as err:
        for path, stream in zip(paths, (out, err)):
            info = os.fstat(stream.fileno())
            if not os.path.samestat(info, path.lstat()) or info.st_size:
                raise ValueError("Log changed before launch")
        started = time.monotonic()
        proc = subprocess.Popen(command, cwd=work, stdin=subprocess.DEVNULL, stdout=out,
                                stderr=err, start_new_session=True, umask=0o077)
        timed_out = False
        try:
            proc.wait(timeout=max(0, seconds - (time.monotonic() - started)))
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            try:
                remaining = cleanup(proc, timed_out)
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                # Keep the original streams intact. Never fall back to a
                # bare PID after losing ownership or permission evidence.
                reason = errno.errorcode.get(getattr(error, "errno", None), type(error).__name__)
                message = f"Cleanup unconfirmed for group {proc.pid}: {reason}: {error}"
                try:
                    with (logs / "cleanup-error.txt").open("x") as report:
                        os.fchmod(report.fileno(), 0o600)
                        report.write(message + "\n")
                except OSError as log_error:
                    raise RuntimeError(f"{message}; cannot record cleanup: {log_error}") from error
                raise RuntimeError(message) from error
        return {"elapsed_ms": round(1000 * (time.monotonic() - started)),
                "exit_code": proc.returncode, "timeout": timed_out,
                "cleanup_required": remaining}


class Triplet:
    """One fresh, private tree per block. Callers still gate each arm on review."""

    def __init__(self, base):
        if os.name != "posix":
            raise ValueError("POSIX process groups required")
        self.base = Path(base)
        private(self.base)
        if not self.base.is_absolute() or self.base != self.base.resolve() or any(self.base.iterdir()):
            raise ValueError("Expected an empty, canonical private directory")
        self.check_parents()
        self.case = RUN_CASES["refactor-v2"]
        self.started = []
        self.ready = False

    def folder(self, arm):
        return self.base / arm

    def cwd(self, arm):
        return self.folder(arm) / "work" if arm == "N" else self.base / (arm + "-launch")

    def logs(self, arm):
        return self.base / (arm + "-logs")

    def prepare_fixture(self, work):
        prepare(self.case, work)
        work.chmod(0o700)
        for path in work.iterdir():
            path.chmod(0o600)
        self.check_fixture(work)

    def check_fixture(self, work):
        private(work)
        expected = inputs(self.case)
        if {p.name for p in work.iterdir()} != set(expected):
            raise ValueError("Unexpected fixture entries")
        for name, text in expected.items():
            path = work / name
            private(path, False)
            if path.read_bytes() != text.encode():
                raise ValueError("Fixture changed")

    def preflight(self):
        if self.ready or self.started or any(self.base.iterdir()):
            raise ValueError("Preflight requires a fresh block")
        self.check_parents()
        # bench.execute creates the managed output folder itself. Probe the
        # exact path, then release only our own empty directory.
        for arm in "NAC":
            folder, logs = self.folder(arm), self.logs(arm)
            logs.mkdir(mode=0o700)
            for name in ("stdout", "stderr"):
                with (logs / name).open("xb") as stream:
                    os.fchmod(stream.fileno(), 0o600)
                    stream.write(b"probe")
                    stream.flush()
                    os.fsync(stream.fileno())
                    stream.truncate(0)
            folder.mkdir(mode=0o700)
            private(folder)
            if arm == "N":
                self.prepare_fixture(self.cwd(arm))
            else:
                self.cwd(arm).mkdir(mode=0o700)
                with tempfile.TemporaryDirectory(dir=folder) as temp:
                    work = Path(temp) / "work"
                    self.prepare_fixture(work)
                    for name in ("run.json", "metrics.json", "resume.md"):
                        with (Path(temp) / name).open("xb") as stream:
                            stream.write(b"probe")
                folder.rmdir()
        self.check_pending()
        self.ready = True

    def check_parents(self):
        for parent in (self.base, *self.base.parents):
            if any((parent / name).exists() or (parent / name).is_symlink()
                   for name in (".git", ".agents", ".codex", "AGENTS.md", "AGENTS.override.md")):
                raise ValueError("Inherited project configuration")

    def check_pending(self):
        private(self.base)
        self.check_parents()
        for arm in "NAC"[len(self.started):]:
            work, logs = self.cwd(arm), self.logs(arm)
            private(work)
            private(logs)
            separate(work.resolve(), logs.resolve())
            separate(self.folder(arm).resolve(), logs.resolve())
            if {p.name for p in logs.iterdir()} != {"stdout", "stderr"}:
                raise ValueError("Unexpected log entries")
            for name in ("stdout", "stderr"):
                path = logs / name
                private(path, False)
                if path.stat().st_size:
                    raise ValueError("Existing log")
            if arm == "N":
                private(self.folder(arm))
                if set(self.folder(arm).iterdir()) != {work}:
                    raise ValueError("Unexpected input directory")
                self.check_fixture(work)
            elif any(work.iterdir()) or self.folder(arm).exists() or self.folder(arm).is_symlink():
                raise ValueError("Managed output or launch directory occupied")

    def run(self, arm, command, seconds=120):
        if not self.ready or arm != "NAC"[len(self.started):len(self.started) + 1]:
            raise ValueError("Preflight or order violation")
        self.ready = False
        self.check_pending()
        self.started.append(arm)
        result = supervise(command, self.cwd(arm), self.logs(arm), seconds)
        self.ready = (result["exit_code"] == 0 and not result["timeout"]
                      and not result["cleanup_required"] and result["elapsed_ms"] < seconds * 1000)
        return result
