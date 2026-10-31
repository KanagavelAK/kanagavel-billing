"""Current time in one place, so tests can move the clock (call as ``clock.utcnow()``)."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    return datetime.now(UTC)


def local_today(timezone: str) -> date:
    """Today's date in the business's time zone (India)."""
    return utcnow().astimezone(ZoneInfo(timezone)).date()


def local_now(timezone: str) -> datetime:
    """Now, on the business's clock (India), e.g. for backup file names."""
    return utcnow().astimezone(ZoneInfo(timezone))
