"""Month-window start: real calendar months, not 31-day steps."""

from __future__ import annotations

from datetime import date

import pytest
from tests.conftest import refused_call

from stitchledger.boards import _month_start


@pytest.mark.parametrize(
    ("as_of", "months", "expected"),
    [
        (date(2026, 3, 31), 6, "2025-10-01"),
        (date(2026, 3, 1), 2, "2026-02-01"),
        (date(2024, 2, 29), 12, "2023-03-01"),
        (date(2026, 1, 15), 1, "2026-01-01"),
        (date(2026, 1, 15), 13, "2025-01-01"),
    ],
)
def test_month_start_counts_calendar_months(as_of: date, months: int, expected: str) -> None:
    assert _month_start(as_of, months) == expected


def test_month_start_refuses_nonpositive_window() -> None:
    error = refused_call(_month_start, date(2026, 3, 31), 0)
    assert error.code == "bad_board_row"
