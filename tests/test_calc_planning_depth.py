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


CAPACITY_CASES = calc_rows(
    "line-loading-horizon|booked_minutes,available_minutes",
    "400,520,480;480,480,480|periods=3;booked_minutes=1400.00;available_minutes=1440.00;"
    "load_pct=97.22;peak_period_load_pct=108.33;overloaded_periods=1;spare_minutes=40.00;"
    "verdict=horizon_tight",
    "300,300;480,480|load_pct=62.50;overloaded_periods=0;verdict=horizon_covered",
    "capacity-backlog-carryover|demand_pieces,weekly_capacity",
    "1200,900,800;1000|weeks=3;total_demand_pieces=2900;total_capacity_pieces=3000;"
    "peak_backlog_pieces=200;weeks_in_backlog=2;final_backlog_pieces=0;verdict=backlog_cleared",
    "1200,1200;1000|peak_backlog_pieces=400;final_backlog_pieces=400;verdict=backlog_remaining",
    "order-sequence-edd|processing_days,due_days",
    "3,2,4;5,4,9|orders=3;sequence=2,1,3;makespan_days=9.00;max_lateness_days=0.00;"
    "tardy_orders=0;verdict=edd_on_time",
    "4,3;3,10|sequence=1,2;max_lateness_days=1.00;tardy_orders=1;verdict=edd_tardy",
    "order-sequence-spt|processing_days,due_days",
    "3,1,2;10,10,10|sequence=2,3,1;makespan_days=6.00;mean_flow_days=3.33;"
    "tardy_orders=0;verdict=spt_on_time",
    "3,1,2;2,2,2|mean_flow_days=3.33;tardy_orders=2;verdict=spt_tardy",
    "weighted-sequence-wspt|processing_days,due_days,weights",
    "2,3,1;4,5,2;1,2,3|sequence=3,2,1;makespan_days=6.00;weighted_flow_days=17.00;"
    "weighted_tardiness_days=2.00;tardy_orders=1;verdict=wspt_tardy",
    "2,3,1;10,10,10;1,2,3|weighted_tardiness_days=0.00;verdict=wspt_on_time",
    "changeover-aware-loading|order_minutes,changeover_minutes,setups,available_minutes",
    "300,240,180;30;3;800|orders=3;production_minutes=720.00;changeover_minutes_total=90.00;"
    "load_minutes=810.00;load_pct=101.25;spare_minutes=-10.00;verdict=changeover_overloaded",
    "300,240;30;1;800|load_minutes=570.00;load_pct=71.25;verdict=changeover_covered",
    "bottleneck-drum-pace|station_rates,demand_pieces,days",
    "500,420,600;2500;5|stations=3;drum_station=2;drum_rate_per_day=420.00;"
    "output_pieces=2100.00;required_rate_per_day=500.00;shortfall_pieces=400.00;"
    "verdict=drum_short",
    "500,420,600;2000;5|shortfall_pieces=0.00;verdict=drum_covered",
    "overtime-backlog-clearance|backlog_pieces,daily_output,available_days,"
    "overtime_pieces_per_hour",
    "6000;500;10;40|normal_output_pieces=5000;gap_pieces=1000;overtime_hours=25.00;"
    "whole_overtime_hours=25;overtime_hours_per_day=2.50;verdict=overtime_needed",
    "9000;500;10;40|gap_pieces=4000;overtime_hours_per_day=10.00;verdict=overtime_excessive",
    "multi-line-load-split|line_capacities,total_minutes",
    "480,360,240;900|lines=3;capacity_minutes=1080.00;shares_minutes=400.00,300.00,200.00;"
    "load_pct=83.33;spare_minutes=180.00;verdict=split_covered",
    "480,360;900|load_pct=107.14;spare_minutes=-60.00;verdict=split_overloaded",
    "ramp-capacity-plan|base_daily_pieces,ramp_bp,weeks,target_pieces,working_days_per_week",
    "100;1000;4;2300;5|weeks=4;final_daily_pieces=133.10;total_output_pieces=2320.50;"
    "target_reached_week=4;shortfall_pieces=0.00;verdict=ramp_reaches",
    "100;1000;4;3000;5|total_output_pieces=2320.50;target_reached_week=0;"
    "shortfall_pieces=679.50;verdict=ramp_short",
)

CAPACITY_REFUSALS = refusal_rows(
    "line-loading-horizon|booked_minutes=400,520;available_minutes=480|length_mismatch",
    "capacity-backlog-carryover|demand_pieces=1200,900;weekly_capacity=0",
    "order-sequence-edd|processing_days=3,0;due_days=5,4",
    "order-sequence-spt|processing_days=3,1;due_days=5|length_mismatch",
    "weighted-sequence-wspt|processing_days=2,3;due_days=4,5;weights=1,0",
    "changeover-aware-loading|order_minutes=300,240;changeover_minutes=30;setups=3;"
    "available_minutes=800",
    "bottleneck-drum-pace|station_rates=500,0;demand_pieces=100;days=2",
    "overtime-backlog-clearance|backlog_pieces=100;daily_output=0;available_days=2;"
    "overtime_pieces_per_hour=10",
    "multi-line-load-split|line_capacities=480,0;total_minutes=100",
    "ramp-capacity-plan|base_daily_pieces=100;ramp_bp=1000;weeks=4;target_pieces=100;"
    "working_days_per_week=8",
)


@calc_cases(CAPACITY_CASES, group="planning")
def test_capacity_loading_cases() -> None:
    pass


@calc_refusals(CAPACITY_REFUSALS)
def test_capacity_loading_refusals() -> None:
    pass
