"""Season planning calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

SEASON_CASES = [
    (
        "drop-cadence-plan",
        {"styles": "120", "drops": "6", "season_weeks": "24"},
        {"styles_per_drop": "20.00", "weeks_between_drops": "4.00"},
    ),
    (
        "markdown-timing-share",
        {"full_price_weeks": "10", "season_weeks": "24"},
        {"full_price_share_pct": "41.67", "verdict": "markdown_early"},
    ),
    (
        "carryover-range-share",
        {"carryover_styles": "40", "total_styles": "100"},
        {"carryover_share_pct": "40.00", "new_styles": 60},
    ),
    (
        "size-curve-depth",
        {"units": "6000", "sizes": "6", "stores": "50"},
        {"units_per_size_store": "20.00", "verdict": "depth_held"},
    ),
    (
        "range-budget-fit",
        {"budget": "100000.00", "styles": "120", "average_cost": "1000.00"},
        {"range_cost_cents": 12000000, "overrun_cents": 2000000, "affordable_styles": 100},
    ),
    (
        "sell-through-pace",
        {"sell_through_bp": "3000", "weeks_elapsed": "12", "season_weeks": "24"},
        {"pace_ratio": "0.6000", "verdict": "pace_behind"},
    ),
]

SEASON_REFUSALS = [
    ("markdown-timing-share", {"full_price_weeks": "30", "season_weeks": "24"}),
    ("carryover-range-share", {"carryover_styles": "120", "total_styles": "100"}),
]


@calc_cases(SEASON_CASES, "planning")
def test_season_cases() -> None:
    pass


@calc_refusals(SEASON_REFUSALS)
def test_season_refusals() -> None:
    pass
