"""Risk and operations board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, inspect_roll_ok, produce, reserve


def _inspection(factory: Cli, code: str, inspected: str) -> None:
    factory.create("inspection", code=code, po_id="PO-1", kind="final", lot_size=1000, aql="2.5")
    factory.ok(
        "inspection result", key=code, defects_found=0, inspector="Nadia", inspected_date=inspected
    )


def _defects(factory: Cli, inspection_code: str, code: str, count: int) -> None:
    factory.create(
        "defect-record",
        inspection_id=inspection_code,
        defect_code=code,
        category="stitching",
        severity="major",
        count=count,
    )


def test_order_risk_scoreboard_critical_when_unproduced_near_ship(factory: Cli) -> None:
    # PO-1 ships 2026-04-01; at 2026-03-25 nothing is produced or
    # packed: 30.67 time + 30 unproduced + 20 unpacked = 80.67.
    order_risk_payload = factory.negative("planning order-risk", as_of="2026-03-25")
    assert order_risk_payload["verdict"] == "critical_present"
    assert order_risk_payload["critical"] == 1
    (order_risk_entry,) = order_risk_payload["rows"]
    assert order_risk_entry["po"] == "PO-1"
    assert order_risk_entry["days_to_ship"] == 7
    assert order_risk_entry["risk_score"] == "80.67"
    assert order_risk_entry["band"] == "critical"


def test_order_risk_scoreboard_steady_when_produced_and_packed(factory: Cli) -> None:
    produce(factory, 1000)
    factory.create("carton", code="CTN-1", quantity=1000, gross_weight_kg="210")
    order_risk_result = factory.ok("planning order-risk", as_of="2026-02-01")
    assert order_risk_result["verdict"] == "steady_book"
    (order_risk_entry,) = order_risk_result["rows"]
    assert order_risk_entry["produced"] == 1000
    assert order_risk_entry["packed"] == 1000
    assert order_risk_entry["band"] == "steady"


def test_fabric_cover_horizon_thin_then_covered(factory: Cli) -> None:
    inspect_roll_ok(factory)
    reserve(factory, "RSV-1", "1236")
    fabric_cover_payload = factory.negative("fabric cover-horizon", as_of="2026-03-25")
    assert fabric_cover_payload["verdict"] == "cover_thin"
    (fabric_cover_entry,) = fabric_cover_payload["rows"]
    assert fabric_cover_entry["fabric_code"] == "FAB-1"
    assert fabric_cover_entry["inspected_m"] == "1500.000"
    assert fabric_cover_entry["held_m"] == "1236.000"
    assert fabric_cover_entry["free_m"] == "264.000"
    assert fabric_cover_entry["state"] == "thin"


def test_fabric_cover_horizon_uninspected_is_not_cover(factory: Cli) -> None:
    fabric_cover_result = factory.ok("fabric cover-horizon", as_of="2026-03-25")
    (fabric_cover_entry,) = fabric_cover_result["rows"]
    assert fabric_cover_entry["inspected_m"] == "0.000"
    assert fabric_cover_entry["uninspected_m"] == "1500.000"
    assert fabric_cover_entry["cover_ratio"] is None
    assert fabric_cover_result["verdict"] == "cover_ok"


def test_line_efficiency_trend_falling_line(factory: Cli) -> None:
    produce(factory, 100, entry_date="2026-03-16")
    produce(factory, 45, entry_date="2026-03-23", defects=2)
    produce(factory, 35, entry_date="2026-03-25", defects=1)
    line_efficiency_payload = factory.negative(
        "sewing-line efficiency-trend", as_of="2026-03-28", window_days=7
    )
    assert line_efficiency_payload["verdict"] == "line_falling"
    (line_efficiency_entry,) = line_efficiency_payload["rows"]
    assert line_efficiency_entry["line"] == "L-1"
    assert line_efficiency_entry["recent_produced"] == 80
    assert line_efficiency_entry["prior_produced"] == 100
    assert line_efficiency_entry["state"] == "falling"


def test_line_efficiency_trend_refuses_tiny_window(factory: Cli) -> None:
    line_efficiency_refused = factory.refused(
        "sewing-line efficiency-trend", as_of="2026-03-28", window_days=2, expect=2
    )
    assert line_efficiency_refused["error"] == "out_of_range"


def test_defect_cusum_board_drifting_code(factory: Cli) -> None:
    for defect_cusum_code, inspected, defect_cusum_count in (
        ("INS-JAN", "2026-01-15", 10),
        ("INS-FEB", "2026-02-15", 10),
        ("INS-MAR", "2026-03-15", 50),
        ("INS-APR", "2026-04-15", 60),
    ):
        _inspection(factory, defect_cusum_code, inspected)
        _defects(factory, defect_cusum_code, "OPEN-SEAM", defect_cusum_count)
    defect_cusum_payload = factory.negative("quality defect-cusum", as_of="2026-04-30", months=6)
    assert defect_cusum_payload["verdict"] == "defect_drift"
    (defect_cusum_entry,) = defect_cusum_payload["rows"]
    assert defect_cusum_entry["defect_code"] == "OPEN-SEAM"
    assert defect_cusum_entry["baseline_monthly_mean"] == "10.00"
    assert defect_cusum_entry["cusum_end"] == "90.00"
    assert defect_cusum_entry["state"] == "drifting"


def test_defect_cusum_board_stable_code(factory: Cli) -> None:
    for defect_cusum_code, inspected, defect_cusum_count in (
        ("INS-JAN", "2026-01-15", 10),
        ("INS-FEB", "2026-02-15", 12),
        ("INS-MAR", "2026-03-15", 11),
        ("INS-APR", "2026-04-15", 13),
    ):
        _inspection(factory, defect_cusum_code, inspected)
        _defects(factory, defect_cusum_code, "SHADE-BAND", defect_cusum_count)
    defect_cusum_result = factory.ok("quality defect-cusum", as_of="2026-04-30", months=6)
    assert defect_cusum_result["verdict"] == "defects_stable"
    (defect_cusum_entry,) = defect_cusum_result["rows"]
    assert defect_cusum_entry["state"] == "stable"


def test_cash_gap_board_shipping_before_cash_due(factory: Cli) -> None:
    # PO-1 ships 2026-04-01 worth 1000 x 625c; no invoices due, so the
    # ship week cumulative goes negative by the full order value.
    cash_gap_payload = factory.negative("finance cash-gap", as_of="2026-03-25", weeks=4)
    assert cash_gap_payload["verdict"] == "funding_gap"
    assert cash_gap_payload["total_shipping_value_cents"] == 625000
    assert cash_gap_payload["total_cash_due_cents"] == 0
    assert cash_gap_payload["gap_weeks"] >= 1
    gap_week = next(
        cash_gap_entry
        for cash_gap_entry in cash_gap_payload["rows"]
        if cash_gap_entry["state"] == "gap"
    )
    assert gap_week["cumulative_cents"] == -625000


def test_cash_gap_board_funded_by_due_invoice(factory: Cli) -> None:
    factory.create(
        "invoice",
        code="INV-1",
        amount_cents="7000.00",
        issued_date="2026-03-01",
        due_date="2026-03-27",
    )
    cash_gap_result = factory.ok("finance cash-gap", as_of="2026-03-25", weeks=4)
    assert cash_gap_result["verdict"] == "funded_horizon"
    assert cash_gap_result["total_cash_due_cents"] == 700000
    assert cash_gap_result["gap_weeks"] == 0


def test_supplier_roll_quality_review_rate(factory: Cli) -> None:
    factory.create(
        "fabric-roll",
        code="R-BAD",
        fabric_code="FAB-1",
        colour="navy",
        shade_lot="S9",
        width_cm=180,
        gsm=180,
        length_m="100",
        supplier="CheapTex",
        received_date="2026-02-01",
    )
    factory.ok(
        "fabric-roll inspect",
        key="R-BAD",
        inspected_m="100",
        points="80",
        length_yards="110",
        width_inches="71",
    )
    supplier_roll_payload = factory.negative("fabric supplier-quality", as_of="2026-03-25")
    assert supplier_roll_payload["verdict"] == "supplier_review"
    by_supplier = {
        supplier_roll_entry["supplier"]: supplier_roll_entry
        for supplier_roll_entry in supplier_roll_payload["rows"]
    }
    assert by_supplier["CheapTex"]["points_per_100m"] == "80.00"
    assert by_supplier["CheapTex"]["state"] == "review"
    assert by_supplier["unnamed"]["awaiting_inspection"] == 1


def test_carton_cube_board_overweight_and_unweighed(factory: Cli) -> None:
    factory.create("carton", code="CTN-HEAVY", quantity=100, gross_weight_kg="30")
    factory.create("carton", code="CTN-LIGHT", quantity=100, gross_weight_kg="20")
    carton_cube_payload = factory.negative("planning carton-cube", as_of="2026-03-25")
    assert carton_cube_payload["verdict"] == "carton_review"
    (carton_cube_entry,) = carton_cube_payload["rows"]
    assert carton_cube_entry["cartons"] == 2
    assert carton_cube_entry["overweight_cartons"] == 1
    assert carton_cube_entry["heaviest_kg"] == "30.000"
    assert carton_cube_entry["state"] == "overweight"


def test_carton_cube_board_within_limits(factory: Cli) -> None:
    factory.create("carton", code="CTN-OK", quantity=100, gross_weight_kg="20")
    carton_cube_result = factory.ok("planning carton-cube", as_of="2026-03-25")
    assert carton_cube_result["verdict"] == "cartons_within_limits"
    (carton_cube_entry,) = carton_cube_result["rows"]
    assert carton_cube_entry["kg_per_piece"] == "0.2000"


def test_tna_float_board_negative_float(factory: Cli) -> None:
    factory.ok("purchase-order tna-generate", key="PO-1")
    # Ship date 2026-04-01; the shipment milestone plans on the ship
    # date itself, so float is zero and the board answers tight.
    tna_float_payload = factory.negative("planning tna-float", as_of="2026-03-25")
    assert tna_float_payload["verdict"] == "float_tight"
    (tna_float_entry,) = tna_float_payload["rows"]
    assert tna_float_entry["po"] == "PO-1"
    assert tna_float_entry["float_days"] == 0
    assert tna_float_entry["pending_tasks"] == 12
    assert tna_float_entry["state"] == "tight_float"


def test_tna_float_board_no_pending_tasks(factory: Cli) -> None:
    tna_float_result = factory.ok("planning tna-float", as_of="2026-03-25")
    assert tna_float_result["verdict"] == "float_ok"
    assert tna_float_result["rows"] == []
