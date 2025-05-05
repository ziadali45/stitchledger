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
    (
        "sku-count-estimate",
        {"options": "100", "colours": "4", "sizes": "6"},
        {"skus": 2400, "skus_per_option": 24},
    ),
    (
        "terminal-stock-share",
        {"units_bought": "10000", "units_sold": "8000"},
        {"terminal_share_pct": "20.00", "leftover_units": 2000, "verdict": "terminal_heavy"},
    ),
    (
        "markdown-value-loss",
        {"price": "50.00", "markdown_bp": "3000", "units": "1000"},
        {"loss_per_unit_cents": 1500, "total_loss_cents": 1500000},
    ),
    (
        "replenishment-window-share",
        {"replenishment_weeks": "8", "season_weeks": "24"},
        {"window_share_pct": "33.33", "verdict": "window_held"},
    ),
    (
        "sampling-cost-per-style",
        {"samples": "300", "styles": "100", "sample_cost": "80.00"},
        {"total_sampling_cents": 2400000, "cents_per_style": 24000},
    ),
    (
        "forecast-accuracy-share",
        {"forecast_units": "12000", "actual_units": "10000"},
        {"error_pct": "20.00", "signed_error_units": 2000, "accuracy_pct": "80.00"},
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
