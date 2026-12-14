"""Timeout/retry/circuit-breaker policies as pure declared logic."""
from __future__ import annotations

MAX_RETRIES_CAP = 5


def validate_policy(policy: dict) -> dict:
    """Validate one declared call policy; never invents defaults."""
    problems, warnings = [], []
    timeout = policy.get("timeout_ms")
    if timeout is None:
        problems.append("timeout not declared (required)")
    elif not isinstance(timeout, (int, float)) or timeout <= 0:
        problems.append("timeout must be positive")
    retries = policy.get("max_retries", 0)
    if retries > MAX_RETRIES_CAP:
        problems.append(f"max_retries above cap {MAX_RETRIES_CAP}")
    if retries > 0 and not policy.get("idempotent"):
        problems.append("retries on non-idempotent call")
    budget = policy.get("total_budget_ms")
    if budget is not None and timeout is not None:
        worst = timeout * (retries + 1)
        if worst > budget:
            problems.append(
                f"worst case {worst}ms exceeds budget {budget}ms")
    if policy.get("external") and not policy.get("circuit_breaker"):
        warnings.append("external provider without circuit breaker")
    cb = policy.get("circuit_breaker") or {}
    if cb:
        if not cb.get("failure_threshold"):
            problems.append("circuit breaker without failure_threshold")
        if not cb.get("reset_timeout_s"):
            problems.append("circuit breaker without reset_timeout_s")
    limit = policy.get("connection_limit")
    if limit is not None and limit <= 0:
        problems.append("connection_limit must be positive")
    return {"consumer": policy.get("consumer"),
            "provider": policy.get("provider"),
            "status": "violations" if problems else "ok",
            "problems": problems, "warnings": warnings}


def backoff_schedule(policy: dict) -> dict:
    """Declared exponential backoff; insufficient data if undeclared."""
    base = policy.get("backoff_base_ms")
    retries = policy.get("max_retries", 0)
    if base is None or retries == 0:
        return {"status": "insufficient data", "delays_ms": []}
    cap = policy.get("backoff_cap_ms")
    delays = []
    for attempt in range(retries):
        delay = base * (2 ** attempt)
        delays.append(min(delay, cap) if cap else delay)
    return {"status": "ok", "delays_ms": delays,
            "jitter": bool(policy.get("jitter"))}


class CircuitBreaker:
    """Pure state machine: closed -> open -> half-open -> closed."""

    def __init__(self, failure_threshold: int, reset_timeout_s: float):
        if failure_threshold <= 0 or reset_timeout_s <= 0:
            raise ValueError("thresholds must be positive")
        self.failure_threshold = failure_threshold
        self.reset_timeout_s = reset_timeout_s
        self.state = "closed"
        self.failures = 0
        self.opened_at: float | None = None

    def allow(self, now: float) -> bool:
        if self.state == "open":
            if self.opened_at is not None and \
                    now - self.opened_at >= self.reset_timeout_s:
                self.state = "half-open"
                return True
            return False
        return True

    def record_success(self) -> None:
        self.failures = 0
        self.state = "closed"
        self.opened_at = None

    def record_failure(self, now: float) -> None:
        self.failures += 1
        if self.state == "half-open" or \
                self.failures >= self.failure_threshold:
            self.state = "open"
            self.opened_at = now
