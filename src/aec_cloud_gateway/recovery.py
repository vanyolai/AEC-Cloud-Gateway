"""Automatic, backed-off resumption after recoverable cloud-session failures.

A rejected login (wrong credentials, missing session cookie) still stops
polling until a restart, so repeated logins cannot lock the account. A
session that the cloud rejects right after a successful renewal
(SessionExpiredError) or an exhausted rate-limit budget is treated as a
temporary provider-side condition and retried with exponential backoff.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .errors import AuthenticationError, RateLimitError, SessionExpiredError
from .health import safe_error


def is_recoverable(exc):
    """Only failures where the credentials were accepted may be retried."""
    return isinstance(exc, (SessionExpiredError, RateLimitError))


def halts_polling(exc):
    return isinstance(exc, (AuthenticationError, RateLimitError))


def _iso(value):
    return value.isoformat() if value else None


class Recovery:
    """States: running, waiting (backoff), probing (resumed, unconfirmed), stopped."""

    def __init__(self, enabled=True, initial=900, maximum=10800,
                 wall_clock=lambda: datetime.now(timezone.utc)):
        if initial <= 0 or maximum < initial:
            raise ValueError("Invalid recovery backoff")
        self.enabled = enabled
        self.initial = initial
        self.maximum = maximum
        self._wall = wall_clock
        self.state = "running"
        self.reason = None
        self.attempts = 0
        self.due = None
        self.suspended_at = None
        self.next_attempt_at = None
        self.last_attempt_at = None
        self.recoveries = 0
        self.last_recovered_at = None

    @property
    def halted(self):
        return self.state in ("waiting", "stopped")

    def delay(self):
        return min(self.maximum, self.initial * 2 ** min(self.attempts, 16))

    def suspend(self, exc, now):
        """Record a halting error; returns True if polling stops permanently."""
        self.reason = safe_error(exc)
        if self.state not in ("waiting", "probing"):
            self.suspended_at = self._wall()
        if not (self.enabled and is_recoverable(exc)):
            self.state = "stopped"
            self.due = self.next_attempt_at = None
            return True
        delay = self.delay()
        self.state = "waiting"
        self.due = now + delay
        self.next_attempt_at = self._wall() + timedelta(seconds=delay)
        return False

    def ready(self, now):
        return self.state == "waiting" and now >= self.due

    def resume(self):
        """Leave the backoff; the next poll decides whether recovery worked."""
        self.attempts += 1
        self.state = "probing"
        self.due = self.next_attempt_at = None
        self.last_attempt_at = self._wall()

    def succeeded(self):
        """Returns True when this success ends an automatic recovery."""
        recovered = self.state == "probing"
        if recovered:
            self.recoveries += 1
            self.last_recovered_at = self._wall()
        if self.state != "stopped":
            self.state = "running"
            self.attempts = 0
            self.reason = None
            self.suspended_at = None
        return recovered

    def snapshot(self, now):
        return {"enabled": self.enabled, "state": self.state, "reason": self.reason,
                "suspended_at": _iso(self.suspended_at), "attempts": self.attempts,
                "next_attempt_at": _iso(self.next_attempt_at),
                "next_attempt_in_seconds": None if self.due is None else round(max(0, self.due - now), 1),
                "last_attempt_at": _iso(self.last_attempt_at),
                "recoveries": self.recoveries, "last_recovered_at": _iso(self.last_recovered_at),
                "initial_delay_seconds": self.initial, "max_delay_seconds": self.maximum}
