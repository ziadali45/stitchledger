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

REFUSALS = refusal_rows( "roster-gap-ladder|required=25,0;present=24,20",
    "roster-gap-ladder|required=25,25;present=24|length_mismatch",
    "tenure-mix-profile|tenure_months=2,4,8;headcount=4",
    "training-seat-plan|trainees=0;seats_per_session=12;sessions_per_week=2;"
    "weeks_available=2",
    "buddy-pairing-cover|new_starters=13;experienced_operators=9;max_new_per_buddy=0",
    "leave-clash-window|leave_per_week=2,26;team_size=25",
)


@calc_cases(CASES, group="production")
def test_people_depth_cases() -> None:
    pass


@calc_refusals(REFUSALS)
def test_people_depth_refusals() -> None:
    pass
