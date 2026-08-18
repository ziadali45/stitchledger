"""Season planning calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

SEASON_CASES = calc_rows(
    "drop-cadence-plan|styles,drops,season_weeks",
    "120;6;24|styles_per_drop=20.00;weeks_between_drops=4.00",
    "markdown-timing-share|full_price_weeks,season_weeks",
    "10;24|full_price_share_pct=41.67;verdict=markdown_early",
    "carryover-range-share|carryover_styles,total_styles",
    "40;100|carryover_share_pct=40.00;new_styles=60",
    "size-curve-depth|units,sizes,stores",
    "6000;6;50|units_per_size_store=20.00;verdict=depth_held",
    "range-budget-fit|budget,styles,average_cost",
    "100000.00;120;1000.00|range_cost_cents=12000000;overrun_cents=2000000;affordable_styles=100",
    "sell-through-pace|sell_through_bp,weeks_elapsed,season_weeks",
    "3000;12;24|pace_ratio=0.6000;verdict=pace_behind",
    "sku-count-estimate|options,colours,sizes",
    "100;4;6|skus=2400;skus_per_option=24",
    "terminal-stock-share|units_bought,units_sold",
    "10000;8000|terminal_share_pct=20.00;leftover_units=2000;verdict=terminal_heavy",
    "markdown-value-loss|price,markdown_bp,units",
    "50.00;3000;1000|loss_per_unit_cents=1500;total_loss_cents=1500000",
    "replenishment-window-share|replenishment_weeks,season_weeks",
    "8;24|window_share_pct=33.33;verdict=window_held",
    "sampling-cost-per-style|samples,styles,sample_cost",
    "300;100;80.00|total_sampling_cents=2400000;cents_per_style=24000",
    "forecast-accuracy-share|forecast_units,actual_units",
    "12000;10000|error_pct=20.00;signed_error_units=2000;accuracy_pct=80.00",
)

SEASON_REFUSALS = refusal_rows(
    "markdown-timing-share|full_price_weeks=30;season_weeks=24",
    "carryover-range-share|carryover_styles=120;total_styles=100",
)


@calc_cases(SEASON_CASES, "planning")
def test_season_cases() -> None:
    pass


@calc_refusals(SEASON_REFUSALS)
def test_season_refusals() -> None:
    pass
