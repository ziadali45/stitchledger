"""Safety depth outcomes: exact rates, ages, cover and quotients."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

CASES = calc_rows( "incident-rate-trend|incidents,hours_worked",
    "3,2,1;50000,50000,40000|periods=3;total_incidents=6;"
    "total_rate_per_100k_hours=4.29;first_period_rate=6.00;"
    "last_period_rate=2.50;worst_period_rate=6.00;rate_change_pct=-58.33;"
    "verdict=incidents_falling",
    "1,3;50000,50000|total_rate_per_100k_hours=4.00;rate_change_pct=200.00;"
    "verdict=incidents_rising",
    "corrective-action-ageing|open_days,target_days",
    "10,45,20,90;30|open_actions=4;mean_age_days=41.25;oldest_age_days=90;"
    "actions_over_target=2;over_target_share_pct=50.00;total_overdue_days=75;"
    "verdict=actions_ageing_badly",
    "5,10,20;30|mean_age_days=11.67;actions_over_target=0;"
    "verdict=actions_within_target",
    "ppe-stock-cover|stock_units,weekly_issue,lead_days,safety_days",
    "900;350;10;7|daily_issue=50.00;cover_days=18.00;reorder_point_units=850;"
    "units_above_reorder=50;lead_plus_safety_days=17;verdict=ppe_cover_tight",
    "400;350;10;7|cover_days=8.00;units_above_reorder=-450;"
    "verdict=ppe_reorder_now",
    "guard-inspection-backlog|guards_total,inspected,overdue,inspectors,"
    "per_inspector_day",
    "120;90;20;2;6|inspection_pct=75.00;backlog=30;clearance_days=3;"
    "daily_capacity=12;verdict=guards_catchable",
    "120;110;0;2;6|inspection_pct=91.67;backlog=10;verdict=guards_current",
    "exposure-quotient-sum|concentrations,limits",
    "30,45,10;50,50,25|substances=3;combined_quotient=1.9000;"
    "worst_quotient=0.9000;worst_substance=2;substances_over_limit=0;"
    "mean_quotient=0.6333;verdict=exposure_combined_high",
    "60,10;50,50|combined_quotient=1.4000;substances_over_limit=1;"
    "verdict=exposure_over_limit",
)

MORE_CASES = calc_rows( "machine-stop-test-cover|machines,tested,interval_days,days_since_test",
    "40;34;30;45|untested=6;test_coverage_pct=85.00;overdue_days=15;"
    "next_test_in_days=0;verdict=stop_tests_overdue",
    "40;40;30;12|test_coverage_pct=100.00;overdue_days=0;next_test_in_days=18;"
    "verdict=stop_tests_current",
    "extinguisher-area-cover|floor_area_m2,area_per_unit_m2,extinguishers",
    "2400;200;10|required_extinguishers=12;shortfall=2;"
    "actual_area_per_unit_m2=240.00;cover_pct=83.33;verdict=extinguishers_short",
    "2400;200;12|shortfall=0;actual_area_per_unit_m2=200.00;cover_pct=100.00;"
    "verdict=extinguishers_exact",
    "safety-training-expiry-wave|expiring_by_month,trainers,seats_per_month",
    "12,30,18,40;2;15|months=4;total_expiring=100;monthly_capacity=30;"
    "peak_expiring=40;peak_month=4;months_over_capacity=1;peak_shortfall=10;"
    "verdict=expiry_wave_peak",
    "10,20,25;2;15|months_over_capacity=0;peak_shortfall=0;"
    "verdict=expiry_wave_covered",
    "aisle-clearance-audit|aisle_widths_cm,minimum_cm",
    "140,120,95,160;110|aisles_measured=4;narrowest_cm=95.00;"
    "mean_width_cm=128.75;aisles_below_minimum=1;worst_shortfall_cm=15.00;"
    "below_share_pct=25.00;verdict=aisle_pinch_point",
    "140,120,160;110|aisles_below_minimum=0;worst_shortfall_cm=0.00;"
    "verdict=aisles_clear",
    "lockout-set-cover|machines,lock_sets,locks_per_machine",
    "24;40;2|locks_needed=48;lock_shortfall=8;machines_isolatable_at_once=20;"
    "cover_pct=83.33;verdict=lockout_partial",
    "24;48;2|lock_shortfall=0;machines_isolatable_at_once=24;cover_pct=100.00;"
    "verdict=lockout_covered",
)

REFUSALS = refusal_rows( "incident-rate-trend|incidents=3;hours_worked=50000",
    "incident-rate-trend|incidents=3,2;hours_worked=50000,0",
    "corrective-action-ageing|open_days=10,45;target_days=0",
    "ppe-stock-cover|stock_units=900;weekly_issue=0;lead_days=10",
    "guard-inspection-backlog|guards_total=120;inspected=110;overdue=20;"
    "inspectors=2;per_inspector_day=6",
    "exposure-quotient-sum|concentrations=30,45;limits=50,0",
    "machine-stop-test-cover|machines=40;tested=41;interval_days=30;"
    "days_since_test=12",
    "extinguisher-area-cover|floor_area_m2=2400;area_per_unit_m2=0;extinguishers=10",
    "safety-training-expiry-wave|expiring_by_month=12,30;trainers=0;"
    "seats_per_month=15",
    "aisle-clearance-audit|aisle_widths_cm=140,0;minimum_cm=110",
    "lockout-set-cover|machines=24;lock_sets=40;locks_per_machine=0",
)


@calc_cases(CASES, group="quality")
def test_safety_depth_cases() -> None:
    pass


@calc_refusals(REFUSALS)
def test_safety_depth_refusals() -> None:
    pass


@calc_cases(MORE_CASES, group="quality")
def test_safety_depth_more_cases() -> None:
    pass
