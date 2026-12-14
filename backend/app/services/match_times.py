"""Match kick-off times: stored as ISO 8601 with a UTC offset, e.g. "2026-12-16T15:00+06:00".

The offset is the time zone the organizer scheduled in, so every viewer can convert it to their
own local time. Older rows may hold naive "YYYY-MM-DD HH:MM" text; those are shown as-is.
"""
from datetime import datetime


def normalize_kickoff(value: str) -> str:
    """Validate and normalize a kick-off time. Raises ValueError with a user-facing message."""
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        raise ValueError("Use an ISO 8601 date and time, e.g. 2026-12-16T15:00+06:00") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("Include the time zone offset, e.g. 2026-12-16T15:00+06:00")
    return parsed.isoformat(timespec="minutes")


def describe_kickoff(value: str) -> str:
    """Human-readable form for notifications, e.g. "Wed 16 Dec 2026, 15:00 (UTC+06:00)"."""
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return value
    text = parsed.strftime("%a %d %b %Y, %H:%M")
    offset = parsed.strftime("%z")  # "+0600", or "" when naive (older rows)
    return f"{text} (UTC{offset[:3]}:{offset[3:]})" if offset else text
