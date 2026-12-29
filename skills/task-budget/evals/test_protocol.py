"""Synthetic frames only. No account, external server or model required."""
import io
import queue
import unittest
from unittest.mock import Mock

from test_budget import Budget, snapshot
from budget import Client, start_thread, run_turn


def client_with(frames):
    client = Client.__new__(Client)
    client.process = Mock(stdin=io.StringIO(), stdout=io.StringIO(frames))
    client.messages = queue.Queue()
    client.sequence = 0
    client.focused = None
    client.receive()
    return client


class ProtocolTests(unittest.TestCase):
    def test_isolation_requires_all_confirmations(self):
        client = Mock()
        thread = {"ephemeral": True, "environments": [], "path": None}
        session = {"thread": thread, "instructionSources": [], "isolatedDynamicTools": True}
        for tools in ([], [{"name": "read_files"}]):
            settings = {"isolatedDynamicTools": True, "dynamicTools": tools}
            client.call.return_value = session
            self.assertEqual(start_thread(client, settings), session)
            for bad in ({"isolatedDynamicTools": None}, {"instructionSources": ["local"]},
                        {"thread": {**thread, "ephemeral": False}},
                        {"thread": {**thread, "environments": None}},
                        {"thread": {**thread, "environments": [{}]}},
                        {"thread": {**thread, "path": "disk"}}):
                client.call.return_value = {**session, **bad}
                with self.assertRaises(ValueError):
                    start_thread(client, settings)
            client.send.assert_not_called()

    def test_invalid_frame_disconnect_and_rpc_error_are_redacted(self):
        for frame in ("bad", "[]", "", '{"id":1,"error":{"message":"private"}}'):
            with self.assertRaises(RuntimeError) as error:
                client_with(frame).next(0)
            self.assertNotIn("private", str(error.exception))

    def test_server_request_id_collision(self):
        client = client_with('{"method":"item/tool/call","id":1,"params":{}}\n'
                             '{"id":1,"result":{"turn":{"id":"a"}}}\n'
                             '{"method":"turn/completed","params":{"threadId":"t",'
                             '"turn":{"id":"a","status":"completed"}}}\n')
        status, _ = run_turn(client, "t", Budget(snapshot(20, 40), 5), "review")
        self.assertEqual(status, "completed")
        self.assertIn("Inactive turn", client.process.stdin.getvalue())

    def test_quota_interrupt_during_test_discards_late_result(self):
        client = client_with("")
        client.focused = Mock(test_result=None)
        client.focused.test_job.return_value = lambda cancel: (0, "late") if cancel.wait(1) else None
        call = {"method": "item/tool/call", "id": 1, "params": {
            "threadId": "t", "turnId": "a", "callId": "one", "tool": "run_tests", "arguments": {}}}
        client.messages = queue.Queue()
        for message in ({"id": 1, "result": {"turn": {"id": "a"}}}, call,
                        {**call, "id": 2}, {"method": "account/rateLimits/updated",
                                           "params": {"rateLimits": snapshot(24, 40)}},
                        {**call, "id": 3}, {"method": "turn/completed", "params": {
                            "threadId": "t", "turn": {"id": "a", "status": "interrupted"}}}):
            client.messages.put(message)
        status, _ = run_turn(client, "t", Budget(snapshot(20, 40), 5), "review")
        self.assertEqual(status, "interrupted")
        self.assertIsNone(client.focused.test_result)
        client.focused.test_job.assert_called_once()
        sent = client.process.stdin.getvalue()
        self.assertEqual(sent.count("Inactive turn"), 2)
        self.assertNotIn("late", sent)

    def test_repeat_reads_only_return_changed_files(self):
        from test_budget import FocusedTests
        fixture = FocusedTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        tools = fixture.tools
        tools.run("read_files", {})
        tools.run("replace_block", {"old": "old", "new": "new"})
        self.assertEqual(tools.run("read_files", {}), "--- policy.py\nnew\r\n")
        self.assertIn("Unchanged", tools.run("read_files", {}))

    def test_preventive_read_gate(self):
        from guard import Guard
        for reserve, permitted in ((1974, False), (720, False), (719, True)):
            for reversed_order in (True, False):
                with self.subTest(reserve=reserve, reversed_order=reversed_order):
                    client = client_with("")
                    client.focused = Mock()
                    client.focused.run.return_value = "sensitive file data"
                    client.messages = queue.Queue()
                    call = {"method": "item/tool/call", "id": 9, "params": {
                        "threadId": "t", "turnId": "a", "callId": "read", "tool": "read_files", "arguments": {}}}
                    usage = {"method": "thread/tokenUsage/updated", "params": {
                        "threadId": "t", "turnId": "a", "tokenUsage": {
                            "total": {"totalTokens": 281, "inputTokens": 267, "outputTokens": 14}}}}
                    client.messages.put({"id": 1, "result": {"turn": {"id": "a"}}})
                    for event in ([usage, call] if reversed_order else [call, usage]):
                        client.messages.put(event)
                    client.messages.put({"method": "turn/completed", "params": {
                        "threadId": "t", "turn": {"id": "a", "status": "completed" if permitted else "interrupted"}}})
                    budget = Budget(snapshot(20, 40), 5)
                    guard = Guard(budget, max_tokens=1000, read_reserve=reserve)
                    sent_at = []
                    original = client.send

                    def capture(method, params):
                        if method == "turn/interrupt":
                            sent_at.append(guard.tokens)
                        return original(method, params)

                    client.send = capture
                    run_turn(client, "t", budget, "review", guard=guard)
                    sent = client.process.stdin.getvalue()
                    self.assertEqual("sensitive file data" in sent, permitted)
                    self.assertEqual(sent.count("turn/interrupt"), int(not permitted))
                    self.assertEqual(guard.reason, None if permitted else "preventive")
                    if reserve > 1000 and not reversed_order:
                        self.assertEqual(sent_at, [None])
                        client.focused.run.assert_not_called()
