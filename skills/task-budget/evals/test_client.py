"""Exercise the CLI and real stdio client against a synthetic Python server."""
import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

import test_budget
import budget


SERVER = """
import json
import sys

def send(**msg):
    print(json.dumps(msg), flush=True)

for raw in sys.stdin:
    msg = json.loads(raw)
    method = msg.get("method")
    if not method:
        continue
    with open("requests.txt", "a") as out:
        print(method, file=out)
    if method == "initialized":
        continue
    if method == "initialize":
        result = {}
    elif method == "thread/start":
        result = dict(thread=dict(id="t", ephemeral=True, environments=[]),
                      isolatedDynamicTools=sys.argv[1] != "legacy", instructionSources=[], model="test")
    elif method == "account/rateLimits/read":
        result = dict(rateLimits=dict(limitId="codex", primary=dict(
            usedPercent=20, windowDurationMins=300, resetsAt=4102444800)))
    elif method == "turn/start":
        if sys.argv[1] == "crash":
            sys.exit(1)
        result = dict(turn=dict(id="u"))
        send(id=msg["id"], result=result)
        if sys.argv[1] == "repair":
            send(method="item/completed", params=dict(threadId="t", turnId="u", item=dict(
                type="agentMessage", id="a", phase="final_answer", text="def add(a,b): return a + b")))
        else:
            send(method="item/tool/call", id=msg["id"], params=dict(
                threadId="t", turnId="u", callId="c", tool="replace_block", arguments=dict(old="old", new="new")))
        send(method="thread/tokenUsage/updated", params=dict(
            threadId="t", turnId="u", tokenUsage=dict(total=dict(inputTokens=8,outputTokens=2,totalTokens=10))))
        send(method="turn/completed", params=dict(threadId="t", turn=dict(id="u", status="completed")))
        continue
    elif method == "turn/interrupt":
        result = {}
    send(id=msg["id"], result=result)
"""


class CLITests(unittest.TestCase):
    def setUp(self):
        fixture = test_budget.FocusedTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.target = fixture.target
        self.args = ["budget.py", "--edit-file", "policy.py", "--metrics", "metrics.json",
                     "--checkpoint", "private.json", "--stage", "bundle.json", "private goal"]

    def session(self, scenario):
        spawn = subprocess.Popen

        def server(cmd, **kwargs):
            self.assertEqual(cmd[0], "codex")
            return spawn([sys.executable, "-B", "-c", SERVER, scenario], **kwargs)

        with patch.object(sys, "argv", self.args), patch("budget.subprocess.Popen", side_effect=server):
            with redirect_stderr(io.StringIO()):
                return budget.main()

    def test_old_server_fails_before_turn(self):
        with self.assertRaises(ValueError):
            self.session("legacy")
        self.assertNotIn("turn/start", Path("requests.txt").read_text())
        self.assertFalse(Path("metrics.json").exists())

    def test_crash_is_not_success(self):
        with self.assertRaises(RuntimeError):
            self.session("crash")
        state = json.loads(Path("private.json").read_text())
        self.assertEqual(state["events"][-1]["kind"], "unconfirmed")
        self.assertIsNone(state["exit_code"])

    def test_end_to_end_and_redaction(self):
        self.assertEqual(self.session("ok"), 0)
        self.assertEqual(self.target.read_bytes(), b"old\r\n")
        self.assertTrue(json.loads(Path("bundle.json").read_text())["ready"])
        trace = Path("metrics.json").read_text()
        self.assertNotIn("policy.py", trace)
        self.assertNotIn("private goal", trace)
        self.assertEqual(json.loads(trace)["events"][-1]["tokens"], 10)

    def test_observed_budget_blocks_apply(self):
        self.args.extend(["--max-tokens", "10"])
        self.assertEqual(self.session("ok"), 2)
        self.assertFalse(json.loads(Path("bundle.json").read_text())["ready"])
        self.assertIn("turn/interrupt", Path("requests.txt").read_text())

    def test_isolated_repair_runs_only_after_budget_check(self):
        self.target.write_text("def add(a,b): return a - b\n")
        self.args = ["budget.py", "--repair-file", "policy.py", "--stage", "bundle.json",
                     "--test-file", "check.py", "--apply-tested", "--max-tokens", "10", "Fix add"]
        with patch("focused.sys.platform", "darwin"), patch.object(Path, "is_file", return_value=True), \
                patch("focused.run_test", return_value=(0, "OK")) as run:
            self.assertEqual(self.session("repair"), 2)
            run.assert_not_called()
            self.assertIn("a - b", self.target.read_text())
            self.args[-2] = "11"
            self.args.extend(["--checkpoint", "private.json", "--metrics", "metrics.json"])
            self.assertEqual(self.session("repair"), 0)
            run.assert_called_once()
            self.assertIn("a + b", self.target.read_text())
            state = json.loads(Path("private.json").read_text())
            self.assertIn("Correzione applicata", state["next_step"])
            self.assertIn("policy.py", state["actions"][0])
            self.assertNotIn("policy.py", Path("metrics.json").read_text())
            self.assertNotIn("Fix add", Path("metrics.json").read_text())
