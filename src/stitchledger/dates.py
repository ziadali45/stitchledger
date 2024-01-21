"""Calendar arithmetic with explicit business-day rules."""

from __future__ import annotations

from datetime import date, timedelta

from stitchledger.errors import unusable

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
DEFAULT_WEEKEND = frozenset({5, 6})


def add_days(day: date, count: int) -> date:
    return day + timedelta(days=count)


def days_between(start: date, end: date) -> int:
    return (end - start).days


def require_order(start: date, end: date, start_field: str, end_field: str) -> None:
    if end < start:
        raise unusable(
            "date_order",
            f"{end_field} {end} is before {start_field} {start}",
            field=end_field,
        )


def is_business_day(day: date, weekend: frozenset[int] = DEFAULT_WEEKEND) -> bool:
    return day.weekday() not in weekend


def add_business_days(day: date, count: int, weekend: frozenset[int] = DEFAULT_WEEKEND) -> date:
    """Move ``count`` business days from ``day`` (negative moves backwards)."""
    if len(weekend) >= 7:
        raise unusable("bad_weekend", "weekend cannot cover every weekday")
    step = 1 if count >= 0 else -1
    remaining = abs(count)
    current = day
    while remaining:
        current += timedelta(days=step)
        if is_business_day(current, weekend):
            remaining -= 1
    return current


def business_days_between(
    start: date, end: date, weekend: frozenset[int] = DEFAULT_WEEKEND
) -> int:
    """Signed count of business days in (start, end]."""
    if end < start:
        return -business_days_between(end, start, weekend)
    count = 0
    current = start
    while current < end:
        current += timedelta(days=1)
        if is_business_day(current, weekend):
            count += 1
    return count


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def month_bounds(day: date) -> tuple[date, date]:
    first = day.replace(day=1)
    nxt = (first + timedelta(days=32)).replace(day=1)
    return first, nxt - timedelta(days=1)


def parse_weekend(text: str) -> frozenset[int]:
    """Parse ``sat,sun`` style weekend declarations into weekday numbers."""
    if not text.strip():
        return frozenset()
    days: set[int] = set()
    for part in text.split(","):
        token = part.strip().lower()
        matches = [i for i, name in enumerate(WEEKDAYS) if token and name.startswith(token)]
        if len(matches) != 1:
            raise unusable("bad_weekend", f"unknown weekday {part!r}")
        days.add(matches[0])
    if len(days) >= 7:
        raise unusable("bad_weekend", "weekend cannot cover every weekday")
    return frozenset(days)
