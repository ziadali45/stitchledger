"""Planning depth outcomes: exact days, percents and verdicts."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

CASES = calc_rows(
    "critical-chain-slack|durations,deadline_days,buffer_days",
    "5,3,7,4;25;2|tasks=4;chain_days=19.00;longest_task_days=7.00;"
    "longest_share_pct=36.84;slack_days=4.00;verdict=chain_covered",
    "5,3,7,4;18;0|chain_days=19.00;slack_days=-1.00;verdict=chain_late",
    "parallel-path-merge|path_a_days,path_b_days,merge_days,deadline_days",
    "4,6;3,5;2;14|path_a_days=10.00;path_b_days=8.00;finish_day=12.00;"
    "shorter_path_float_days=2.00;slack_days=2.00;verdict=path_a_critical",
    "4,4;3,5;2;10|finish_day=10.00;slack_days=0.00;verdict=paths_balanced",
    "milestone-slip-ladder|planned_days,actual_days",
    "5,10,15;6,13,16|milestones=3;slips_days=1.00,3.00,1.00;worst_slip_days=3.00;"
    "worst_milestone=2;final_slip_days=1.00;recovered_days=2.00;verdict=milestone_watch",
    "5,10;5,9|final_slip_days=-1.00;verdict=milestone_held",
    "tna-completion-forecast|tasks_total,tasks_done,elapsed_days,planned_days",
    "40;16;8;18|tasks_remaining=24;pace_tasks_per_day=2.00;"
    "forecast_remaining_days=12;forecast_total_days=20;slip_days=2;verdict=forecast_late",
    "40;40;8;18|tasks_remaining=0;forecast_total_days=8;slip_days=-10;verdict=forecast_early",
    "milestone-risk-weighted|overdue_tasks,blocked_tasks,due_soon_tasks,open_tasks,days_to_ship",
    "2;1;3;10;5|weighted_points=14;maximum_points=50;risk_pct=28.00;"
    "open_tasks_per_day=2.00;verdict=risk_watch",
    "0;0;1;10;5|weighted_points=1;risk_pct=2.00;verdict=risk_contained",
    "float-erosion-rate|float_start_days,float_now_days,elapsed_days,horizon_days",
    "10;6;8;10|erosion_days=4.00;erosion_per_day=0.5000;projected_float_days=1.00;"
    "days_to_zero_float=12.00;verdict=float_critical",
    "10;9;8;4|erosion_per_day=0.1250;projected_float_days=8.50;verdict=float_holding",
    "deadline-recovery-plan|remaining_days,available_days,overtime_bp,parallel_lines",
    "30;20;2500;1|base_capacity_days=20.00;effective_capacity_days=25.00;"
    "shortfall_days=5.00;required_overtime_bp=5000;verdict=recovery_short",
    "30;20;2500;2|effective_capacity_days=50.00;shortfall_days=0.00;"
    "required_overtime_bp=0;verdict=recovery_covered",
    "pert-chain-forecast|optimistic_days,most_likely_days,pessimistic_days,deadline_days",
    "2,3;4,5;6,7;11|tasks=2;expected_days=9.00;sigma_days=0.94;slack_days=2.00;"
    "deadline_sigmas=2.12;verdict=pert_covered",
    "2,3;4,5;6,7;9.5|slack_days=0.50;deadline_sigmas=0.53;verdict=pert_tight",
    "milestone-pace-needed|milestones_total,milestones_done,days_remaining,current_pace_per_day",
    "30;12;9;1.5|milestones_remaining=18;required_pace_per_day=2.00;"
    "pace_ratio=1.3333;verdict=pace_stretch",
    "30;24;10;1|required_pace_per_day=0.60;pace_ratio=0.6000;verdict=pace_held",
    "schedule-health-index|on_time_tasks,late_tasks,blocked_tasks,waived_tasks",
    "14;3;1;2|tasks=20;health_index=68.75;on_time_pct=70.00;blocked_pct=5.00;"
    "verdict=schedule_watch",
    "18;1;0;1|health_index=91.25;verdict=schedule_healthy",
)

REFUSALS = refusal_rows(
    "critical-chain-slack|durations=5,0,3;deadline_days=20",
    "parallel-path-merge|path_a_days=4,0;path_b_days=3;merge_days=1;deadline_days=9",
    "milestone-slip-ladder|planned_days=5,10;actual_days=6|length_mismatch",
    "tna-completion-forecast|tasks_total=40;tasks_done=0;elapsed_days=8;planned_days=18",
    "tna-completion-forecast|tasks_total=40;tasks_done=41;elapsed_days=8;planned_days=18",
    "milestone-risk-weighted|overdue_tasks=6;blocked_tasks=5;due_soon_tasks=0;"
    "open_tasks=10;days_to_ship=5",
    "float-erosion-rate|float_start_days=6;float_now_days=6;elapsed_days=8;horizon_days=4",
    "deadline-recovery-plan|remaining_days=30;available_days=0;overtime_bp=1000",
    "pert-chain-forecast|optimistic_days=5;most_likely_days=4;pessimistic_days=6;deadline_days=9",
    "milestone-pace-needed|milestones_total=30;milestones_done=31;days_remaining=9;"
    "current_pace_per_day=1",
    "schedule-health-index|on_time_tasks=0;late_tasks=0;blocked_tasks=0;waived_tasks=0",
)


@calc_cases(CASES, group="planning")
def test_planning_depth_cases() -> None:
    pass


@calc_refusals(REFUSALS)
def test_planning_depth_refusals() -> None:
    pass
