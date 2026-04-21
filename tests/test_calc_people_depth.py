"""People depth outcomes: exact rosters, tenure, seats and leave."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

CASES = calc_rows( "roster-gap-ladder|required,present",
    "25,25,24,25;24,25,24,20|days=4;required_total=99;present_total=93;"
    "shortfall_operator_days=6;worst_gap=5;covered_days=2;fill_pct=93.94;"
    "verdict=roster_short",
    "20,20;20,21|shortfall_operator_days=0;covered_days=2;fill_pct=102.50;"
    "verdict=roster_covered",
    "tenure-mix-profile|tenure_months,headcount",
    "2,4,8,14,40,50;6|mean_tenure_months=19.67;median_tenure_months=11.00;"
    "new_joiners_under_6m=2;new_joiner_share_pct=33.33;veterans_36m_plus=2;"
    "veteran_share_pct=33.33;verdict=tenure_mixed",
    "12,24,36,48;4|mean_tenure_months=30.00;median_tenure_months=30.00;"
    "new_joiner_share_pct=0.00;veteran_share_pct=50.00;verdict=tenure_settled",
    "training-seat-plan|trainees,seats_per_session,sessions_per_week,weeks_available",
    "47;12;2;2|sessions_needed=4;sessions_booked=4;slack_sessions=0;"
    "finish_weeks=2;last_session_fill=11;seat_use_pct=97.92;verdict=seats_exact",
    "47;12;2;1|sessions_booked=2;slack_sessions=-2;verdict=seats_short",
    "buddy-pairing-cover|new_starters,experienced_operators,max_new_per_buddy",
    "13;9;2|buddies_needed=7;spare_experienced=2;starters_per_buddy=1.86;"
    "intake_share_pct=59.09;verdict=buddies_covered",
    "13;6;2|spare_experienced=-1;verdict=buddies_short",
    "leave-clash-window|leave_per_week,team_size,max_absent_bp",
    "2,5,3,6;25;2000|weeks=4;absence_ceiling=5.00;peak_absent=6;peak_week=4;"
    "peak_absent_pct=24.00;weeks_over_ceiling=1;total_leave_weeks=16;"
    "verdict=leave_clash_week",
    "1,2,2;25;2000|peak_absent_pct=8.00;weeks_over_ceiling=0;verdict=leave_spread",
)

MORE_CASES = calc_rows( "overtime-spread-equity|overtime_hours",
    "10,12,8,30,0|operators=5;total_overtime_hours=60.00;"
    "mean_overtime_hours=12.00;largest_hours=30.00;largest_share_pct=50.00;"
    "operators_past_150pct_mean=1;operators_with_none=1;"
    "verdict=overtime_concentrated",
    "10,11,9,10|mean_overtime_hours=10.00;largest_share_pct=27.50;"
    "operators_past_150pct_mean=0;verdict=overtime_shared",
    "skill-matrix-depth|skills_per_operator,operations",
    "1,2,3,1,4,2;4|operators=6;mean_skills=2.17;single_skill_operators=2;"
    "single_skill_share_pct=33.33;full_matrix_operators=1;matrix_fill_pct=54.17;"
    "verdict=matrix_mixed",
    "3,4,4,3;4|mean_skills=3.50;single_skill_share_pct=0.00;"
    "matrix_fill_pct=87.50;verdict=matrix_deep",
    "interview-funnel-yield|applicants,screened,interviewed,offers,joined",
    "200;80;40;12;9|screen_yield_pct=40.00;interview_yield_pct=50.00;"
    "offer_yield_pct=30.00;join_yield_pct=75.00;overall_yield_pct=4.50;"
    "applicants_per_joiner=22.22;verdict=funnel_workable",
    "100;60;30;20;15|overall_yield_pct=15.00;applicants_per_joiner=6.67;"
    "verdict=funnel_strong",
    "wage-advance-exposure|advances_cents,monthly_wage_cents,cap_bp",
    "20000,45000,10000,60000;100000;3000|advances=4;total_advances_cents=135000;"
    "mean_advance_cents=33750;ceiling_cents=30000;advances_over_ceiling=2;"
    "largest_advance_cents=60000;exposure_share_of_wage_bill_pct=33.75;"
    "verdict=advances_exposed",
    "10000,20000;100000;3000|advances_over_ceiling=0;verdict=advances_within_cap",
    "canteen-meal-plan|headcount,uptake_bp,meals_per_day,days,kitchen_capacity,waste_bp",
    "400;7500;2;5;700;500|expected_diners=300.00;servings=3000.00;"
    "servings_with_waste=3150;daily_cook=630;capacity_use_pct=90.00;"
    "verdict=kitchen_tight",
    "400;7500;2;5;800;500|capacity_use_pct=78.75;verdict=kitchen_covered",
)

REFUSALS = refusal_rows( "roster-gap-ladder|required=25,0;present=24,20",
    "roster-gap-ladder|required=25,25;present=24|length_mismatch",
    "tenure-mix-profile|tenure_months=2,4,8;headcount=4",
    "training-seat-plan|trainees=0;seats_per_session=12;sessions_per_week=2;"
    "weeks_available=2",
    "buddy-pairing-cover|new_starters=13;experienced_operators=9;max_new_per_buddy=0",
    "leave-clash-window|leave_per_week=2,26;team_size=25",
    "overtime-spread-equity|overtime_hours=0,0,0",
    "skill-matrix-depth|skills_per_operator=1,5;operations=4",
    "interview-funnel-yield|applicants=100;screened=120;interviewed=40;"
    "offers=12;joined=9",
    "wage-advance-exposure|advances_cents=10000;monthly_wage_cents=0",
    "canteen-meal-plan|headcount=400;uptake_bp=7500;meals_per_day=2;days=5;"
    "kitchen_capacity=0",
)


@calc_cases(CASES, group="production")
def test_people_depth_cases() -> None:
    pass


@calc_refusals(REFUSALS)
def test_people_depth_refusals() -> None:
    pass


@calc_cases(MORE_CASES, group="production")
def test_people_depth_more_cases() -> None:
    pass
