"""Current time in one place, so tests can move the clock (call as ``clock.utcnow()``)."""

from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)
