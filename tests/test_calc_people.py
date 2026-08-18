"""Exact outcomes for people calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

PEOPLE_CASES = calc_rows(
    "turnover-cost|leavers,hiring_cost_cents,training_cost_cents,ramp_weeks,weekly_output_cents",
    "5;20000;30000;6;40000|ramp_loss_cents=120000;cost_per_leaver_cents=170000;"
    "total_turnover_cost_cents=850000;verdict=ramp_dominates",
    "2;50000;50000;4;10000|cost_per_leaver_cents=120000;verdict=cash_costs_dominate",
    "fatigue-factor|shift_hours,base_efficiency_bp,fatigue_bp_per_hour",
    "10;9000;150|final_hour_efficiency_bp=7650;average_efficiency_bp=8325;output_loss_pct=7.50;"
    "verdict=fatigue_material",
    "8;9000;50|average_efficiency_bp=8825;output_loss_pct=1.94;verdict=fatigue_minor",
    "piece-rate-guarantee|pieces,rate_cents_per_piece,guaranteed_cents",
    "800;12;12000|piece_earnings_cents=9600;top_up_cents=2400;paid_cents=12000;"
    "pieces_to_clear_guarantee=1000;verdict=floor_binds",
    "1500;12;12000|top_up_cents=0;paid_cents=18000;verdict=rate_clears_floor",
    "absenteeism-cost|operators,absence_bp,daily_output_cents,cover_cost_cents_per_day",
    "100;800;500000;3000|expected_absent_operators=8.00;lost_output_cents_per_day=40000;"
    "cover_cost_cents_per_day=24000;net_loss_cents_per_day=16000;verdict=cover_pays",
    "100;800;500000;9000|net_loss_cents_per_day=-32000;verdict=absorb_absence",
    "cross-training-payback|training_cost_cents,absence_days_covered,daily_cover_saving_cents",
    "60000;20;5000|total_saving_cents=100000;net_benefit_cents=40000;break_even_days=12;"
    "payback_multiple=1.67;verdict=pays_back",
    "60000;5;5000|net_benefit_cents=-35000;payback_multiple=0.42;verdict=insurance_only",
    "skill-coverage-index|certified_operators,required_operators,advanced_operators",
    "3;4;1|weighted_depth=4;coverage_index_pct=100.00;shortfall_operators=1;verdict=covered",
    "1;3;1|coverage_index_pct=66.67;shortfall_operators=2;verdict=single_point",
    "skill-coverage-index|certified_operators,required_operators",
    "2;4|weighted_depth=2;coverage_index_pct=50.00;verdict=below_bench",
)


@calc_cases(PEOPLE_CASES, "production")
def test_people_calculator_exact_outcomes() -> None:
    pass


PEOPLE_REFUSALS = refusal_rows(
    "fatigue-factor|shift_hours=25;base_efficiency_bp=9000",
    "skill-coverage-index|certified_operators=2;required_operators=4;advanced_operators=3|"
    "bad_counts",
)


@calc_refusals(PEOPLE_REFUSALS)
def test_people_calculator_refusals() -> None:
    pass
