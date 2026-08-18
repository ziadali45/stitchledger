"""Finishing progress, carton planning and packing-list outcomes."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, finish, pack


def test_finishing_progress_by_process(factory: Cli) -> None:
    finish(factory, "FIN-1", "wash", 1000, defects=12)
    finish(factory, "FIN-2", "iron", 600)
    factory.finishing_entry("FIN-3", process="iron", quantity=400, entry_date="2026-03-26")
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
    carton_ratio_payload = factory.negative(
        "purchase-order carton-plan", key="PO-1", ratio_spec="S:1,M:1,XL:1", pieces_per_carton=24
    )
    assert carton_ratio_payload["verdict"] == "ratio_mismatch"
    assert carton_ratio_payload["unknown_ratio_sizes"] == ["XL"]
    rows = {row["size"]: row for row in carton_ratio_payload["rows"]}
    assert rows["M"]["variance"] == "166.67"


def ship_with_cartons(factory: Cli) -> None:
    pack(factory, 600)
    factory.carton("CTN-2", size_mix="M", quantity=400)
    accept_final(factory)
    factory.shipment()


def test_link_cartons_packing_list(factory: Cli) -> None:
    ship_with_cartons(factory)
    link_cartons_payload = factory.negative("shipment cartons", key="SHP-1")
    assert link_cartons_payload["verdict"] == "empty"
    linked = factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    assert linked["linked_pieces"] == 600
    assert linked["unlinked_pieces"] == 400
    assert linked["verdict"] == "partial"
    assert factory.ok("carton show", key="CTN-1")["status"] == "shipped"
    link_cartons_refused = factory.refused(
        "shipment link-cartons", key="SHP-1", carton_codes="CTN-1"
    )
    assert link_cartons_refused["error"] == "carton_not_packed"
    complete = factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-2")
    assert complete["verdict"] == "complete"
    assert complete["cartons"] == 2
    assert factory.ok("shipment cartons", key="SHP-1")["linked_pieces"] == 1000


def test_link_cartons_refusals_are_atomic(factory: Cli) -> None:
    ship_with_cartons(factory)
    factory.purchase_order("PO-2", quantity=10, ship_date="2026-05-01")
    factory.carton("CTN-9", po_id="PO-2", size_mix="M", quantity=10)
    link_cartons_refused = factory.refused(
        "shipment link-cartons", key="SHP-1", carton_codes="CTN-1,CTN-9"
    )
    assert link_cartons_refused["error"] == "carton_wrong_po"
    # Nothing from the refused batch was linked or shipped.
    assert factory.ok("carton show", key="CTN-1")["status"] == "packed"
    _code, link_cartons_payload, _ = factory.run("shipment cartons", key="SHP-1")
    assert link_cartons_payload["linked_pieces"] == 0
    link_cartons_refused = factory.refused(
        "shipment link-cartons", key="SHP-1", carton_codes="CTN-1,CTN-1"
    )
    assert link_cartons_refused["error"] == "duplicate_carton"
    factory.refused("shipment link-cartons", key="SHP-1", carton_codes=" ", error="no_cartons")


def test_link_cartons_cannot_exceed_shipment(factory: Cli) -> None:
    pack(factory, 600)
    factory.carton("CTN-2", size_mix="M", quantity=500)
    accept_final(factory)
    factory.shipment()
    link_cartons_refused = factory.refused(
        "shipment link-cartons", key="SHP-1", carton_codes="CTN-1,CTN-2"
    )
    assert link_cartons_refused["error"] == "cartons_exceed_shipment"
    assert factory.ok("carton show", key="CTN-2")["status"] == "packed"


def test_shipment_carton_link_is_domain_owned(factory: Cli) -> None:
    ship_with_cartons(factory)
    # Generic create/update cannot link or repoint cartons: the link
    # command owns same-order, packed, quantity and shipped rules.
    code, _payload, _stderr = factory.run(
        "shipment-carton create", shipment_id="SHP-1", carton_id="CTN-1"
    )
    assert code == 2
    factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    for field, value in (("shipment_id", "SHP-1"), ("carton_id", "CTN-2")):
        code, _payload, _stderr = factory.run("shipment-carton update", key=1, **{field: value})
        assert code == 2
    assert factory.ok("carton show", key="CTN-1")["status"] == "shipped"
    assert factory.ok("carton show", key="CTN-2")["status"] == "packed"
