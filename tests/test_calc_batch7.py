"""Seventh calculator batch: exact values."""

from __future__ import annotations

from decimal import Decimal

from stitchledger.engine import list_calcs, run_calc


def test_registry_totals() -> None:
    assert list_calcs()["total"] == 175
    for group, total in (("production", 46), ("quality", 41), ("finance", 42), ("planning", 46)):
        assert list_calcs(group)["total"] == total


def test_roll_yield_and_throughput() -> None:
    result = run_calc(
        "fabric-roll-yield",
        {
            "roll_length_m": "1500",
            "defect_bp": 200,
            "remnant_m": "10",
            "consumption_m_per_garment": "1.2",
        },
    )
    assert result["usable_m"] == Decimal("1460.00")
    assert result["garments"] == 1216
    assert result["yield_pct"] == Decimal("97.33")
    throughput = run_calc(
        "inspection-throughput", {"sample_size": 315, "pieces_per_hour": "60", "window_hours": "4"}
    )
    assert throughput["inspector_hours"] == Decimal("5.25")
    assert throughput["inspectors_needed"] == 2
    assert throughput["utilisation_pct"] == Decimal("65.62")


def test_contribution_and_safety() -> None:
    result = run_calc(
        "contribution-per-minute",
        {
            "price_cents": 625,
            "variable_cost_cents": 490,
            "smv_minutes": "12.5",
            "fixed_cost_cents_per_day": 500000,
        },
    )
    assert result["contribution_cents"] == 135
    assert result["contribution_per_minute_cents"] == Decimal("10.80")
    assert result["break_even_minutes_per_day"] == 46297
    safety = run_calc(
        "margin-of-safety", {"actual_pieces": 12000, "break_even_pieces": 9000, "price_cents": 625}
    )
    assert safety["buffer_pieces"] == 3000
    assert safety["buffer_pct"] == Decimal("25.00")
    assert safety["buffer_revenue_cents"] == 1875000
    assert safety["verdict"] == "safe"
    below = run_calc(
        "margin-of-safety", {"actual_pieces": 8000, "break_even_pieces": 9000, "price_cents": 625}
    )
    assert below["verdict"] == "below_break_even"


def test_window_and_lead_risk() -> None:
    window = run_calc(
        "shipment-window",
        {
            "window_start_day": 100,
            "window_end_day": 114,
            "transit_min_days": 24,
            "transit_max_days": 30,
        },
    )
    assert window["earliest_ship_day"] == 76
    assert window["latest_ship_day"] == 84
    assert window["ship_window_days"] == 8
    assert window["verdict"] == "feasible"
    infeasible = run_calc(
        "shipment-window",
        {
            "window_start_day": 100,
            "window_end_day": 104,
            "transit_min_days": 24,
            "transit_max_days": 30,
        },
    )
    assert infeasible["verdict"] == "infeasible"
    risk = run_calc(
        "material-lead-risk", {"late_probability_bp": 3000, "late_days": "10", "slack_days": "2"}
    )
    assert risk["expected_delay_days"] == Decimal("3.00")
    assert risk["buffer_shortfall_days"] == Decimal("1.00")
    assert risk["verdict"] == "exposed"


def test_rotation_and_clustering() -> None:
    rotation = run_calc(
        "operator-rotation", {"shift_minutes": 480, "max_stretch_minutes": 120, "operators": 25}
    )
    assert rotation["rotations_per_operator"] == 4
    assert rotation["stretch_minutes"] == Decimal("120.00")
    assert rotation["handover_minutes_total"] == Decimal("150.00")
    assert rotation["productive_minutes"] == Decimal("11850.00")
    clustering = run_calc(
        "defect-clustering",
        {
            "total_defects": 100,
            "worst_bundle_defects": 40,
            "worst_bundle_pieces": 500,
            "total_pieces": 10000,
        },
    )
    assert clustering["defect_share_pct"] == Decimal("40.00")
    assert clustering["piece_share_pct"] == Decimal("5.00")
    assert clustering["concentration_ratio"] == Decimal("8.00")
    assert clustering["verdict"] == "clustered"
