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
