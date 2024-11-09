"""Exact outcomes for capacity-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_mm1_queue_wait_at_two_thirds_utilisation() -> None:
    # 4/hour at 10 minutes is 2/3 utilisation; mean wait is two
    # service times, mean time in system three.
    result = run_calc("mm1-queue", {"arrivals_per_hour": "4", "service_minutes": "10"})
    assert str(result["utilisation_pct"]) == "66.67"
    assert str(result["mean_wait_minutes"]) == "20.00"
    assert str(result["mean_time_in_system_minutes"]) == "30.00"
    assert str(result["mean_queue_length"]) == "1.3333"
    assert result["verdict"] == "queue_ok"
    hot = run_calc("mm1-queue", {"arrivals_per_hour": "5.4", "service_minutes": "10"})
    assert hot["verdict"] == "queue_risk"
    unstable = {"arrivals_per_hour": "6", "service_minutes": "10"}
    assert_calc_refusal("mm1-queue", unstable, "queue_unstable")


def test_littles_law_check_names_understated_lead() -> None:
    params = {"wip_pieces": "5000", "throughput_per_day": "500", "stated_lead_days": "7"}
    result = run_calc("littles-law-check", params)
    assert str(result["implied_lead_days"]) == "10.00"
    assert str(result["gap_days"]) == "3.00"
    assert str(result["wip_excess_pieces"]) == "1500.00"
    assert result["verdict"] == "lead_time_understated"
    honest = run_calc("littles-law-check", {**params, "stated_lead_days": "10"})
    assert honest["verdict"] == "lead_time_honest"


def test_shift_pattern_capacity_two_shifts() -> None:
    # 25 operators x 480 x 2 shifts x 6 days at 80% over 12.5 SMV.
    params = {
        "operators": "25",
        "shift_minutes": "480",
        "shifts": "2",
        "days_per_week": "6",
        "efficiency_bp": "8000",
        "smv_minutes": "12.5",
    }
    result = run_calc("shift-pattern-capacity", params)
    assert result["attended_minutes_week"] == 144000
    assert str(result["pieces_per_week"]) == "9216.00"
    assert str(result["pieces_per_day"]) == "1536.00"
    assert result["verdict"] == "two_shift"
    assert_calc_refusal("shift-pattern-capacity", {**params, "shifts": "4"}, "out_of_range")
    assert_calc_refusal("shift-pattern-capacity", {**params, "efficiency_bp": "0"}, "out_of_range")


def test_learning_adjusted_output_eighty_percent_curve() -> None:
    params = {"first_unit_minutes": "20", "learning_bp": "8000", "units": "1000"}
    result = run_calc("learning-adjusted-output", params)
    assert str(result["learning_exponent"]) == "-0.3219"
    assert str(result["last_unit_minutes"]) == "2.1639"
    assert str(result["cumulative_minutes"]) == "3191.32"
    assert result["verdict"] == "learning_costly"
    flat = run_calc(
        "learning-adjusted-output",
        {"first_unit_minutes": "12.5", "learning_bp": "10000", "units": "100"},
    )
    assert str(flat["cumulative_minutes"]) == "1250.00"
    assert flat["verdict"] == "near_mature"
