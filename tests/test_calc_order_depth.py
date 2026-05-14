"""Order depth outcomes: exact windows, cadence and matrix shape."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

CASES = calc_rows( "order-ship-window-load|quantities,ship_weeks,capacity_per_week",
    "400,600,500,300;1,1,2,4;900|orders=4;total_quantity=1800;weeks_span=4;"
    "peak_week=1;peak_week_quantity=1000;overloaded_weeks=1;empty_weeks=1;"
    "capacity_utilisation_pct=50.00;verdict=window_overloaded",
    "300,400;1,2;900|peak_week_quantity=400;overloaded_weeks=0;empty_weeks=0;"
    "capacity_utilisation_pct=38.89;verdict=window_spread",
    "buyer-order-cadence|order_gap_days,stale_gap_days",
    "14,21,70,28;60|gaps=4;orders_implied=5;mean_gap_days=33.25;"
    "median_gap_days=24.50;longest_gap_days=70;gaps_over_stale=1;"
    "stale_gap_share_pct=25.00;verdict=cadence_lapsed",
    "7,14,7;60|mean_gap_days=9.33;median_gap_days=7.00;gaps_over_stale=0;"
    "verdict=cadence_regular",
    "matrix-cell-balance|cell_quantities,order_quantity",
    "250,500,250;1000|cells=3;matrix_quantity=1000;difference=0;fill_pct=100.00;"
    "largest_cell_share_pct=50.00;smallest_cell=250;mean_cell_quantity=333.33;"
    "verdict=matrix_balanced",
    "200,300;600|matrix_quantity=500;difference=-100;fill_pct=83.33;"
    "verdict=matrix_short",
    "colourway-split-risk|colour_quantities,min_colour_quantity",
    "600,300,80,20;100|colourways=4;total_quantity=1000;colours_below_minimum=2;"
    "below_minimum_quantity=100;below_minimum_share_pct=10.00;"
    "smallest_colour_share_pct=2.00;largest_colour_share_pct=60.00;"
    "verdict=colourway_tail_heavy",
    "500,500;100|colours_below_minimum=0;below_minimum_share_pct=0.00;"
    "verdict=colourway_viable",
    "size-tail-exposure|size_quantities,tail_share_bp",
    "50,200,500,200,50;500|sizes=5;total_quantity=1000;"
    "tail_threshold_quantity=50.00;tail_sizes=2;tail_quantity=100;"
    "tail_share_pct=10.00;core_sizes=3;largest_size_share_pct=50.00;"
    "verdict=size_tail_heavy",
    "250,500,250;500|tail_sizes=0;tail_share_pct=0.00;verdict=size_tail_light",
)

REFUSALS = refusal_rows(
    "order-ship-window-load|quantities=400,0;ship_weeks=1,2;capacity_per_week=900",
    "order-ship-window-load|quantities=400,600;ship_weeks=1;capacity_per_week=900"
    "|length_mismatch",
    "buyer-order-cadence|order_gap_days=14,21;stale_gap_days=0",
    "matrix-cell-balance|cell_quantities=250,0;order_quantity=1000",
    "colourway-split-risk|colour_quantities=600,300;min_colour_quantity=0",
    "size-tail-exposure|size_quantities=50,0,50;tail_share_bp=500",
)


@calc_cases(CASES, group="finance")
def test_order_depth_cases() -> None:
    pass


@calc_refusals(REFUSALS)
def test_order_depth_refusals() -> None:
    pass
