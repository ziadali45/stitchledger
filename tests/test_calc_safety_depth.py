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

REFUSALS = refusal_rows( "incident-rate-trend|incidents=3;hours_worked=50000",
    "incident-rate-trend|incidents=3,2;hours_worked=50000,0",
    "corrective-action-ageing|open_days=10,45;target_days=0",
    "ppe-stock-cover|stock_units=900;weekly_issue=0;lead_days=10",
    "guard-inspection-backlog|guards_total=120;inspected=110;overdue=20;"
    "inspectors=2;per_inspector_day=6",
    "exposure-quotient-sum|concentrations=30,45;limits=50,0",
)


@calc_cases(CASES, group="quality")
def test_safety_depth_cases() -> None:
    pass


@calc_refusals(REFUSALS)
def test_safety_depth_refusals() -> None:
    pass
