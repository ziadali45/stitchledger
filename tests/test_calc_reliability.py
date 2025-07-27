"""Exact outcomes for reliability calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

RELIABILITY_CASES = (
    calc_table(
        "oee-score",
        ("planned_minutes", "downtime_minutes", "ideal_pieces", "actual_pieces", "good_pieces"),
        [
            (
                ("480", "48", "1000", "810", "783"),
                {
                    "availability_pct": "90.00",
                    "performance_pct": "81.00",
                    "quality_pct": "96.67",
                    "oee_pct": "70.47",
                    "binding_loss": "performance",
                    "verdict": "improvement_headroom",
                },
            ),
            (
                ("480", "0", "1000", "950", "931"),
                {
                    "availability_pct": "100.00",
                    "performance_pct": "95.00",
                    "quality_pct": "98.00",
                    "oee_pct": "93.10",
                    "binding_loss": "performance",
                    "verdict": "world_class",
                },
            ),
            (("480", "480", "1000", "0", "0"), {"oee_pct": "0.00", "binding_loss": "availability"}),
        ],
    )
    + calc_table(
        "downtime-cost",
        (
            "downtime_hours",
            "bottleneck_pieces_per_hour",
            "contribution_cents_per_piece",
            "repair_cost_cents",
        ),
        [
            (
                ("2.5", "120", "85", "5000"),
                {
                    "lost_pieces": "300",
                    "lost_contribution_cents": "25500",
                    "total_downtime_cost_cents": "30500",
                    "cost_per_hour_cents": "12200",
                    "verdict": "contribution_dominates",
                },
            ),
            (
                ("1", "10", "50", "10000"),
                {
                    "lost_contribution_cents": "500",
                    "total_downtime_cost_cents": "10500",
                    "verdict": "repair_dominates",
                },
            ),
        ],
    )
    + calc_table(
        "spare-parts-stock",
        ("usage_per_month", "lead_time_months", "safety_stock", "unit_cost_cents"),
        [
            (
                ("12.5", "1.6", "5", "250"),
                {
                    "reorder_point_units": 25,
                    "max_stock_units": 38,
                    "stock_value_cents": 9500,
                    "months_of_cover_at_max": "3.00",
                    "verdict": "buffered_bin",
                },
            ),
            (
                ("4", "0.5", None, "100"),
                {
                    "reorder_point_units": 2,
                    "max_stock_units": 6,
                    "stock_value_cents": 600,
                    "months_of_cover_at_max": "1.50",
                    "verdict": "lean_bin",
                },
            ),
        ],
    )
    + calc_table(
        "maintenance-backlog-weeks",
        ("backlog_hours", "crew_hours_per_week", "target_weeks"),
        [
            (
                ("120", "40", "2"),
                {
                    "backlog_weeks": "3.00",
                    "required_crew_hours_per_week": "60.00",
                    "extra_crew_hours_per_week": "20.00",
                    "verdict": "backlog_exceeds_target",
                },
            ),
            (
                ("30", None, None),
                {
                    "backlog_weeks": "0.75",
                    "required_crew_hours_per_week": "15.00",
                    "extra_crew_hours_per_week": "0.00",
                    "verdict": "backlog_controlled",
                },
            ),
        ],
    )
    + calc_table(
        "replacement-payback",
        (
            "new_machine_cost_cents",
            "annual_downtime_hours",
            "downtime_cost_cents_per_hour",
            "annual_repair_cents",
        ),
        [
            (
                ("1200000", "40", "5000", "100000"),
                {
                    "annual_saving_cents": "300000",
                    "payback_years": "4.00",
                    "five_year_net_cents": "300000",
                    "verdict": "keep_repairing",
                },
            ),
            (
                ("600000", "40", "5000", "100000"),
                {"payback_years": "2.00", "five_year_net_cents": "900000", "verdict": "replace"},
            ),
        ],
    )
    + calc_table(
        "criticality-score",
        ("breakdowns_per_year", "downtime_hours_per_breakdown", "line_stop_bp"),
        [
            (
                ("12", "10", "7500"),
                {
                    "gross_downtime_hours": "120.00",
                    "expected_line_stop_hours": "90.00",
                    "band": "major",
                    "verdict": "major",
                },
            ),
            (("20", "8", None), {"expected_line_stop_hours": "160.00", "band": "critical"}),
            (
                ("4", "5", "5000"),
                {
                    "gross_downtime_hours": "20.00",
                    "expected_line_stop_hours": "10.00",
                    "band": "minor",
                },
            ),
        ],
    )
)


@calc_cases(RELIABILITY_CASES, "production")
def test_reliability_calculator_exact_outcomes() -> None:
    pass


RELIABILITY_REFUSALS = [
    (
        "oee-score",
        {
            "planned_minutes": "480",
            "downtime_minutes": "481",
            "ideal_pieces": "1000",
            "actual_pieces": "10",
            "good_pieces": "10",
        },
        "bad_downtime",
    ),
    (
        "oee-score",
        {
            "planned_minutes": "480",
            "downtime_minutes": "0",
            "ideal_pieces": "1000",
            "actual_pieces": "10",
            "good_pieces": "11",
        },
        "bad_counts",
    ),
    (
        "downtime-cost",
        {
            "downtime_hours": "0",
            "bottleneck_pieces_per_hour": "120",
            "contribution_cents_per_piece": "85",
        },
    ),
    (
        "replacement-payback",
        {
            "new_machine_cost_cents": "600000",
            "annual_downtime_hours": "0",
            "downtime_cost_cents_per_hour": "5000",
        },
        "no_saving",
    ),
]


@calc_refusals(RELIABILITY_REFUSALS)
def test_reliability_calculator_refusals() -> None:
    pass
