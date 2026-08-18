"""Exact outcomes for capacity-model calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

CAPACITY_CASES = calc_rows(
    # 4/hour at 10 minutes is 2/3 utilisation; mean wait is two
    # service times, mean time in system three.
    "mm1-queue|arrivals_per_hour,service_minutes",
    "4;10|utilisation_pct=66.67;mean_wait_minutes=20.00;mean_time_in_system_minutes=30.00;"
    "mean_queue_length=1.3333;verdict=queue_ok",
    "5.4;10|verdict=queue_risk",
    "littles-law-check|wip_pieces,throughput_per_day,stated_lead_days",
    "5000;500;7|implied_lead_days=10.00;gap_days=3.00;wip_excess_pieces=1500.00;"
    "verdict=lead_time_understated",
    "5000;500;10|verdict=lead_time_honest",
    # 25 operators x 480 x 2 shifts x 6 days at 80% over 12.5 SMV.
    "shift-pattern-capacity|operators,shift_minutes,shifts,days_per_week,efficiency_bp,smv_minutes",
    "25;480;2;6;8000;12.5|attended_minutes_week=144000;pieces_per_week=9216.00;"
    "pieces_per_day=1536.00;verdict=two_shift",
    "learning-adjusted-output|first_unit_minutes,learning_bp,units",
    "20;8000;1000|learning_exponent=-0.3219;last_unit_minutes=2.1639;cumulative_minutes=3191.32;"
    "verdict=learning_costly",
    "12.5;10000;100|cumulative_minutes=1250.00;verdict=near_mature",
    # 25 needed at 8% absence: roster 30 covers 97.07% of days.
    "absenteeism-staffing-buffer|operators_needed,absenteeism_bp",
    "25;800|roster_operators=30;buffer_operators=5;coverage_probability=0.9707;"
    "verdict=buffer_needed",
    # Mean lead demand 3; stock 6 covers 96.65% of lead times.
    "poisson-spares|failures_per_month,lead_months",
    "2;1.5|mean_lead_demand=3.0000;stock_units=6;coverage_probability=0.9665;verdict=stock_buffer",
    "bottleneck-buffer-days|bottleneck_per_day,upstream_per_day,variability_bp",
    "500;600;2000|surplus_ratio=0.2000;buffer_days=1.00;buffer_pieces=500;verdict=buffer_lean",
    "500;510;2000|verdict=buffer_large",
    # Cost 5,000,000c, margin 40,000c/day, 30 ramp days at 60%:
    # ramp earns 720,000c, remaining 4,280,000c takes 107 days.
    "replication-payback|line_cost_cents,daily_margin_cents",
    "5000000;40000|ramp_earnings_cents=720000;payback_days=137.00;naive_payback_days=125.00;"
    "ramp_cost_days=12.00;verdict=fast_payback",
    "20000000;40000|verdict=slow_payback",
    # One needed, half absent, three-quarter service: roster two
    # covers exactly 3/4, so the boundary itself must satisfy the
    # service level rather than rounding below it.
    "absenteeism-staffing-buffer|operators_needed,absenteeism_bp,service_bp",
    "1;5000;7500|roster_operators=2;coverage_probability=0.7500",
)

CAPACITY_REFUSALS = refusal_rows(
    "mm1-queue|arrivals_per_hour=6;service_minutes=10|queue_unstable",
    "shift-pattern-capacity|operators=25;shift_minutes=480;shifts=4;days_per_week=6;"
    "efficiency_bp=8000;smv_minutes=12.5",
    "shift-pattern-capacity|operators=25;shift_minutes=480;shifts=2;days_per_week=6;"
    "efficiency_bp=0;smv_minutes=12.5",
    "absenteeism-staffing-buffer|operators_needed=25;absenteeism_bp=0",
    "poisson-spares|failures_per_month=2;lead_months=1.5;service_bp=10000",
    "bottleneck-buffer-days|bottleneck_per_day=500;upstream_per_day=480|"
    "upstream_starves_bottleneck",
)


@calc_cases(CAPACITY_CASES, group="planning")
def test_capacity_model_cases() -> None:
    pass


@calc_refusals(CAPACITY_REFUSALS)
def test_capacity_model_refusals() -> None:
    pass
