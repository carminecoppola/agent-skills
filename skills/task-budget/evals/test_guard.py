import json
from pathlib import Path
import queue
import re
import unittest
from unittest.mock import Mock, patch

from test_budget import Budget, snapshot
from budget import run_turn, run_session, observe_quota
from guard import Guard


def tokens(turn, total, thread="t"):
    return {"method": "thread/tokenUsage/updated", "params": {
        "threadId": thread, "turnId": turn, "tokenUsage": {
            "total": {"totalTokens": total, "inputTokens": total - 1, "outputTokens": 1}}}}


def events(*middle):
    client = Mock(focused=None)
    client.send.side_effect = [1, 2]
    client.next.side_effect = [
        {"id": 1, "result": {"turn": {"id": "a"}}}, *middle,
        {"method": "turn/completed", "params": {
            "threadId": "t", "turn": {"id": "a", "status": "completed"}}}]
    return client


def follow_up(*frames):
    client = events(tokens("a", 30))
    client.send.side_effect = [1, 2, 3]
    client.call.return_value = {"rateLimits": snapshot(20, 40)}
    end = {"method": "turn/completed", "params": {
        "threadId": "t", "turn": {"id": "b", "status": "completed"}}}
    client.next.side_effect = [*client.next.side_effect, *frames, end]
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

    def test_prior_turn_tokens_during_follow_up(self):
        start = {"id": 2, "result": {"turn": {"id": "b"}}}
        for late, current, expected in ((110, 60, "tokens"), (40, 35, "telemetry"),
                                        (40, None, "telemetry"), (40, 60, None), (30, 60, None)):
            for before_start in (False, True):
                with self.subTest(late=late, current=current, before_start=before_start):
                    budget = Budget(snapshot(20, 40), 5)
                    guard = Guard(budget, max_tokens=100)
                    delayed = tokens("a", late)
                    frames = [delayed, start] if before_start else [start, delayed]
                    frames.extend([tokens("a", 999, "other"), tokens("unknown", 999)])
                    if current is not None:
                        frames.append(tokens("b", current))
                    client = follow_up(*frames)
                    code, _, usage = run_session(client, "t", budget, ["first", "next"], guard=guard)
                    self.assertEqual(guard.reason, expected)
                    self.assertEqual(code, 2 if expected else 0)
                    self.assertEqual(usage["totalTokens"], max(late, current or 0))
                    interrupts = [call.args[1] for call in client.send.call_args_list
                                  if call.args[0] == "turn/interrupt"]
                    self.assertEqual(interrupts, [{"threadId": "t", "turnId": "b"}]
                                     if expected and current is not None else [])

    def test_prior_turn_tokens_during_second_final_read(self):
        client = follow_up({"id": 2, "result": {"turn": {"id": "b"}}}, tokens("b", 60))

        def read(method, params, on_event):
            if client.call.call_count == 2:
                on_event(tokens("a", 110))
            return {"rateLimits": snapshot(20, 40)}

        client.call.side_effect = read
        guard = Guard(self.budget, max_tokens=100)
        code, _, usage = run_session(client, "t", self.budget, ["first", "next"], guard=guard)
        self.assertEqual((code, guard.reason, usage["totalTokens"]), (2, "tokens", 110))


class StaleTests(unittest.TestCase):
    """A clock drives the real event loop. Each frame arrives ten seconds after the previous one."""

    def session(self, *middle, earlier=None, **limits):
        now = 0
        client = events(*middle)
        frames = [(10 * n, frame) for n, frame in enumerate(client.next.side_effect)]

        def arrive(timeout):
            nonlocal now
            if client.send.call_count == 2:
                return {"method": "turn/completed", "params": {
                    "threadId": "t", "turn": {"id": "a", "status": "interrupted"}}}
            if frames[0][0] > now + timeout:
                now += timeout
                raise queue.Empty
            now, frame = frames.pop(0)
            return frame

        client.next.side_effect = arrive
        guard = Guard(Budget(snapshot(20, 40), 5), **limits)
        guard.completed_turns.add(earlier)
        with patch("time.monotonic", side_effect=lambda: now):
            status, _ = run_turn(client, "t", guard.budget, "review", guard=guard)
        return status, guard.reason

    quota = {"method": "account/rateLimits/updated", "params": {"rateLimits": snapshot(20, 40)}}

    def test_growing_tokens_with_flat_quota_are_progress(self):
        for order in (0, 1):
            frames = [[self.quota, tokens("a", 100 * n)][::1 if order else -1] for n in range(1, 7)]
            with self.subTest(order=order):
                self.assertEqual(self.session(*sum(frames, [])), ("completed", None))

    def test_one_signal_alone_is_not_progress(self):
        partial = {"method": "account/rateLimits/updated", "params": {"rateLimits": {
            "limitId": "codex", "primary": snapshot(20, 40)["primary"]}}}
        cases = {
            "repeated quota": [self.quota] * 6,
            "tokens without quota": [tokens("a", 100 * n) for n in range(1, 7)],
            "repeated tokens": [tokens("a", 100), self.quota] + [tokens("a", 100), self.quota] * 3,
            "partial quota": sum(([tokens("a", 100 * n), partial] for n in range(1, 5)), []),
        }
        for name, frames in cases.items():
            with self.subTest(name):
                self.assertEqual(self.session(*frames)[1], "stale")

    def test_signals_from_an_earlier_turn_are_not_progress(self):
        frames = sum(([tokens("old", 100 * n), self.quota] for n in range(1, 5)), [])
        self.assertEqual(self.session(*frames, earlier="old")[1], "stale")
        guard = Guard(Budget(snapshot(20, 40), 5))
        guard.grew = True
        run_turn(events(self.quota), "t", guard.budget, "review", guard=guard)
        self.assertFalse(guard.grew)

    def test_progress_does_not_extend_other_limits(self):
        frames = sum(([tokens("a", 100 * n), self.quota] for n in range(1, 7)), [])
        self.assertEqual(self.session(*frames, max_tokens=300)[1], "tokens")
        self.assertEqual(self.session(*frames, max_seconds=50)[1], "time")


class GuideTests(unittest.TestCase):
    def test_workspace_examples_allow_the_recorded_repairs(self):
        evals = Path(__file__).parent
        traces = [evals / "runs/smoke-1bed670/A/metrics.json", evals / "results/decimal-workspace.json",
                  evals / "results/pilot-01.json"]
        recorded = max(event["tokens"] for path in traces for event in json.loads(path.read_text())["events"]
                       if event.get("tokens"))
        guide = (evals.parent / "README.md").read_text(encoding="utf-8")
        section = guide.split("**Managed Workspace.**")[1].split("**Focused Editing.**")[0]
        limits = [int(value) for value in re.findall(r"--max-tokens (\d+)", section)]
        self.assertEqual(len(limits), 2)
        self.assertGreater(min(limits), recorded)
