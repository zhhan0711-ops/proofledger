"""UTC time helpers used by application persistence code."""

from datetime import datetime, timezone


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp suitable for persisted events."""
    return datetime.now(timezone.utc)
