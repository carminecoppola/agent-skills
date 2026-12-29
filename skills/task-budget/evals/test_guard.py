import queue
import unittest
from unittest.mock import Mock, patch

from test_budget import Budget, snapshot
from budget import run_turn, run_session, observe_quota
from guard import Guard


def events(*middle):
    client = Mock(focused=None)
    client.send.side_effect = [1, 2]
    client.next.side_effect = [
        {"id": 1, "result": {"turn": {"id": "a"}}}, *middle,
        {"method": "turn/completed", "params": {
            "threadId": "t", "turn": {"id": "a", "status": "completed"}}}]
    return client


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.budget = Budget(snapshot(20, 40), 5)

    def test_reserves(self):
        guard = Guard(self.budget, reserve_week=59, reserve_5h=75)
        self.assertEqual(self.budget.targets, {"primary": 24, "secondary": 41})
        self.budget.update(snapshot(20, 41), 1)
        self.assertEqual(guard.check(), "quota")
        with self.assertRaises(ValueError):
            Guard(Budget({"primary": snapshot(20, 40)["primary"]}, 5), reserve_week=5)

    def test_duplicate_sparse_and_out_of_order(self):
        guard = Guard(self.budget)
        self.assertFalse(observe_quota({"rateLimits": snapshot(20, 40)}, guard, None))
        self.assertFalse(observe_quota({"rateLimits": {"limitId": "codex",
                                                       "primary": snapshot(21, 40)["primary"]}}, guard, None))
        self.assertTrue(observe_quota({"rateLimits": snapshot(22, 40)}, guard, None))
        self.assertFalse(observe_quota({"rateLimits": snapshot(21, 40)}, guard, None))
        self.assertEqual(guard.reason, "telemetry")
        self.assertEqual(self.budget.current["primary"], 22)

    def test_changed_window(self):
        data = snapshot(21, 40)
        data["secondary"]["resetsAt"] += 1
        with self.assertRaises(ValueError):
            self.budget.update(data, 1)
        self.assertEqual(self.budget.current, self.budget.initial)

    def test_token_equality_and_breakdowns(self):
        guard = Guard(self.budget, max_tokens=100)
        usage = {"totalTokens": 100, "inputTokens": 80, "outputTokens": 20,
                 "cachedInputTokens": 70, "reasoningOutputTokens": 15}
        client = events({"method": "thread/tokenUsage/updated", "params": {
            "threadId": "t", "turnId": "a", "tokenUsage": {"total": usage}}})
        status, _ = run_turn(client, "t", self.budget, "review", guard=guard)
        self.assertEqual((status, guard.tokens, guard.reason), ("completed_after_request", 100, "tokens"))

    def test_missing_tokens_and_tool_limit(self):
        guard = Guard(self.budget, max_tokens=10)
        client = events()
        client.call.return_value = {"rateLimits": snapshot(20, 40)}
        run_session(client, "t", self.budget, ["review"], guard=guard)
        self.assertEqual(guard.reason, "telemetry")
        guard = Guard(self.budget, max_tool_calls=1)
        self.assertIsNone(guard.admit())
        self.assertEqual(guard.admit(), "tools")
        self.assertEqual(guard.calls, 1)

    def test_timeout_and_unconfirmed_interrupt(self):
        client = events()
        now = 0

        def next_frame(timeout):
            nonlocal now
            if now == 0:
                now = 1
                return {"id": 1, "result": {"turn": {"id": "a"}}}
            if now == 1:
                now = 30
                raise queue.Empty
            if now == 30:
                now = 31
                return {"id": 2, "result": {}}
            now += timeout
            raise queue.Empty

        client.next.side_effect = next_frame
        guard = Guard(self.budget)
        with patch("time.monotonic", side_effect=lambda: now):
            with self.assertRaisesRegex(RuntimeError, "unconfirmed"):
                run_turn(client, "t", self.budget, "review", guard=guard)
        self.assertEqual(guard.reason, "stale")
        self.assertEqual(client.send.call_count, 2)

    def test_time_is_session_wide(self):
        guard = Guard(self.budget, max_seconds=5)
        with patch("time.monotonic", side_effect=[0, 5]):
            guard.start()
            guard.start()
            self.assertEqual(guard.check(), "time")

    def test_late_events_block_follow_up(self):
        guard = Guard(self.budget, max_tokens=10)
        client = events()

        def read(method, params, on_event):
            on_event({"method": "thread/tokenUsage/updated", "params": {
                "threadId": "t", "turnId": "a", "tokenUsage": {
                    "total": {"totalTokens": 11, "inputTokens": 9, "outputTokens": 2}}}})
            return {"rateLimits": snapshot(20, 40)}

        client.call.side_effect = read
        code, status, usage = run_session(client, "t", self.budget, ["first", "next"], guard=guard)
        self.assertEqual((code, status, usage["totalTokens"]), (2, "completed", 11))
        self.assertEqual(guard.reason, "tokens")
        self.assertEqual(client.send.call_count, 1)
