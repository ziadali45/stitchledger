"""Exact outcomes for schedule-risk calculators."""

from __future__ import annotations

import pytest
from tests.conftest import assert_calc_case, assert_calc_refusal

CASES = [
    (
        # Five days saved, 150,000c premium = 30,000c per day against
        # 40,000c daily penalty avoided.
        "schedule-crashing-cost",
        {
            "normal_duration_days": "20",
            "crash_duration_days": "15",
            "normal_cost_cents": "500000",
            "crash_cost_cents": "650000",
            "late_penalty_cents_per_day": "40000",
        },
        {
            "days_saved": 5,
            "crashing_premium_cents": 150000,
            "cost_slope_cents_per_day": "30000",
            "penalty_avoided_cents": 200000,
            "net_benefit_cents": 50000,
            "verdict": "crash_pays",
        },
    ),
    (
        "schedule-crashing-cost",
        {
            "normal_duration_days": "20",
            "crash_duration_days": "15",
            "normal_cost_cents": "500000",
            "crash_cost_cents": "650000",
            "late_penalty_cents_per_day": "20000",
        },
        {"net_benefit_cents": -50000, "verdict": "do_not_crash"},
    ),
    (
        "schedule-crashing-cost",
        {
            "normal_duration_days": "20",
            "crash_duration_days": "15",
            "normal_cost_cents": "500000",
            "crash_cost_cents": "650000",
            "late_penalty_cents_per_day": "30000",
        },
        {"net_benefit_cents": 0, "verdict": "break_even"},
    ),
    (
        "schedule-crashing-cost",
        {
            "normal_duration_days": "20",
            "crash_duration_days": "15",
            "normal_cost_cents": "500000",
            "crash_cost_cents": "450000",
        },
        {
            "crashing_premium_cents": -50000,
            "cost_slope_cents_per_day": "-10000",
            "verdict": "crash_dominates",
        },
    ),
    (
        # 80% of buffer burned at 40% completion: ratio 2, projected
        # need 20 days against 10 available.
        "buffer-consumption",
        {"total_buffer_days": "10", "buffer_consumed_days": "8", "chain_complete_bp": "4000"},
        {
            "buffer_consumption_pct": "80.00",
            "chain_completion_pct": "40.00",
            "consumption_ratio": "2.0000",
            "remaining_buffer_days": "2.00",
            "projected_buffer_needed_days": "20.00",
            "projected_overrun_days": "10.00",
            "verdict": "buffer_critical",
        },
    ),
    (
        "buffer-consumption",
        {"total_buffer_days": "10", "buffer_consumed_days": "6", "chain_complete_bp": "5000"},
        {
            "consumption_ratio": "1.2000",
            "projected_buffer_needed_days": "12.00",
            "projected_overrun_days": "2.00",
            "verdict": "buffer_watch",
        },
    ),
    (
        "buffer-consumption",
        {"total_buffer_days": "10", "buffer_consumed_days": "3", "chain_complete_bp": "5000"},
        {
            "consumption_ratio": "0.6000",
            "projected_overrun_days": "0.00",
            "verdict": "buffer_healthy",
        },
    ),
    (
        "buffer-consumption",
        {"total_buffer_days": "10", "buffer_consumed_days": "1", "chain_complete_bp": "0"},
        {"chain_completion_pct": "0.00", "verdict": "chain_not_started"},
    ),
    (
        "milestone-risk-score",
        {
            "days_to_ship": "30",
            "open_tasks": "2",
            "overdue_tasks": "0",
            "blocked_tasks": "0",
            "packed_bp": "10000",
        },
        {"score": "100.00", "band": "ready", "verdict": "ready"},
    ),
    (
        # Deductions: overdue 20 + packing shortfall 20% x 20 = 4.
        "milestone-risk-score",
        {
            "days_to_ship": "14",
            "open_tasks": "5",
            "overdue_tasks": "2",
            "blocked_tasks": "0",
            "packed_bp": "8000",
        },
        {"score": "76.00", "band": "watch"},
    ),
    (
        # Deductions: overdue 20 + blocked 15 + packing 10 = 45.
        "milestone-risk-score",
        {
            "days_to_ship": "14",
            "open_tasks": "5",
            "overdue_tasks": "2",
            "blocked_tasks": "1",
            "packed_bp": "5000",
        },
        {"score": "55.00", "band": "at_risk"},
    ),
    (
        # Final-week time deduction adds 10: total 55, score 45.
        "milestone-risk-score",
        {
            "days_to_ship": "5",
            "open_tasks": "6",
            "overdue_tasks": "2",
            "blocked_tasks": "1",
            "packed_bp": "5000",
        },
        {"score": "45.00", "band": "critical"},
    ),
    (
        "amendment-impact-cost",
        {
            "old_quantity": "1000",
            "new_quantity": "1200",
            "unit_price_cents": "625",
            "produced_pieces": "800",
            "stranded_cost_cents_per_piece": "300",
        },
        {
            "delta_pieces": 200,
            "value_delta_cents": 125000,
            "stranded_pieces": 0,
            "net_impact_cents": 125000,
            "verdict": "quantity_increase",
        },
    ),
    (
        "amendment-impact-cost",
        {
            "old_quantity": "1000",
            "new_quantity": "800",
            "unit_price_cents": "625",
            "produced_pieces": "700",
            "stranded_cost_cents_per_piece": "300",
        },
        {
            "delta_pieces": -200,
            "value_delta_cents": -125000,
            "stranded_pieces": 0,
            "verdict": "quantity_reduction_absorbed",
        },
    ),
    (
        # Cut to 800 with 900 produced strands 100 pieces at 300c.
        "amendment-impact-cost",
        {
            "old_quantity": "1000",
            "new_quantity": "800",
            "unit_price_cents": "625",
            "produced_pieces": "900",
            "stranded_cost_cents_per_piece": "300",
        },
        {
            "stranded_pieces": 100,
            "stranded_cost_cents": 30000,
            "net_impact_cents": -155000,
            "verdict": "quantity_cut_strands_production",
        },
    ),
    (
        "amendment-impact-cost",
        {
            "old_quantity": "1000",
            "new_quantity": "1000",
            "unit_price_cents": "625",
            "produced_pieces": "900",
        },
        {"delta_pieces": 0, "net_impact_cents": 0, "verdict": "no_change"},
    ),
    (
        "booking-cutoff-risk",
        {"days_to_cutoff": "10", "remaining_pieces": "400", "daily_packing_pieces": "100"},
        {
            "days_needed": 4,
            "slack_days": 6,
            "required_daily_packing_pieces": 40,
            "verdict": "comfortable",
        },
    ),
    (
        "booking-cutoff-risk",
        {"days_to_cutoff": "5", "remaining_pieces": "400", "daily_packing_pieces": "100"},
        {"days_needed": 4, "slack_days": 1, "verdict": "tight"},
    ),
    (
        "booking-cutoff-risk",
        {"days_to_cutoff": "4", "remaining_pieces": "400", "daily_packing_pieces": "100"},
        {"slack_days": 0, "required_daily_packing_pieces": 100, "verdict": "exactly_tight"},
    ),
    (
        "booking-cutoff-risk",
        {"days_to_cutoff": "2", "remaining_pieces": "400", "daily_packing_pieces": "100"},
        {
            "days_needed": 4,
            "slack_days": -2,
            "required_daily_packing_pieces": 200,
            "verdict": "will_miss_cutoff",
        },
    ),
    (
        "booking-cutoff-risk",
        {"days_to_cutoff": "0", "remaining_pieces": "0", "daily_packing_pieces": "100"},
        {"days_needed": 0, "required_daily_packing_pieces": 0, "verdict": "ready_to_load"},
    ),
    (
        # 95% service z = 1.6449; safety 1.6449 x 3 = 4.93 days.
        "lead-time-variability",
        {"mean_lead_days": "30", "sigma_lead_days": "3", "service_bp": "9500"},
        {
            "service_level_pct": "95.00",
            "z_value": "1.6449",
            "safety_lead_days": "4.93",
            "planned_lead_days": "34.93",
            "variability_ratio": "0.1000",
            "verdict": "stable_lead_time",
        },
    ),
    (
        "lead-time-variability",
        {"mean_lead_days": "30", "sigma_lead_days": "6", "service_bp": "9500"},
        {
            "safety_lead_days": "9.87",
            "planned_lead_days": "39.87",
            "variability_ratio": "0.2000",
            "verdict": "moderate_variability",
        },
    ),
    (
        "lead-time-variability",
        {"mean_lead_days": "20", "sigma_lead_days": "10", "service_bp": "9900"},
        {
            "z_value": "2.3263",
            "safety_lead_days": "23.26",
            "planned_lead_days": "43.26",
            "variability_ratio": "0.5000",
            "verdict": "high_variability",
        },
    ),
    (
        "lead-time-variability",
        {"mean_lead_days": "30", "sigma_lead_days": "3", "service_bp": "9000"},
        {"z_value": "1.2816", "safety_lead_days": "3.84", "planned_lead_days": "33.84"},
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_schedule_risk_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    assert_calc_case(name, params, expected, "planning")


REFUSALS = [
    (
        "schedule-crashing-cost",
        {
            "normal_duration_days": "15",
            "crash_duration_days": "15",
            "normal_cost_cents": "500000",
            "crash_cost_cents": "650000",
        },
        "bad_duration",
    ),
    (
        "buffer-consumption",
        {"total_buffer_days": "10", "buffer_consumed_days": "11", "chain_complete_bp": "4000"},
        "buffer_exhausted",
    ),
    (
        "milestone-risk-score",
        {
            "days_to_ship": "14",
            "open_tasks": "2",
            "overdue_tasks": "3",
            "blocked_tasks": "0",
            "packed_bp": "8000",
        },
        "bad_task_counts",
    ),
    (
        "amendment-impact-cost",
        {"old_quantity": "0", "new_quantity": "800", "unit_price_cents": "625"},
        "out_of_range",
    ),
    (
        "booking-cutoff-risk",
        {"days_to_cutoff": "5", "remaining_pieces": "400", "daily_packing_pieces": "0"},
        "out_of_range",
    ),
    (
        "lead-time-variability",
        {"mean_lead_days": "30", "sigma_lead_days": "3", "service_bp": "5000"},
        "bad_service_level",
    ),
    (
        "lead-time-variability",
        {"mean_lead_days": "30", "sigma_lead_days": "3", "service_bp": "10000"},
        "bad_service_level",
    ),
]


@pytest.mark.parametrize(("name", "params", "code"), REFUSALS)
def test_schedule_risk_calculator_refusals(name: str, params: dict[str, str], code: str) -> None:
    assert_calc_refusal(name, params, code)
