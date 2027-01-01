import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import activation
import launcher


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.output = io.StringIO()
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(redirect_stdout(self.output))
        stack.enter_context(redirect_stderr(self.output))
        self.executable = str(Path.cwd() / "codex")
        self.find = self.mock("shutil.which", return_value=self.executable)
        self.probe = self.mock("subprocess.run")
        self.launch = self.mock("os.execv", return_value=17)
        self.call = self.mock("subprocess.call", return_value=17)

    def mock(self, name, **kwargs):
        manager = patch(name, **kwargs)
        self.addCleanup(manager.stop)
        return manager.start()

    def available(self, version="0.180.0-alpha.5.1", feature="rollout_budget under development true"):
        self.probe.side_effect = [
            subprocess.CompletedProcess([], 0, f"codex-cli {version}\n".encode()),
            subprocess.CompletedProcess([], 0, b"-c, --config <key=value>\n  --no-daemon\n"),
            subprocess.CompletedProcess([], 0, feature.encode()),
        ]

    def test_explicit_percentage_fails_without_cli(self):
        self.assertEqual(activation.main(["codex", "--percent", "5"]), 3)
        self.assertIn("advisory", self.output.getvalue())
        self.find.assert_not_called()
        self.probe.assert_not_called()
        self.launch.assert_not_called()
        self.call.assert_not_called()

    def test_reject_invalid_limits_and_escape_flags(self):
        for value in ("nan", "0", "inf", "1e9", "2%", "-1", "1,5", "9007199254740992"):
            with self.subTest(value=value), self.assertRaises(SystemExit):
                activation.main(["codex", "--budget-units", value])
        for flags in (["--remote", "unix://"], ["--config", "features.rollout_budget=false"],
                      ["--percent", "5"], ["--dangerously-bypass-approvals-and-sandbox"]):
            with self.subTest(flags=flags), self.assertRaises(SystemExit):
                activation.main(["codex", "--budget-units", "30", *flags])
        self.assertEqual(activation.main(["codex"]), 2)
        self.probe.assert_not_called()
        self.launch.assert_not_called()
        self.call.assert_not_called()

    def test_no_launch_on_missing_or_incompatible_runtime(self):
        self.find.return_value = None
        self.assertEqual(activation.main(["codex", "--budget-units", "30"]), 3)
        self.find.return_value = self.executable
        for version, feature in [("0.181.0", "rollout_budget under development true"),
                                 ("0.180.0", "rollout_budget under development false"),
                                 ("0.180.0", "unknown true"),
                                 ("0.180.0", "rollout_budget stable true")]:
            self.available(version, feature)
            self.assertEqual(activation.main(["codex", "--budget-units", "30"]), 3)
        self.probe.side_effect = subprocess.TimeoutExpired("codex", 10)
        self.assertEqual(activation.main(["codex", "--doctor"]), 3)
        self.probe.side_effect = [subprocess.CompletedProcess([], 1, b"", b"private details")]
        self.assertEqual(activation.main(["codex", "--doctor"]), 3)
        self.assertNotIn("private details", self.output.getvalue())
        self.launch.assert_not_called()
        self.call.assert_not_called()

    def test_doctor_only_probes(self):
        self.available("0.180.0")
        self.assertEqual(activation.main(["codex", "--doctor"]), 0)
        self.assertEqual(self.probe.call_count, 3)
        self.launch.assert_not_called()
        self.call.assert_not_called()

    def test_single_tui_and_exit_status(self):
        self.available()
        prompt = "Fix this bug $(echo test)"
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(activation.main(["codex", "--budget-units", "30.5", "-C", directory,
                                              "--model", "example", "--no-alt-screen", prompt]), 17)
            config = launcher.override(30.5)
            self.assertIn("limit_budget=30.5", config)
            self.assertIn("enforce_limit=true", config)
            expected = [self.executable, "--no-daemon", "-c", config, "--cd",
                        str(Path(directory).resolve()), "--model", "example", "--no-alt-screen",
                        "--", prompt]
            self.assertEqual(self.probe.call_args.args[0],
                             [self.executable, "-c", config, "features", "list"])
            if os.name == "nt":
                self.call.assert_called_once_with(expected)
                self.launch.assert_not_called()
            else:
                self.launch.assert_called_once_with(self.executable, expected)
                self.call.assert_not_called()
            self.assertEqual(list(Path(directory).iterdir()), [])
        self.assertNotIn(prompt, self.output.getvalue())

    def test_launch_failure_is_explicit(self):
        self.available()
        self.launch.side_effect = self.call.side_effect = OSError("private details")
        self.assertEqual(activation.main(["codex", "--budget-units", "30"]), 3)
        self.assertNotIn("private details", self.output.getvalue())

    @unittest.skipIf(os.name == "nt", "POSIX executable fixture")
    def test_process_boundary_with_fake_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            fake = path / "codex"
            fake.write_text(
                "#!/bin/sh\n"
                "case \"$1\" in\n"
                "  --version) echo 'codex-cli 0.180.0-alpha.5.1' ;;\n"
                "  --help) echo ' --no-daemon --config ' ;;\n"
                "  -c) echo 'rollout_budget under development true' ;;\n"
                "  --no-daemon) printf '%s\\n' \"$@\" >> calls; exit 29 ;;\n"
                "  *) exit 99 ;;\n"
                "esac\n"
            )
            fake.chmod(0o700)
            env = {"HOME": directory, "CODEX_HOME": directory, "PATH": directory}
            result = subprocess.Popen([sys.executable, "-B", str(SCRIPTS / "task-budget"),
                                       "codex", "--budget-units", "30"], cwd=path, env=env,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            with result:
                result.communicate(timeout=10)
            self.assertEqual(result.returncode, 29)
            self.assertEqual((path / "calls").read_text().splitlines(),
                             ["--no-daemon", "-c", launcher.override(30.0)])
            self.assertEqual({p.name for p in path.iterdir()}, {"codex", "calls"})
