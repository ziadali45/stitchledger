"""Round-2 dogfood: one order through grading, fabric, cutting,
balancing and finishing using only the public CLI."""

from __future__ import annotations

from pathlib import Path

from tests.conftest import (
    Cli,
    accept_final,
    finish,
    inspect_roll_ok,
    make_invoice,
    pack,
    reserve,
    ship,
    trim_stock,
)
from tests.test_grading import seed_rules


def test_round2_order_flow_grading_to_finishing(factory: Cli) -> None:
    seed_rules(factory)
    chart = factory.ok("style grade-chart", key="ST-100", base_size="M")
    assert chart["verdict"] == "consistent"
    consumption = factory.ok(
        "style consumption-by-size", key="ST-100", base_size="M", base_consumption="1.20"
    )
    by_size = {row["size"]: row["consumption"] for row in consumption["rows"]}
    assert by_size == {"S": "1.1520", "M": "1.2000", "L": "1.2480"}

    allocated = factory.ok(
        "purchase-order matrix-allocate",
        key="PO-1",
        colour="navy",
        ratios="S:1,M:1,L:1",
        replace=True,
    )
    assert allocated["allocated"] == 1000
    matrix = factory.ok("purchase-order matrix-check", key="PO-1")
    assert matrix["balanced"] is True
    assert matrix["matrix_total"] == 1000

    inspect_roll_ok(factory)
    shade = factory.ok("fabric shade-plan", fabric_code="FAB-1", colour="navy", required_m="1236")
    assert shade["verdict"] == "covered"
    reserve(factory, "RES-1", "1236")
    committed = factory.ok("purchase-order committed-value", key="PO-1")
    assert committed["committed_value_cents"] == 247200
    inventory = factory.ok("fabric inventory-value")
    assert inventory["fabric_value_cents"] == 300000
    assert inventory["verdict"] == "valued"

    factory.ok(
        "cut-plan create",
        code="CP-1",
        po_id="PO-1",
        marker_length_m="6.5",
        plies=80,
        efficiency_bp=8200,
        planned_qty=1000,
    )
    lay = factory.ok("cut-plan lay-check", key="CP-1")
    assert lay["verdict"] == "covered"
    started = factory.ok("cut-plan start", key="CP-1")
    assert started["status"] == "cutting"
    factory.ok(
        "bundle create", code="BND-1", cut_plan_id="CP-1", colour="navy", size="M", quantity=400
    )
    factory.ok(
        "bundle create", code="BND-2", cut_plan_id="CP-1", colour="navy", size="S", quantity=334
    )
    tickets = factory.ok("purchase-order bundle-tickets", key="PO-1")
    assert tickets["tickets"] == 2
    shortage = factory.refused("purchase-order cut-shortage", key="PO-1")
    assert shortage["verdict"] == "short"

    balance = factory.ok("style line-balance", key="ST-100", operators=25)
    assert balance["pitch_minutes"] == "0.5000"
    assert balance["hourly_output"] == "120.00"
    factory.ok("bundle move", key="BND-1", to_stage="sewing")
    wip = factory.ok("purchase-order wip-value", key="PO-1")
    assert wip["bundled_pieces"] == 734

    finish(factory, "FIN-1", "wash", 1000)
    finish(factory, "FIN-2", "iron", 600)
    route = factory.ok("purchase-order finishing-route", key="PO-1")
    assert route["verdict"] == "in_progress"
    carton_plan = factory.ok(
        "purchase-order carton-plan", key="PO-1", ratio_spec="S:1,M:2,L:1", pieces_per_carton=24
    )
    assert carton_plan["verdict"] == "planned"
    # Matrix is now 334/333/333 after the 1:1:1 allocation: 14+14+14.
    assert carton_plan["total_cartons"] == 42

    readiness = factory.ok("purchase-order readiness", key="PO-1", as_of="2026-03-01")
    assert readiness["verdict"] == "on_track"
    assert readiness["quantity"] == 1000
    board = factory.ok("planning order-board", as_of="2026-03-01")
    assert board["open_orders"] == 1


def test_round2_shipment_to_cash_and_refusals(factory: Cli, tmp_path: Path) -> None:
    trim_stock(factory, 2000)
    queue = factory.ok("fabric trim-queue", item_code="LBL-1")
    assert queue["verdict"] == "covered"

    pack(factory)
    accept_final(factory)
    ship(factory)
    incomplete = factory.refused("shipment documents", key="SHP-1")
    assert incomplete["missing"] == ["cartons_not_linked", "invoice_missing"]
    factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    make_invoice(factory)
    factory.ok(
        "lc-milestone create",
        code="LC-1",
        po_id="PO-1",
        name="sight",
        pct_bp=3000,
        due_date="2026-03-01",
    )
    factory.ok("lc-milestone transition", key="LC-1", to="due")
    forecast = factory.refused("finance cash-forecast", as_of="2026-03-20", weeks=10)
    assert forecast["forecast_total_cents"] == 812500
    assert forecast["overdue_cents"] == 187500
    factory.ok("lc-milestone claim", key="LC-1")
    documents = factory.ok("shipment documents", key="SHP-1")
    assert documents["verdict"] == "complete"
    assert documents["lc_claimed_cents"] == 187500

    factory.ok(
        "cost-actual create",
        po_id="PO-1",
        category="fabric",
        amount_cents="4000.00",
        recorded_date="2026-03-20",
    )
    variance = factory.ok("purchase-order cost-variance", key="PO-1")
    assert variance["verdict"] == "within_target"
    assert variance["variance_cents"] == -50000
    scorecard = factory.ok("buyer scorecard", key="B-01", as_of="2026-03-01")
    assert scorecard["verdict"] == "healthy"
    concentration = factory.refused("planning buyer-concentration")
    assert concentration["top_share_pct"] == "100.00"

    found = factory.ok("search", term="PO-1")
    assert found["total"] >= 1
    export_path = tmp_path / "orders.csv"
    exported = factory.ok(
        "report export", name="orders-by-status", path=str(export_path), as_of="2026-03-20"
    )
    assert exported["rows"] == 1
    assert export_path.read_bytes() == (
        b"status,orders,pieces,value_cents\r\nconfirmed,1,1000,625000\r\n"
    )

    unknown = factory.refused("fabric supplier-scorecard", supplier="Ghost Ltd")
    assert unknown["error"] == "unknown_supplier"
    factory.ok(
        "fabric-roll create",
        code="R-X1",
        fabric_code="FAB-X",
        colour="black",
        shade_lot="S9",
        width_cm="150",
        gsm="200",
        length_m="100",
        supplier="Beta Mills",
        received_date="2026-01-12",
    )
    unpriced = factory.refused("fabric inventory-value")
    assert unpriced["verdict"] == "unpriced_present"
    assert unpriced["unpriced_fabric_codes"] == ["FAB-X"]
    board = factory.ok("fabric supplier-board")
    beta = next(row for row in board["rows"] if row["supplier"] == "Beta Mills")
    assert beta["awaiting_rolls"] == 1
