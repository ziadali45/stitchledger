"""Lay check, bundle tickets and cut shortage outcomes."""

from __future__ import annotations

from tests.conftest import Cli, inspect_roll_ok, make_bundle, reserve


def make_plan(factory: Cli, code: str = "CP-1", marker: str = "6.5", plies: int = 80) -> dict:
    return factory.create(
        "cut-plan", code, marker_length_m=marker, plies=plies, efficiency_bp=8200, planned_qty=1000
    )


def test_lay_check_short_then_covered(factory: Cli) -> None:
    make_plan(factory)  # demand 6.5 * 80 = 520 m
    lay_check_payload = factory.negative("cut-plan lay-check", key="CP-1")
    assert lay_check_payload["fabric_demand_m"] == "520.00"
    assert lay_check_payload["committed_m"] == "0"
    assert lay_check_payload["shortfall_m"] == "520.00"
    assert lay_check_payload["garments_per_ply"] == "12.50"
    assert lay_check_payload["metres_per_garment"] == "0.5200"
    assert lay_check_payload["efficiency_verdict"] == "good"
    inspect_roll_ok(factory)
    reserve(factory, "RSV-1", "520")
    covered = factory.ok("cut-plan lay-check", key="CP-1")
    assert covered["verdict"] == "covered"
    assert covered["held_m"] == "520"
    assert covered["shortfall_m"] == "0.00"
    factory.ok("reservation issue", key="RSV-1")
    issued = factory.ok("cut-plan lay-check", key="CP-1")
    assert issued["issued_m"] == "520"
    assert issued["held_m"] == "0"


def test_lay_check_efficiency_bands(factory: Cli) -> None:
    factory.create(
        "cut-plan", "CP-LOW", marker_length_m="5", plies=10, efficiency_bp=6500, planned_qty=100
    )
    lay_check_payload = factory.negative(
        "cut-plan lay-check", key="CP-LOW"
    )  # no fabric committed yet
    assert lay_check_payload["efficiency_verdict"] == "poor"
    assert lay_check_payload["fabric_demand_m"] == "50.00"


def test_bundle_tickets_deterministic(factory: Cli) -> None:
    make_bundle(factory, "BND-2", 250)
    factory.create("bundle", code="BND-1", size="S", quantity=250)
    bundle_tickets_result = factory.ok("purchase-order bundle-tickets", key="PO-1")
    assert bundle_tickets_result["tickets"] == 2
    assert bundle_tickets_result["pieces"] == 500
    # Ordered by colour, size, id regardless of creation order (M before S).
    assert [row["ticket"] for row in bundle_tickets_result["rows"]] == ["PO-1-0001", "PO-1-0002"]
    assert [row["bundle"] for row in bundle_tickets_result["rows"]] == ["BND-2", "BND-1"]
    again = factory.ok("purchase-order bundle-tickets", key="PO-1")
    assert again["rows"] == bundle_tickets_result["rows"]


def test_cut_shortage_by_size(factory: Cli) -> None:
    cut_shortage_payload = factory.negative("purchase-order cut-shortage", key="PO-1")
    assert cut_shortage_payload["ordered"] == 1000
    assert cut_shortage_payload["planned"] == 0
    assert cut_shortage_payload["total_gap"] == 1000
    gaps = {row["size"]: row["gap"] for row in cut_shortage_payload["rows"]}
    assert gaps == {"S": 250, "M": 500, "L": 250}
    make_bundle(factory, "BND-S", 250)
    factory.ok("bundle update", key="BND-S", size="S")
    factory.create("bundle", code="BND-M", quantity=500)
    factory.create("bundle", code="BND-L", size="L", quantity=200)
    cut_shortage_payload = factory.negative("purchase-order cut-shortage", key="PO-1")
    assert cut_shortage_payload["planned"] == 1000
    assert cut_shortage_payload["total_gap"] == 50
    rows = {row["size"]: row for row in cut_shortage_payload["rows"]}
    assert rows["S"]["verdict"] == "complete"
    assert rows["L"]["gap"] == 50
    factory.create("bundle", code="BND-L2", size="L", quantity=50)
    complete = factory.ok("purchase-order cut-shortage", key="PO-1")
    assert complete["verdict"] == "complete"
    assert complete["total_gap"] == 0
