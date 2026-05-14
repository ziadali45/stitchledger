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


MORE_CASES = calc_rows( "amendment-churn-profile|amendment_deltas,order_quantity",
    "100,50,300;1000|amendments=3;total_delta_quantity=450;churn_share_pct=45.00;"
    "largest_delta=300;mean_delta=150.00;material_amendments=1;"
    "quantity_after_churn=550;verdict=amendment_churn_heavy",
    "20,30;1000|churn_share_pct=5.00;material_amendments=0;"
    "verdict=amendment_churn_light",
    "buyer-concentration-ladder|buyer_values_cents",
    "500000,300000,100000,100000|buyers=4;total_value_cents=1000000;"
    "top_buyer_share_pct=50.00;top_three_share_pct=90.00;buyers_to_eighty_pct=2;"
    "smallest_buyer_share_pct=10.00;mean_buyer_value_cents=250000;"
    "verdict=buyer_concentration_high",
    "200000,200000,200000,200000,200000|top_buyer_share_pct=20.00;"
    "top_three_share_pct=60.00;buyers_to_eighty_pct=4;"
    "verdict=buyer_concentration_spread",
    "order-value-ladder|order_values_cents,threshold_cents",
    "100000,200000,300000,600000;250000|orders=4;total_value_cents=1200000;"
    "mean_order_value_cents=300000;median_order_value_cents=250000;"
    "orders_above_threshold=2;above_threshold_value_share_pct=75.00;"
    "largest_order_share_pct=50.00;verdict=order_value_top_heavy",
    "200000,200000,200000,200000;250000|orders_above_threshold=0;"
    "largest_order_share_pct=25.00;verdict=order_value_small",
    "ship-date-bunching|orders_per_week,weekly_order_capacity",
    "2,5,3,0,4;4|weeks=5;total_orders=14;mean_orders_per_week=2.80;"
    "peak_week_orders=5;peak_week=2;weeks_over_capacity=1;empty_weeks=1;"
    "order_capacity_utilisation_pct=70.00;verdict=ship_bunching_overloaded",
    "2,3,2;4|weeks_over_capacity=0;order_capacity_utilisation_pct=58.33;"
    "verdict=ship_bunching_spread",
    "penalty-exposure-ladder|order_values_cents,weeks_late,penalty_bp_per_week,cap_bp",
    "1000000,500000;3,10;100;500|orders=2;total_order_value_cents=1500000;"
    "total_penalty_cents=55000;penalty_share_pct=3.67;capped_orders=1;"
    "largest_penalty_cents=30000;mean_weeks_late=6.50;"
    "verdict=penalty_exposure_capped",
    "1000000;1;100;500|total_penalty_cents=10000;penalty_share_pct=1.00;"
    "capped_orders=0;verdict=penalty_exposure_light",
)

MORE_REFUSALS = refusal_rows(
    "amendment-churn-profile|amendment_deltas=100,50;order_quantity=0",
    "buyer-concentration-ladder|buyer_values_cents=500000,0",
    "order-value-ladder|order_values_cents=100000,0;threshold_cents=250000",
    "ship-date-bunching|orders_per_week=2,5;weekly_order_capacity=0",
    "penalty-exposure-ladder|order_values_cents=1000000,500000;weeks_late=3;"
    "penalty_bp_per_week=100|length_mismatch",
)


@calc_cases(MORE_CASES, group="finance")
def test_order_depth_more_cases() -> None:
    pass


@calc_refusals(MORE_REFUSALS)
def test_order_depth_more_refusals() -> None:
    pass


LATER_CASES = calc_rows( "buyer-terms-spread|terms_days,values_cents,long_terms_days",
    "30,60,90;500000,300000,200000;60|buyers=3;total_value_cents=1000000;"
    "weighted_terms_days=51.00;shortest_terms_days=30;longest_terms_days=90;"
    "long_terms_value_cents=200000;long_terms_value_share_pct=20.00;"
    "verdict=buyer_terms_long_heavy",
    "30,45;500000,500000;60|weighted_terms_days=37.50;"
    "long_terms_value_share_pct=0.00;verdict=buyer_terms_standard",
    "repeat-order-share|buyer_order_counts,repeat_min_orders",
    "5,1,3,1,2;3|buyers=5;total_orders=12;repeat_buyers=2;repeat_orders=8;"
    "repeat_order_share_pct=66.67;single_order_buyers=2;"
    "mean_orders_per_buyer=2.40;verdict=repeat_order_led",
    "1,1,2;3|repeat_buyers=0;repeat_order_share_pct=0.00;"
    "verdict=repeat_order_thin",
    "order-lead-time-spread|lead_days,promised_days",
    "70,85,95,60;80|orders=4;mean_lead_days=77.50;median_lead_days=77.50;"
    "longest_lead_days=95;orders_over_promise=2;over_promise_share_pct=50.00;"
    "mean_slack_days=2.50;verdict=lead_time_overrun",
    "50,60,70;80|mean_lead_days=60.00;orders_over_promise=0;"
    "mean_slack_days=20.00;verdict=lead_time_within",
    "cancellation-loss-profile|cancelled_quantities,unit_price_cents,sunk_bp",
    "500,300,200;625;3000|cancelled_orders=3;cancelled_quantity=1000;"
    "lost_revenue_cents=625000;sunk_cost_cents=187500;"
    "largest_cancellation_quantity=500;largest_cancellation_share_pct=50.00;"
    "mean_cancelled_quantity=333.33;verdict=cancellation_concentrated",
    "100,100,100,100;625;3000|largest_cancellation_share_pct=25.00;"
    "verdict=cancellation_spread",
    "deposit-cover-ladder|order_values_cents,deposits_cents,min_cover_bp",
    "1000000,500000;200000,200000;3000|orders=2;total_order_value_cents=1500000;"
    "total_deposits_cents=400000;deposit_cover_pct=26.67;undercovered_orders=1;"
    "deposit_shortfall_cents=100000;orders_without_deposit=0;"
    "verdict=deposit_cover_short",
    "1000000;500000;3000|deposit_cover_pct=50.00;undercovered_orders=0;"
    "deposit_shortfall_cents=0;verdict=deposit_cover_strong",
)

LATER_REFUSALS = refusal_rows(
    "buyer-terms-spread|terms_days=30,60;values_cents=500000|length_mismatch",
    "repeat-order-share|buyer_order_counts=5,1;repeat_min_orders=0",
    "order-lead-time-spread|lead_days=70,0;promised_days=80",
    "cancellation-loss-profile|cancelled_quantities=500;unit_price_cents=0;sunk_bp=3000",
    "deposit-cover-ladder|order_values_cents=1000000;deposits_cents=200000,100000"
    "|length_mismatch",
)


@calc_cases(LATER_CASES, group="finance")
def test_order_depth_later_cases() -> None:
    pass


@calc_refusals(LATER_REFUSALS)
def test_order_depth_later_refusals() -> None:
    pass
