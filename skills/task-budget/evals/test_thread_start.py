"""Exercise the CLI boundary without starting a real Codex session."""
import io
import json
import queue
import sys
import unittest
from unittest.mock import Mock, patch

import test_budget
import budget


class ThreadStartTests(unittest.TestCase):
    def test_isolated_modes_reject_unconfirmed_threads_before_quota_or_prompt(self):
        fixture = test_budget.FocusedTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        thread = {"id": "t", "ephemeral": True, "environments": []}
        session = {"model": "test", "thread": thread, "instructionSources": [],
                   "isolatedDynamicTools": True}
        for mode in (["--isolated"], ["--edit-file", "policy.py"]):
            for change in ({"isolatedDynamicTools": None}, {"instructionSources": ["local"]},
                           {"thread": {**thread, "ephemeral": False}},
                           {"thread": {**thread, "environments": [{}]}},
                           {"thread": {**thread, "path": "disk"}}):
                client = Mock()
                client.call.side_effect = [{}, {**session, **change},
                                           {"rateLimits": test_budget.snapshot(20, 40)}]
                with self.subTest(mode=mode, change=change), \
                        patch.object(sys, "argv", ["budget.py", *mode, "private task"]), \
                        patch.object(budget, "Client", return_value=client), \
                        patch.object(budget, "run_session", return_value=(0, "completed", None)) as run:
                    with self.assertRaises(ValueError):
                        budget.main()
                    run.assert_not_called()
                    self.assertEqual(client.call.call_count, 2)
                    client.close.assert_called_once()

    def test_tool_request_id_is_independent_of_turn_start_id(self):
        client = budget.Client.__new__(budget.Client)
        client.process = Mock(stdin=io.StringIO())
        client.messages = queue.Queue()
        client.sequence = 0
        client.focused = Mock()
        client.focused.run.return_value = "authorized"
        request = {"method": "item/tool/call", "id": 1, "params": {
            "threadId": "t", "turnId": "a", "callId": "read", "tool": "read_files", "arguments": {}}}
        for message in (request, {"id": 1, "result": {"turn": {"id": "a"}}}, request,
                        {"method": "turn/completed", "params": {
                            "threadId": "t", "turn": {"id": "a", "status": "completed"}}}):
            client.messages.put(message)
        state = test_budget.Budget(test_budget.snapshot(20, 40), 5)
        status, _ = budget.run_turn(client, "t", state, "review")
        self.assertEqual(status, "completed")
        client.focused.run.assert_called_once_with("read_files", {})
        replies = [json.loads(line) for line in client.process.stdin.getvalue().splitlines()]
        self.assertEqual(replies[1]["error"]["message"], "Inactive turn")
        self.assertTrue(replies[2]["result"]["success"])
