"""Exact outcomes for schedule-risk calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

SCHEDULE_RISK_CASES = (
    calc_table(
        "schedule-crashing-cost",
        (
            "normal_duration_days",
            "crash_duration_days",
            "normal_cost_cents",
            "crash_cost_cents",
            "late_penalty_cents_per_day",
        ),
        [
            (
                ("20", "15", "500000", "650000", "40000"),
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
                ("20", "15", "500000", "650000", "20000"),
                {"net_benefit_cents": -50000, "verdict": "do_not_crash"},
            ),
            (
                ("20", "15", "500000", "650000", "30000"),
                {"net_benefit_cents": 0, "verdict": "break_even"},
            ),
            (
                ("20", "15", "500000", "450000", None),
                {
                    "crashing_premium_cents": -50000,
                    "cost_slope_cents_per_day": "-10000",
                    "verdict": "crash_dominates",
                },
            ),
        ],
    )
    + calc_table(
        "buffer-consumption",
        ("total_buffer_days", "buffer_consumed_days", "chain_complete_bp"),
        [
            (
                ("10", "8", "4000"),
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
                ("10", "6", "5000"),
                {
                    "consumption_ratio": "1.2000",
                    "projected_buffer_needed_days": "12.00",
                    "projected_overrun_days": "2.00",
                    "verdict": "buffer_watch",
                },
            ),
            (
                ("10", "3", "5000"),
                {
                    "consumption_ratio": "0.6000",
                    "projected_overrun_days": "0.00",
                    "verdict": "buffer_healthy",
                },
            ),
            (("10", "1", "0"), {"chain_completion_pct": "0.00", "verdict": "chain_not_started"}),
        ],
    )
    + calc_table(
        "milestone-risk-score",
        ("days_to_ship", "open_tasks", "overdue_tasks", "blocked_tasks", "packed_bp"),
        [
            (
                ("30", "2", "0", "0", "10000"),
                {"score": "100.00", "band": "ready", "verdict": "ready"},
            ),
            (("14", "5", "2", "0", "8000"), {"score": "76.00", "band": "watch"}),
            (("14", "5", "2", "1", "5000"), {"score": "55.00", "band": "at_risk"}),
            (("5", "6", "2", "1", "5000"), {"score": "45.00", "band": "critical"}),
        ],
    )
    + calc_table(
        "amendment-impact-cost",
        (
            "old_quantity",
            "new_quantity",
            "unit_price_cents",
            "produced_pieces",
            "stranded_cost_cents_per_piece",
        ),
        [
            (
                ("1000", "1200", "625", "800", "300"),
                {
                    "delta_pieces": 200,
                    "value_delta_cents": 125000,
                    "stranded_pieces": 0,
                    "net_impact_cents": 125000,
                    "verdict": "quantity_increase",
                },
            ),
            (
                ("1000", "800", "625", "700", "300"),
                {
                    "delta_pieces": -200,
                    "value_delta_cents": -125000,
                    "stranded_pieces": 0,
                    "verdict": "quantity_reduction_absorbed",
                },
            ),
            (
                ("1000", "800", "625", "900", "300"),
                {
                    "stranded_pieces": 100,
                    "stranded_cost_cents": 30000,
                    "net_impact_cents": -155000,
                    "verdict": "quantity_cut_strands_production",
                },
            ),
            (
                ("1000", "1000", "625", "900", None),
                {"delta_pieces": 0, "net_impact_cents": 0, "verdict": "no_change"},
            ),
        ],
    )
    + calc_table(
        "booking-cutoff-risk",
        ("days_to_cutoff", "remaining_pieces", "daily_packing_pieces"),
        [
            (
                ("10", "400", "100"),
                {
                    "days_needed": 4,
                    "slack_days": 6,
                    "required_daily_packing_pieces": 40,
                    "verdict": "comfortable",
                },
            ),
            (("5", "400", "100"), {"days_needed": 4, "slack_days": 1, "verdict": "tight"}),
            (
                ("4", "400", "100"),
                {"slack_days": 0, "required_daily_packing_pieces": 100, "verdict": "exactly_tight"},
            ),
            (
                ("2", "400", "100"),
                {
                    "days_needed": 4,
                    "slack_days": -2,
                    "required_daily_packing_pieces": 200,
                    "verdict": "will_miss_cutoff",
                },
            ),
            (
                ("0", "0", "100"),
                {"days_needed": 0, "required_daily_packing_pieces": 0, "verdict": "ready_to_load"},
            ),
        ],
    )
    + calc_table(
        "lead-time-variability",
        ("mean_lead_days", "sigma_lead_days", "service_bp"),
        [
            (
                ("30", "3", "9500"),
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
                ("30", "6", "9500"),
                {
                    "safety_lead_days": "9.87",
                    "planned_lead_days": "39.87",
                    "variability_ratio": "0.2000",
                    "verdict": "moderate_variability",
                },
            ),
            (
                ("20", "10", "9900"),
                {
                    "z_value": "2.3263",
                    "safety_lead_days": "23.26",
                    "planned_lead_days": "43.26",
                    "variability_ratio": "0.5000",
                    "verdict": "high_variability",
                },
            ),
            (
                ("30", "3", "9000"),
                {"z_value": "1.2816", "safety_lead_days": "3.84", "planned_lead_days": "33.84"},
            ),
        ],
    )
)


@calc_cases(SCHEDULE_RISK_CASES, "planning")
def test_schedule_risk_calculator_exact_outcomes() -> None:
    pass


SCHEDULE_RISK_REFUSALS = [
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
    ),
    (
        "booking-cutoff-risk",
        {"days_to_cutoff": "5", "remaining_pieces": "400", "daily_packing_pieces": "0"},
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


@calc_refusals(SCHEDULE_RISK_REFUSALS)
def test_schedule_risk_calculator_refusals() -> None:
    pass
