"""Exact outcomes for operations-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_bundle_flow_time_bottleneck_paces_line() -> None:
    flow_case = {"stage_minutes": "30,45,20", "stations": "2,3,1", "bundles": "40"}
    flow_outcome = run_calc("bundle-flow-time", flow_case)
    assert flow_outcome["stages"] == 3
    assert flow_outcome["bottleneck_stage_index"] == 2
    assert str(flow_outcome["bottleneck_cycle_minutes"]) == "20.0000"
    assert str(flow_outcome["first_bundle_minutes"]) == "95.00"
    assert str(flow_outcome["makespan_minutes"]) == "875.00"
    assert str(flow_outcome["throughput_bundles_per_hour"]) == "3.00"
    assert flow_outcome["verdict"] == "flow_balanced"
    skewed_outcome = run_calc(
        "bundle-flow-time", {"stage_minutes": "10,90,10", "stations": "1,1,1", "bundles": "10"}
    )
    assert skewed_outcome["verdict"] == "stage_imbalanced"
    assert_calc_refusal("bundle-flow-time", {**flow_case, "stations": "2,3"}, "length_mismatch")


def test_sewing_line_ramp_plan_cumulative_output() -> None:
    ramp_case = {
        "target_daily_pieces": "1200",
        "start_efficiency_bp": "5500",
        "daily_gain_bp": "600",
        "days": "10",
    }
    ramp_outcome = run_calc("sewing-line-ramp-plan", ramp_case)
    assert ramp_outcome["cumulative_pieces"] == 8700
    assert ramp_outcome["steady_target_pieces"] == 12000
    assert ramp_outcome["ramp_loss_pieces"] == 3301
    assert str(ramp_outcome["average_efficiency_pct"]) == "72.49"
    assert str(ramp_outcome["final_efficiency_pct"]) == "92.92"
    assert ramp_outcome["target_reached_day"] == 0
    assert ramp_outcome["verdict"] == "still_ramping"
    fast_outcome = run_calc("sewing-line-ramp-plan", {**ramp_case, "daily_gain_bp": "2000"})
    assert fast_outcome["verdict"] == "ramp_complete"
    assert fast_outcome["target_reached_day"] == 5


def test_press_capacity_plan_shifts_round_up() -> None:
    press_case = {"pieces": "9000", "cycle_seconds": "24", "stations": "6", "efficiency_bp": "8500"}
    press_outcome = run_calc("press-capacity-plan", press_case)
    assert str(press_outcome["pieces_per_hour"]) == "765.00"
    assert str(press_outcome["required_hours"]) == "11.7647"
    assert press_outcome["shifts"] == 2
    assert press_outcome["capacity_pieces"] == 12240
    assert str(press_outcome["shift_utilisation_pct"]) == "73.53"
    assert press_outcome["verdict"] == "press_overtime"
    small_outcome = run_calc("press-capacity-plan", {**press_case, "pieces": "5000"})
    assert small_outcome["shifts"] == 1
    assert small_outcome["verdict"] == "press_within_shift"


def test_finishing_line_balance_overloaded_operations() -> None:
    balance_case = {
        "operation_minutes": "1.2,0.8,2.4,0.6",
        "operators": "2,1,3,1",
        "target_pitch_minutes": "0.75",
    }
    balance_outcome = run_calc("finishing-line-balance", balance_case)
    assert balance_outcome["operations"] == 4
    assert balance_outcome["total_operators"] == 7
    assert str(balance_outcome["labour_minutes_per_piece"]) == "5.0000"
    assert balance_outcome["bottleneck_operation_index"] == 1
    assert str(balance_outcome["bottleneck_pitch_minutes"]) == "0.8000"
    assert balance_outcome["overloaded_operations"] == "1,2"
    assert str(balance_outcome["pieces_per_hour_at_bottleneck"]) == "75.00"
    assert balance_outcome["verdict"] == "finishing_overloaded"
    staffed_outcome = run_calc("finishing-line-balance", {**balance_case, "operators": "2,2,4,1"})
    assert staffed_outcome["verdict"] == "finishing_balanced"
    assert staffed_outcome["overloaded_operations"] == ""
