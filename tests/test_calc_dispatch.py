"""Exact outcomes for the dispatch calculators."""

from __future__ import annotations

import pytest
from tests.conftest import refused_call

from stitchledger.engine import run_calc

CASES = [
    (
        "critical-ratio",
        {"days_left": "2", "remaining_minutes": "12500", "daily_capacity_minutes": "9600"},
        {"work_days": "1.302", "critical_ratio": "1.536", "state": "feasible"},
    ),
    (
        "critical-ratio",
        {"days_left": "1", "remaining_minutes": "12500", "daily_capacity_minutes": "9600"},
        {"work_days": "1.302", "critical_ratio": "0.768", "state": "expedite"},
    ),
    (
        "critical-ratio",
        {"days_left": "1.2", "remaining_minutes": "9600", "daily_capacity_minutes": "9600"},
        {"work_days": "1.000", "critical_ratio": "1.200", "state": "tight"},
    ),
    (
        "critical-ratio",
        # Zero days left with work remaining is the expedite boundary;
        # overdue (negative) is a domain state, not a calculator input.
        {"days_left": "0", "remaining_minutes": "9600", "daily_capacity_minutes": "9600"},
        {"critical_ratio": "0.000", "state": "expedite"},
    ),
    (
        "kanban-cards",
        {"daily_demand": "200", "lead_days": "2.5", "container_qty": "50"},
        {"demand_to_cover": "550.00", "cards": 11, "max_inventory": 550},
    ),
    (
        "kanban-cards",
        {"daily_demand": "180", "lead_days": "3", "safety_bp": "0", "container_qty": "40"},
        # 540 pieces of cover in containers of 40 needs 14 cards.
        {"demand_to_cover": "540.00", "cards": 14, "max_inventory": 560},
    ),
    (
        "conwip-limit",
        {"throughput_per_day": "400", "flow_days": "3.5"},
        {"exact_wip": "1540.00", "wip_cap_pieces": 1540, "flow_days": "3.50"},
    ),
    (
        "conwip-limit",
        {"throughput_per_day": "333", "flow_days": "2", "buffer_bp": "0"},
        {"exact_wip": "666.00", "wip_cap_pieces": 666},
    ),
    (
        "conwip-limit",
        {"throughput_per_day": "100", "flow_days": "1.005", "buffer_bp": "0"},
        {"exact_wip": "100.50", "wip_cap_pieces": 101},
    ),
    (
        "heijunka-mix",
        {"style_a_share_bp": "5000", "style_b_share_bp": "3000", "daily_pieces": "1000"},
        {
            "style_a_pieces": 500,
            "style_b_pieces": 300,
            "other_pieces": 200,
            "style_a_interval_minutes": "0.96",
            "style_b_interval_minutes": "1.60",
        },
    ),
    (
        "heijunka-mix",
        {"style_a_share_bp": "3333", "style_b_share_bp": "3333", "daily_pieces": "100"},
        # Exact shares 33.33 / 33.33 / 33.34: the largest remainder
        # (other) takes the hundredth piece, total stays 100.
        {"style_a_pieces": 33, "style_b_pieces": 33, "other_pieces": 34},
    ),
    (
        "heijunka-mix",
        {"style_a_share_bp": "10000", "style_b_share_bp": "0", "daily_pieces": "480"},
        {
            "style_a_pieces": 480,
            "style_b_pieces": 0,
            "other_pieces": 0,
            "style_a_interval_minutes": "1.00",
            "style_b_interval_minutes": None,
        },
    ),
    (
        "changeover-sequence",
        {"styles": "4", "changeover_minutes": "45", "available_minutes": "480"},
        {
            "switches": 3,
            "changeover_minutes_total": "135.00",
            "sewing_minutes_left": "345.00",
            "changeover_share_pct": "28.12",
            "verdict": "feasible",
        },
    ),
    (
        "changeover-sequence",
        {
            "styles": "4",
            "changeover_minutes": "45",
            "available_minutes": "480",
            "runs_per_style": "2",
        },
        {"switches": 7, "changeover_minutes_total": "315.00", "sewing_minutes_left": "165.00"},
    ),
    (
        "changeover-sequence",
        {"styles": "10", "changeover_minutes": "60", "available_minutes": "480"},
        {
            "switches": 9,
            "changeover_minutes_total": "540.00",
            "sewing_minutes_left": "-60.00",
            "changeover_share_pct": "112.50",
            "verdict": "infeasible",
        },
    ),
    (
        "dispatch-tardiness",
        {
            "job_a_minutes": "19200",
            "job_a_due_days": "1",
            "job_b_minutes": "9600",
            "job_b_due_days": "3",
            "daily_capacity_minutes": "9600",
        },
        # A first: A finishes day 2 (1 late), B day 3 (on time).
        # B first: B day 1, A day 3 (2 late). A first wins.
        {
            "a_first_tardiness_days": "1.000",
            "b_first_tardiness_days": "2.000",
            "better_sequence": "a_first",
        },
    ),
    (
        "dispatch-tardiness",
        {
            "job_a_minutes": "9600",
            "job_a_due_days": "3",
            "job_b_minutes": "19200",
            "job_b_due_days": "1",
            "daily_capacity_minutes": "9600",
        },
        {
            "a_first_tardiness_days": "2.000",
            "b_first_tardiness_days": "1.000",
            "better_sequence": "b_first",
        },
    ),
    (
        "dispatch-tardiness",
        {
            "job_a_minutes": "9600",
            "job_a_due_days": "2",
            "job_b_minutes": "9600",
            "job_b_due_days": "2",
            "daily_capacity_minutes": "9600",
        },
        {
            "a_first_tardiness_days": "0.000",
            "b_first_tardiness_days": "0.000",
            "better_sequence": "either",
        },
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_dispatch_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    result = run_calc(name, params)
    assert result["group"] == "planning"
    for key, value in expected.items():
        assert str(result[key]) == str(value), (name, key, result[key])


REFUSALS = [
    (
        "critical-ratio",
        {"days_left": "2", "remaining_minutes": "0", "daily_capacity_minutes": "9600"},
    ),
    (
        "critical-ratio",
        {"days_left": "2", "remaining_minutes": "10", "daily_capacity_minutes": "0"},
    ),
    ("kanban-cards", {"daily_demand": "0", "lead_days": "2", "container_qty": "50"}),
    ("kanban-cards", {"daily_demand": "10", "lead_days": "2", "container_qty": "0"}),
    ("conwip-limit", {"throughput_per_day": "0", "flow_days": "2"}),
    (
        "heijunka-mix",
        {"style_a_share_bp": "6000", "style_b_share_bp": "5000", "daily_pieces": "100"},
    ),
    (
        "changeover-sequence",
        {"styles": "0", "changeover_minutes": "45", "available_minutes": "480"},
    ),
    (
        "dispatch-tardiness",
        {
            "job_a_minutes": "0",
            "job_a_due_days": "1",
            "job_b_minutes": "10",
            "job_b_due_days": "2",
            "daily_capacity_minutes": "9600",
        },
    ),
]


@pytest.mark.parametrize(("name", "params"), REFUSALS)
def test_dispatch_calculator_refusals(name: str, params: dict[str, str]) -> None:
    error = refused_call(run_calc, name, params)
    assert error.exit_code == 2
    assert error.code in ("out_of_range", "share_over_100")
