"""Lay check, bundle tickets and cut shortage outcomes."""

from __future__ import annotations

from tests.conftest import Cli, inspect_roll_ok, make_bundle, reserve


def make_plan(factory: Cli, code: str = "CP-1", marker: str = "6.5", plies: int = 80) -> dict:
    return factory.ok(
        "cut-plan create",
        code=code,
        po_id="PO-1",
        marker_length_m=marker,
        plies=plies,
        efficiency_bp=8200,
        planned_qty=1000,
    )


def test_lay_check_short_then_covered(factory: Cli) -> None:
    make_plan(factory)  # demand 6.5 * 80 = 520 m
    code, payload, _ = factory.run("cut-plan lay-check", key="CP-1")
    assert code == 1
    assert payload["fabric_demand_m"] == "520.00"
    assert payload["committed_m"] == "0"
    assert payload["shortfall_m"] == "520.00"
    assert payload["garments_per_ply"] == "12.50"
    assert payload["metres_per_garment"] == "0.5200"
    assert payload["efficiency_verdict"] == "good"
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
    factory.ok(
        "cut-plan create",
        code="CP-LOW",
        po_id="PO-1",
        marker_length_m="5",
        plies=10,
        efficiency_bp=6500,
        planned_qty=100,
    )
    code, payload, _ = factory.run("cut-plan lay-check", key="CP-LOW")
    assert code == 1  # no fabric committed yet
    assert payload["efficiency_verdict"] == "poor"
    assert payload["fabric_demand_m"] == "50.00"


def test_bundle_tickets_deterministic(factory: Cli) -> None:
    make_bundle(factory, "BND-2", 250)
    factory.ok(
        "bundle create", code="BND-1", cut_plan_id="CP-1", colour="navy", size="S", quantity=250
    )
    result = factory.ok("purchase-order bundle-tickets", key="PO-1")
    assert result["tickets"] == 2
    assert result["pieces"] == 500
    # Ordered by colour, size, id regardless of creation order (M before S).
    assert [row["ticket"] for row in result["rows"]] == ["PO-1-0001", "PO-1-0002"]
    assert [row["bundle"] for row in result["rows"]] == ["BND-2", "BND-1"]
    again = factory.ok("purchase-order bundle-tickets", key="PO-1")
    assert again["rows"] == result["rows"]


def test_cut_shortage_by_size(factory: Cli) -> None:
    code, payload, _ = factory.run("purchase-order cut-shortage", key="PO-1")
    assert code == 1
    assert payload["ordered"] == 1000
    assert payload["planned"] == 0
    assert payload["total_gap"] == 1000
    gaps = {row["size"]: row["gap"] for row in payload["rows"]}
    assert gaps == {"S": 250, "M": 500, "L": 250}
    make_bundle(factory, "BND-S", 250)
    factory.ok("bundle update", key="BND-S", size="S")
    factory.ok(
        "bundle create", code="BND-M", cut_plan_id="CP-1", colour="navy", size="M", quantity=500
    )
    factory.ok(
        "bundle create", code="BND-L", cut_plan_id="CP-1", colour="navy", size="L", quantity=200
    )
    code, payload, _ = factory.run("purchase-order cut-shortage", key="PO-1")
    assert code == 1
    assert payload["planned"] == 1000
    assert payload["total_gap"] == 50
    rows = {row["size"]: row for row in payload["rows"]}
    assert rows["S"]["verdict"] == "complete"
    assert rows["L"]["gap"] == 50
    factory.ok(
        "bundle create", code="BND-L2", cut_plan_id="CP-1", colour="navy", size="L", quantity=50
    )
    complete = factory.ok("purchase-order cut-shortage", key="PO-1")
    assert complete["verdict"] == "complete"
    assert complete["total_gap"] == 0
