"""Jakarta time.

Asia/Jakarta has been UTC+7 with no daylight saving since 1964, so a fixed
offset is exact. It also avoids `zoneinfo`, which needs the `tzdata` package on
Windows. Vercel functions run in UTC: never rely on the server's local time.
"""

from datetime import date, datetime, time, timedelta, timezone

WIB = timezone(timedelta(hours=7), "WIB")


def now_wib() -> datetime:
    return datetime.now(WIB)


def iso_wib(value: datetime) -> str:
    """ISO 8601 with the +07:00 offset, as every API response uses."""
    return value.astimezone(WIB).isoformat()


def current_month() -> date:
    """First day of the current month in Jakarta."""
    return now_wib().date().replace(day=1)


def parse_month(value: str | None) -> date:
    """Turn "2026-12" into date(2026, 12, 1); None gives the current Jakarta month."""
    if value is None:
        return current_month()
    year, month = value.split("-")
    return date(int(year), int(month), 1)


def next_month(first: date) -> date:
    return date(first.year + first.month // 12, first.month % 12 + 1, 1)


def month_range(first: date) -> tuple[datetime, datetime]:
    """Start (inclusive) and end (exclusive) of a month, in Jakarta time."""
    start = datetime.combine(first, time(), WIB)
    return start, datetime.combine(next_month(first), time(), WIB)


def month_str(first: date) -> str:
    return f"{first.year:04d}-{first.month:02d}"
