"""Finishing progress, carton planning and packing-list outcomes."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, pack


def finish(factory: Cli, code: str, process: str, quantity: int, defects: int = 0) -> dict:
    entry = factory.ok(
        "finishing-entry create",
        code=code,
        po_id="PO-1",
        process=process,
        quantity=quantity,
        defects=defects,
        entry_date="2026-03-25",
    )
    factory.ok("finishing-entry transition", key=code, to="done")
    return entry


def test_finishing_progress_by_process(factory: Cli) -> None:
    finish(factory, "FIN-1", "wash", 1000, defects=12)
    finish(factory, "FIN-2", "iron", 600)
    factory.ok(
        "finishing-entry create",
        code="FIN-3",
        po_id="PO-1",
        process="iron",
        quantity=400,
        entry_date="2026-03-26",
    )
    progress = factory.ok("purchase-order finishing-progress", key="PO-1")
    rows = {row["process"]: row for row in progress["rows"]}
    assert rows["wash"]["verdict"] == "complete"
    assert rows["wash"]["complete_pct"] == "100.00"
    assert rows["wash"]["defects"] == 12
    assert rows["iron"]["done"] == 600
    assert rows["iron"]["open"] == 400
    assert rows["iron"]["remaining"] == 400
    assert rows["pack"]["verdict"] == "not_started"
    assert progress["verdict"] == "in_progress"
    finish(factory, "FIN-4", "pack", 1000)
    assert factory.ok("purchase-order finishing-progress", key="PO-1")["verdict"] == "complete"


def test_carton_ratio_plan(factory: Cli) -> None:
    # Matrix S250 M500 L250; 24 pieces per carton.
    plan = factory.ok(
        "purchase-order carton-plan", key="PO-1", ratio_spec="S:1,M:2,L:1", pieces_per_carton=24
    )
    assert plan["verdict"] == "planned"
    rows = {row["size"]: row for row in plan["rows"]}
    assert rows["S"]["cartons"] == 11
    assert rows["S"]["last_carton_pieces"] == 10
    assert rows["M"]["cartons"] == 21
    assert rows["M"]["variance"] == "0.00"
    assert plan["total_cartons"] == 43
    code, payload, _ = factory.run(
        "purchase-order carton-plan", key="PO-1", ratio_spec="S:1,M:1,XL:1", pieces_per_carton=24
    )
    assert code == 1
    assert payload["verdict"] == "ratio_mismatch"
    assert payload["unknown_ratio_sizes"] == ["XL"]
    rows = {row["size"]: row for row in payload["rows"]}
    assert rows["M"]["variance"] == "166.67"


def ship_with_cartons(factory: Cli) -> None:
    pack(factory, 600)
    factory.ok(
        "carton create", code="CTN-2", po_id="PO-1", colour="navy", size_mix="M", quantity=400
    )
    accept_final(factory)
    factory.ok("shipment create", code="SHP-1", po_id="PO-1", ship_date="2026-04-01", quantity=1000)


def test_link_cartons_packing_list(factory: Cli) -> None:
    ship_with_cartons(factory)
    code, payload, _ = factory.run("shipment cartons", key="SHP-1")
    assert code == 1
    assert payload["verdict"] == "empty"
    linked = factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    assert linked["linked_pieces"] == 600
    assert linked["unlinked_pieces"] == 400
    assert linked["verdict"] == "partial"
    assert factory.ok("carton show", key="CTN-1")["status"] == "shipped"
    refused = factory.refused("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    assert refused["error"] == "carton_not_packed"
    complete = factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-2")
    assert complete["verdict"] == "complete"
    assert complete["cartons"] == 2
    assert factory.ok("shipment cartons", key="SHP-1")["linked_pieces"] == 1000


def test_link_cartons_refusals_are_atomic(factory: Cli) -> None:
    ship_with_cartons(factory)
    factory.ok(
        "purchase-order create",
        code="PO-2",
        buyer_id="B-01",
        style_id="ST-100",
        quantity=10,
        unit_price_cents="6.25",
        order_date="2026-01-05",
        ship_date="2026-05-01",
    )
    factory.ok(
        "carton create", code="CTN-9", po_id="PO-2", colour="navy", size_mix="M", quantity=10
    )
    refused = factory.refused("shipment link-cartons", key="SHP-1", carton_codes="CTN-1,CTN-9")
    assert refused["error"] == "carton_wrong_po"
    # Nothing from the refused batch was linked or shipped.
    assert factory.ok("carton show", key="CTN-1")["status"] == "packed"
    _code, payload, _ = factory.run("shipment cartons", key="SHP-1")
    assert payload["linked_pieces"] == 0
    refused = factory.refused("shipment link-cartons", key="SHP-1", carton_codes="CTN-1,CTN-1")
    assert refused["error"] == "duplicate_carton"
    refused = factory.refused("shipment link-cartons", key="SHP-1", carton_codes=" ")
    assert refused["error"] == "no_cartons"


def test_link_cartons_cannot_exceed_shipment(factory: Cli) -> None:
    pack(factory, 600)
    factory.ok(
        "carton create", code="CTN-2", po_id="PO-1", colour="navy", size_mix="M", quantity=500
    )
    accept_final(factory)
    factory.ok("shipment create", code="SHP-1", po_id="PO-1", ship_date="2026-04-01", quantity=1000)
    refused = factory.refused("shipment link-cartons", key="SHP-1", carton_codes="CTN-1,CTN-2")
    assert refused["error"] == "cartons_exceed_shipment"
    assert factory.ok("carton show", key="CTN-2")["status"] == "packed"
