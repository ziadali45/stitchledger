"""Seventh calculator batch: exact values."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_rows

BATCH7_CASES = calc_rows(
    "fabric-roll-yield|roll_length_m,defect_bp,remnant_m,consumption_m_per_garment",
    "1500;200;10;1.2|usable_m=1460.00;garments=1216;yield_pct=97.33",
    "inspection-throughput|sample_size,pieces_per_hour,window_hours",
    "315;60;4|inspector_hours=5.25;inspectors_needed=2;utilisation_pct=65.63",
    "contribution-per-minute|price_cents,variable_cost_cents,smv_minutes,fixed_cost_cents_per_day",
    "625;490;12.5;500000|contribution_cents=135;contribution_per_minute_cents=10.80;"
    "break_even_minutes_per_day=46297",
    "margin-of-safety|actual_pieces,break_even_pieces,price_cents",
    "12000;9000;625|buffer_pieces=3000;buffer_pct=25.00;buffer_revenue_cents=1875000;verdict=safe",
    "8000;9000;625|verdict=below_break_even",
    "shipment-window|window_start_day,window_end_day,transit_min_days,transit_max_days",
    "100;114;24;30|earliest_ship_day=76;latest_ship_day=84;ship_window_days=8;verdict=feasible",
    "100;104;24;30|verdict=infeasible",
    "material-lead-risk|late_probability_bp,late_days,slack_days",
    "3000;10;2|expected_delay_days=3.00;buffer_shortfall_days=1.00;verdict=exposed",
    "operator-rotation|shift_minutes,max_stretch_minutes,operators",
    "480;120;25|rotations_per_operator=4;stretch_minutes=120.00;handover_minutes_total=150.00;"
    "productive_minutes=11850.00",
    "defect-clustering|total_defects,worst_bundle_defects,worst_bundle_pieces,total_pieces",
    "100;40;500;10000|defect_share_pct=40.00;piece_share_pct=5.00;concentration_ratio=8.00;"
    "verdict=clustered",
)


@calc_cases(BATCH7_CASES)
def test_batch7_cases() -> None:
    pass
