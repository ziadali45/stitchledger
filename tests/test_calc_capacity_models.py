"""Exact outcomes for capacity-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_mm1_queue_wait_at_two_thirds_utilisation() -> None:
    # 4/hour at 10 minutes is 2/3 utilisation; mean wait is two
    # service times, mean time in system three.
    mm1_queue_result = run_calc("mm1-queue", {"arrivals_per_hour": "4", "service_minutes": "10"})
    assert str(mm1_queue_result["utilisation_pct"]) == "66.67"
    assert str(mm1_queue_result["mean_wait_minutes"]) == "20.00"
    assert str(mm1_queue_result["mean_time_in_system_minutes"]) == "30.00"
    assert str(mm1_queue_result["mean_queue_length"]) == "1.3333"
    assert mm1_queue_result["verdict"] == "queue_ok"
    hot = run_calc("mm1-queue", {"arrivals_per_hour": "5.4", "service_minutes": "10"})
    assert hot["verdict"] == "queue_risk"
    unstable = {"arrivals_per_hour": "6", "service_minutes": "10"}
    assert_calc_refusal("mm1-queue", unstable, "queue_unstable")


def test_littles_law_check_names_understated_lead() -> None:
    littles_law_params = {
        "wip_pieces": "5000",
        "throughput_per_day": "500",
        "stated_lead_days": "7",
    }
    littles_law_result = run_calc("littles-law-check", littles_law_params)
    assert str(littles_law_result["implied_lead_days"]) == "10.00"
    assert str(littles_law_result["gap_days"]) == "3.00"
    assert str(littles_law_result["wip_excess_pieces"]) == "1500.00"
    assert littles_law_result["verdict"] == "lead_time_understated"
    honest = run_calc("littles-law-check", {**littles_law_params, "stated_lead_days": "10"})
    assert honest["verdict"] == "lead_time_honest"


def test_shift_pattern_capacity_two_shifts() -> None:
    # 25 operators x 480 x 2 shifts x 6 days at 80% over 12.5 SMV.
    shift_pattern_params = {
        "operators": "25",
        "shift_minutes": "480",
        "shifts": "2",
        "days_per_week": "6",
        "efficiency_bp": "8000",
        "smv_minutes": "12.5",
    }
    shift_pattern_result = run_calc("shift-pattern-capacity", shift_pattern_params)
    assert shift_pattern_result["attended_minutes_week"] == 144000
    assert str(shift_pattern_result["pieces_per_week"]) == "9216.00"
    assert str(shift_pattern_result["pieces_per_day"]) == "1536.00"
    assert shift_pattern_result["verdict"] == "two_shift"
    assert_calc_refusal("shift-pattern-capacity", {**shift_pattern_params, "shifts": "4"})
    assert_calc_refusal("shift-pattern-capacity", {**shift_pattern_params, "efficiency_bp": "0"})


def test_learning_adjusted_output_eighty_percent_curve() -> None:
    learning_adjusted_params = {"first_unit_minutes": "20", "learning_bp": "8000", "units": "1000"}
    learning_adjusted_result = run_calc("learning-adjusted-output", learning_adjusted_params)
    assert str(learning_adjusted_result["learning_exponent"]) == "-0.3219"
    assert str(learning_adjusted_result["last_unit_minutes"]) == "2.1639"
    assert str(learning_adjusted_result["cumulative_minutes"]) == "3191.32"
    assert learning_adjusted_result["verdict"] == "learning_costly"
    flat = run_calc(
        "learning-adjusted-output",
        {"first_unit_minutes": "12.5", "learning_bp": "10000", "units": "100"},
    )
    assert str(flat["cumulative_minutes"]) == "1250.00"
    assert flat["verdict"] == "near_mature"


def test_absenteeism_staffing_buffer_binomial_coverage() -> None:
    # 25 needed at 8% absence: roster 30 covers 97.07% of days.
    absenteeism_staffing_params = {"operators_needed": "25", "absenteeism_bp": "800"}
    absenteeism_staffing_result = run_calc(
        "absenteeism-staffing-buffer", absenteeism_staffing_params
    )
    assert absenteeism_staffing_result["roster_operators"] == 30
    assert absenteeism_staffing_result["buffer_operators"] == 5
    assert str(absenteeism_staffing_result["coverage_probability"]) == "0.9707"
    assert absenteeism_staffing_result["verdict"] == "buffer_needed"
    assert_calc_refusal(
        "absenteeism-staffing-buffer", {"operators_needed": "25", "absenteeism_bp": "0"}
    )


def test_poisson_spares_service_level_stock() -> None:
    # Mean lead demand 3; stock 6 covers 96.65% of lead times.
    poisson_spares_result = run_calc(
        "poisson-spares", {"failures_per_month": "2", "lead_months": "1.5"}
    )
    assert str(poisson_spares_result["mean_lead_demand"]) == "3.0000"
    assert poisson_spares_result["stock_units"] == 6
    assert str(poisson_spares_result["coverage_probability"]) == "0.9665"
    assert poisson_spares_result["verdict"] == "stock_buffer"
    assert_calc_refusal(
        "poisson-spares", {"failures_per_month": "2", "lead_months": "1.5", "service_bp": "10000"}
    )


def test_bottleneck_buffer_days_and_starvation_refusal() -> None:
    bottleneck_buffer_params = {
        "bottleneck_per_day": "500",
        "upstream_per_day": "600",
        "variability_bp": "2000",
    }
    bottleneck_buffer_result = run_calc("bottleneck-buffer-days", bottleneck_buffer_params)
    assert str(bottleneck_buffer_result["surplus_ratio"]) == "0.2000"
    assert str(bottleneck_buffer_result["buffer_days"]) == "1.00"
    assert bottleneck_buffer_result["buffer_pieces"] == 500
    assert bottleneck_buffer_result["verdict"] == "buffer_lean"
    starved = {"bottleneck_per_day": "500", "upstream_per_day": "480"}
    assert_calc_refusal("bottleneck-buffer-days", starved, "upstream_starves_bottleneck")
    thin_surplus = {
        "bottleneck_per_day": "500",
        "upstream_per_day": "510",
        "variability_bp": "2000",
    }
    assert run_calc("bottleneck-buffer-days", thin_surplus)["verdict"] == "buffer_large"


def test_replication_payback_counts_ramp() -> None:
    # Cost 5,000,000c, margin 40,000c/day, 30 ramp days at 60%:
    # ramp earns 720,000c, remaining 4,280,000c takes 107 days.
    replication_payback_params = {"line_cost_cents": "5000000", "daily_margin_cents": "40000"}
    replication_payback_result = run_calc("replication-payback", replication_payback_params)
    assert replication_payback_result["ramp_earnings_cents"] == 720000
    assert str(replication_payback_result["payback_days"]) == "137.00"
    assert str(replication_payback_result["naive_payback_days"]) == "125.00"
    assert str(replication_payback_result["ramp_cost_days"]) == "12.00"
    assert replication_payback_result["verdict"] == "fast_payback"
    slow = run_calc(
        "replication-payback", {"line_cost_cents": "20000000", "daily_margin_cents": "40000"}
    )
    assert slow["verdict"] == "slow_payback"


def test_binomial_coverage_boundary_is_exact_rational() -> None:
    # One needed, half absent, three-quarter service: roster two
    # covers exactly 3/4, so the boundary itself must satisfy the
    # service level rather than rounding below it.
    params = {"operators_needed": "1", "absenteeism_bp": "5000", "service_bp": "7500"}
    result = run_calc("absenteeism-staffing-buffer", params)
    assert result["roster_operators"] == 2
    assert str(result["coverage_probability"]) == "0.7500"
