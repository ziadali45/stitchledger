"""Exact outcomes for the dispatch calculators."""

from __future__ import annotations

import pytest
from tests.conftest import calc_cases, calc_table, refused_call

from stitchledger.engine import run_calc

DISPATCH_CASES = (
    calc_table(
        "critical-ratio",
        ("days_left", "remaining_minutes", "daily_capacity_minutes"),
        [
            (
                ("2", "12500", "9600"),
                {"work_days": "1.302", "critical_ratio": "1.536", "state": "feasible"},
            ),
            (
                ("1", "12500", "9600"),
                {"work_days": "1.302", "critical_ratio": "0.768", "state": "expedite"},
            ),
            (
                ("1.2", "9600", "9600"),
                {"work_days": "1.000", "critical_ratio": "1.200", "state": "tight"},
            ),
            (("0", "9600", "9600"), {"critical_ratio": "0.000", "state": "expedite"}),
        ],
    )
    + calc_table(
        "kanban-cards",
        ("daily_demand", "lead_days", "container_qty", "safety_bp"),
        [
            (
                ("200", "2.5", "50", None),
                {"demand_to_cover": "550.00", "cards": 11, "max_inventory": 550},
            ),
            (
                ("180", "3", "40", "0"),
                {"demand_to_cover": "540.00", "cards": 14, "max_inventory": 560},
            ),
        ],
    )
    + calc_table(
        "conwip-limit",
        ("throughput_per_day", "flow_days", "buffer_bp"),
        [
            (
                ("400", "3.5", None),
                {"exact_wip": "1540.00", "wip_cap_pieces": 1540, "flow_days": "3.50"},
            ),
            (("333", "2", "0"), {"exact_wip": "666.00", "wip_cap_pieces": 666}),
            (("100", "1.005", "0"), {"exact_wip": "100.50", "wip_cap_pieces": 101}),
        ],
    )
    + calc_table(
        "heijunka-mix",
        ("style_a_share_bp", "style_b_share_bp", "daily_pieces"),
        [
            (
                ("5000", "3000", "1000"),
                {
                    "style_a_pieces": 500,
                    "style_b_pieces": 300,
                    "other_pieces": 200,
                    "style_a_interval_minutes": "0.96",
                    "style_b_interval_minutes": "1.60",
                },
            ),
            (
                ("3333", "3333", "100"),
                {"style_a_pieces": 33, "style_b_pieces": 33, "other_pieces": 34},
            ),
            (
                ("10000", "0", "480"),
                {
                    "style_a_pieces": 480,
                    "style_b_pieces": 0,
                    "other_pieces": 0,
                    "style_a_interval_minutes": "1.00",
                    "style_b_interval_minutes": None,
                },
            ),
        ],
    )
    + calc_table(
        "changeover-sequence",
        ("styles", "changeover_minutes", "available_minutes", "runs_per_style"),
        [
            (
                ("4", "45", "480", None),
                {
                    "switches": 3,
                    "changeover_minutes_total": "135.00",
                    "sewing_minutes_left": "345.00",
                    "changeover_share_pct": "28.12",
                    "verdict": "feasible",
                },
            ),
            (
                ("4", "45", "480", "2"),
                {
                    "switches": 7,
                    "changeover_minutes_total": "315.00",
                    "sewing_minutes_left": "165.00",
                },
            ),
            (
                ("10", "60", "480", None),
                {
                    "switches": 9,
                    "changeover_minutes_total": "540.00",
                    "sewing_minutes_left": "-60.00",
                    "changeover_share_pct": "112.50",
                    "verdict": "infeasible",
                },
            ),
        ],
    )
    + calc_table(
        "dispatch-tardiness",
        (
            "job_a_minutes",
            "job_a_due_days",
            "job_b_minutes",
            "job_b_due_days",
            "daily_capacity_minutes",
        ),
        [
            (
                ("19200", "1", "9600", "3", "9600"),
                {
                    "a_first_tardiness_days": "1.000",
                    "b_first_tardiness_days": "2.000",
                    "better_sequence": "a_first",
                },
            ),
            (
                ("9600", "3", "19200", "1", "9600"),
                {
                    "a_first_tardiness_days": "2.000",
                    "b_first_tardiness_days": "1.000",
                    "better_sequence": "b_first",
                },
            ),
            (
                ("9600", "2", "9600", "2", "9600"),
                {
                    "a_first_tardiness_days": "0.000",
                    "b_first_tardiness_days": "0.000",
                    "better_sequence": "either",
                },
            ),
        ],
    )
)


@calc_cases(DISPATCH_CASES, "planning")
def test_dispatch_calculator_exact_outcomes() -> None:
    pass


DISPATCH_REFUSALS = [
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


@pytest.mark.parametrize(("name", "params"), DISPATCH_REFUSALS)
def test_dispatch_calculator_refusals(name: str, params: dict[str, str]) -> None:
    error = refused_call(run_calc, name, params)
    assert error.exit_code == 2
    assert error.code in ("out_of_range", "share_over_100")
