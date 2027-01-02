"""Session-wide limits. A trigger latches until the session ends."""
import time

from policy import margin, percent


class Guard:
    def __init__(self, budget, *, max_tokens=None, max_seconds=None, max_tool_calls=None,
                 stale_seconds=30, reserve_5h=None, reserve_week=None, effort="low", read_reserve=None):
        self.budget = budget
        self.max_tokens = max_tokens
        self.read_reserve = read_reserve
        self.max_seconds = max_seconds
        self.max_tool_calls = max_tool_calls
        self.stale_seconds = stale_seconds
        self.effort = effort
        self.started = None
        self.tokens = None
        self.calls = 0
        self.reason = None
        self.last_usage = None
        self.completed_turns = set()
        self.usage_turns = set()
        self.grew = False
        self.quota_read = False
        self.reserves = {}
        for minutes, reserve in ((300, reserve_5h), (10080, reserve_week)):
            if reserve is None:
                continue
            keys = [key for key, (duration, _) in budget.windows.items() if duration == minutes]
            if len(keys) != 1:
                raise ValueError("Requested reserve window unavailable")
            key = keys[0]
            self.reserves[key] = margin(100, percent(reserve))
            budget.targets[key] = min(budget.targets[key], self.reserves[key])

    def start(self):
        if self.started is None:
            self.started = time.monotonic()

    def deadline(self):
        return self.started + self.max_seconds if self.max_seconds else float("inf")

    def stop(self, reason):
        if self.reason is None:
            self.reason = reason
        return self.reason

    def check(self):
        if self.started is not None and time.monotonic() >= self.deadline():
            self.stop("time")
        if any(self.budget.current[key] >= limit for key, limit in self.budget.targets.items()):
            self.stop("quota")
        return self.reason

    def observe(self, turn, usage):
        for field in ("totalTokens", "inputTokens", "outputTokens"):
            if type(usage.get(field)) is not int or usage[field] < 0:
                return self.stop("telemetry")
        for field in ("cachedInputTokens", "cacheWriteInputTokens", "reasoningOutputTokens"):
            if field in usage and (type(usage[field]) is not int or usage[field] < 0):
                return self.stop("telemetry")
        total = usage["totalTokens"]
        if self.tokens is not None and total < self.tokens:
            return self.stop("telemetry")
        self.tokens = total
        self.last_usage = usage
        self.usage_turns.add(turn)
        if self.max_tokens and total >= self.max_tokens:
            self.stop("tokens")
        return self.reason

    def progressed(self, changed=False):
        """Report progress once. Growing tokens count only alongside a complete quota reading, changed or not."""
        if not changed and not (self.grew and self.quota_read):
            return False
        self.grew = self.quota_read = False
        return True

    def allow_read(self):
        if self.tokens is None:
            self.stop("telemetry")
        elif self.tokens + self.read_reserve > self.max_tokens:
            self.stop("preventive")
        return not self.check()

    def admit(self):
        if self.max_tool_calls and self.calls >= self.max_tool_calls:
            return self.stop("tools")
        self.calls += 1
        return self.check()

    def config(self):
        return {"max_tokens": self.max_tokens, "read_reserve": self.read_reserve, "max_seconds": self.max_seconds,
                "max_tool_calls": self.max_tool_calls, "stale_seconds": self.stale_seconds,
                "effort": self.effort, "targets": {k: str(v) for k, v in self.budget.targets.items()}}
