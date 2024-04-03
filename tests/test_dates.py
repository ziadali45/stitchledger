"""Calendar arithmetic outcomes, including weekend handling."""

from __future__ import annotations

from datetime import date

import pytest

from stitchledger import dates as dt
from stitchledger.errors import StitchError

MON = date(2026, 1, 5)  # Monday
FRI = date(2026, 1, 9)
SAT = date(2026, 1, 10)


def test_basic_arithmetic() -> None:
    assert dt.add_days(MON, 7) == date(2026, 1, 12)
    assert dt.days_between(MON, FRI) == 4
    assert dt.week_start(FRI) == MON
    assert dt.month_bounds(date(2026, 2, 10)) == (date(2026, 2, 1), date(2026, 2, 28))
    assert dt.month_bounds(date(2024, 2, 10))[1] == date(2024, 2, 29)


def test_business_days() -> None:
    assert dt.is_business_day(MON)
    assert not dt.is_business_day(SAT)
    assert dt.add_business_days(FRI, 1) == date(2026, 1, 12)
    assert dt.add_business_days(MON, -1) == date(2026, 1, 2)
    assert dt.add_business_days(MON, 0) == MON
    assert dt.business_days_between(MON, date(2026, 1, 12)) == 5
    assert dt.business_days_between(date(2026, 1, 12), MON) == -5
    friday_weekend = frozenset({4, 5})
    assert dt.add_business_days(date(2026, 1, 8), 1, friday_weekend) == date(2026, 1, 11)


def test_require_order() -> None:
    dt.require_order(MON, FRI, "order_date", "ship_date")
    with pytest.raises(StitchError) as caught:
        dt.require_order(FRI, MON, "order_date", "ship_date")
    assert caught.value.code == "date_order"


def test_parse_weekend() -> None:
    assert dt.parse_weekend("sat,sun") == frozenset({5, 6})
    assert dt.parse_weekend("fri") == frozenset({4})
    assert dt.parse_weekend("") == frozenset()
    with pytest.raises(StitchError):
        dt.parse_weekend("funday")
    with pytest.raises(StitchError):
        dt.parse_weekend("mon,tue,wed,thu,fri,sat,sun")
    with pytest.raises(StitchError):
        dt.add_business_days(MON, 1, frozenset(range(7)))
