"""Jakarta time.

Asia/Jakarta has been UTC+7 with no daylight saving since 1964, so a fixed
offset is exact. It also avoids `zoneinfo`, which needs the `tzdata` package on
Windows. Vercel functions run in UTC: never rely on the server's local time.
"""

from datetime import datetime, timedelta, timezone

WIB = timezone(timedelta(hours=7), "WIB")


def now_wib() -> datetime:
    return datetime.now(WIB)


def iso_wib(value: datetime) -> str:
    """ISO 8601 with the +07:00 offset, as every API response uses."""
    return value.astimezone(WIB).isoformat()
