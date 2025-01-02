"""Dogfood: one order from tech pack to paid invoice, plus refusals.

This is the round gate scenario: buyer/style/PO/matrix/BOM/operations,
fabric inspection and reservation, cutting bundles, sewing production,
quality audit, packing, guarded shipment, invoice and payment, TNA,
reports and a bundle round trip into a fresh database.
"""

from __future__ import annotations

from pathlib import Path

from tests.conftest import Cli, cut_plan, inspect_roll_ok


def test_order_to_shipment_to_payment(factory: Cli, tmp_path: Path) -> None:
    # Matrix, cost and bulletin agree before production starts.
    assert factory.ok("purchase-order matrix-check", key="PO-1")["balanced"] is True
    cost = factory.ok("style cost", key="ST-100", labour_rate_cents_per_minute=8)
    assert cost["total_cost_cents"] == 393
    assert factory.ok("style bulletin", key="ST-100")["drift_minutes"] == "0.0000"
    tna = factory.ok("purchase-order tna-generate", key="PO-1")
    assert tna["created"] == 12

    # Fabric: inspect, reserve the gross requirement, issue to cutting.
    inspect_roll_ok(factory)
    required = factory.ok(
        "calc run",
        name="fabric-required",
        params="quantity=1000,consumption_m=1.2,wastage_bp=300,roll_length_m=1500",
        actor=None,
    )
    assert required["gross_metres"] == "1236.00"
    factory.create("reservation", code="RSV-1", metres="1236")
    issued = factory.ok("reservation issue", key="RSV-1")
    assert issued["position"]["free_m"] == "264"

    # Cutting: one plan, bundles per size, moved through the stages.
    cut_plan(factory)
    for order_to_code, size, qty in (("BND-S", "S", 250), ("BND-M", "M", 500), ("BND-L", "L", 250)):
        factory.create("bundle", code=order_to_code, size=size, quantity=qty)
    for stage in ("sewing", "finishing", "packing"):
        for order_to_code in ("BND-S", "BND-M", "BND-L"):
            factory.ok("bundle move", key=order_to_code, to_stage=stage)
    wip = {row["stage"]: row["pieces"] for row in factory.ok("bundle wip")["rows"]}
    assert wip["packing"] == 1000
    assert wip["cut"] == 0

    # Sewing output and efficiency for the line-day.
    factory.create("production-entry", produced=1000, defects=15, operators_present=25)
    efficiency = factory.ok("sewing-line efficiency", key="L-1", as_of="2026-03-02")
    assert efficiency["dhu"] == "1.50"
    assert efficiency["efficiency_pct"] == "104.17"

    # Quality: final audit accepts, shipment guard opens.
    factory.create("inspection", code="INS-F")
    verdict = factory.ok(
        "inspection result",
        key="INS-F",
        defects_found=4,
        inspector="Nadia",
        inspected_date="2026-03-28",
    )
    assert verdict["verdict"] == "accept"
    assert factory.ok("purchase-order release-check", key="PO-1")["releasable"] is True

    # Packing in ratio cartons, then the guarded shipment.
    for index in range(1, 5):
        factory.create("carton", code=f"CTN-{index}", quantity=250, gross_weight_kg="105")
    shipment = factory.create("shipment", code="SHP-1", tracking_ref="MSKU-123")
    assert shipment["status"] == "booked"
    factory.ok("shipment transition", key="SHP-1", to="loaded")
    factory.ok("shipment transition", key="SHP-1", to="in_transit")
    reconciliation = factory.ok("purchase-order reconciliation", key="PO-1")
    assert reconciliation["bundled"] == 1000
    assert reconciliation["packed"] == 1000
    assert reconciliation["shipped"] == 1000
    assert reconciliation["ship_shortage"] == 0

    # Invoice at PO value, paid in full; exposure falls to the open order.
    factory.create("invoice", code="INV-1", amount_cents="6250.00")
    paid = factory.ok("invoice pay", key="INV-1", amount="6250.00")
    assert paid["status"] == "paid"
    exposure = factory.ok("buyer exposure", key="B-01")
    assert exposure["outstanding_invoice_cents"] == 0

    # Reports and health agree with the story; bundle round-trips.
    order_to_orders = factory.ok("report run", name="orders-by-status", as_of="2026-04-10")
    assert order_to_orders["rows"][0]["value_cents"] == 625000
    health = factory.ok("health", actor=None)
    assert health["status"] == "ok"
    assert health["tables"]["shipments"] == 1
    bundle_path = tmp_path / "dogfood.json"
    exported = factory.ok("bundle export", path=str(bundle_path))
    assert exported["tables"]["invoices"] == 1
    fresh = Cli(tmp_path / "fresh.db")
    fresh.ok("init", actor_name="root-admin", name="Root")
    order_to_payload = fresh.negative(
        "bundle import", path=str(bundle_path), actor="root-admin"
    )  # privileged seeded admin refused, business rows applied
    assert order_to_payload["refused"] == 1
    assert fresh.ok("shipment show", key="SHP-1", actor="root-admin")["quantity"] == 1000
    assert fresh.ok("invoice show", key="INV-1", actor="root-admin")["status"] == "paid"


def test_dogfood_refusals(factory: Cli) -> None:
    # Actor-less mutation is unusable input, not a silent write.
    dogfood_refusals_code, _, stderr = factory.text(
        "buyer create", code="B-99", name="No Actor", actor=None
    )
    assert dogfood_refusals_code == 2
    assert "actor" in stderr
    # Over-issue of fabric.
    inspect_roll_ok(factory)
    dogfood_refusals_refused = factory.refused_create("reservation", code="RSV-X", metres="1501")
    assert dogfood_refusals_refused["error"] == "insufficient_fabric"
    # Shipment before any accepted final audit.
    factory.create("carton", code="CTN-1", size_mix="M", quantity=10, gross_weight_kg="5")
    blocked = factory.refused_create("shipment", code="SHP-X", quantity=10)
    assert blocked["error"] == "aql_reject"
    # Unknown actor and suspended actor cannot read.
    ghost = factory.refused("buyer list", actor="ghost")
    assert ghost["error"] == "actor_unknown"


def test_compliance_certificate_and_finding_lifecycle(factory: Cli) -> None:
    certificate = factory.create(
        "certificate",
        "CERT-1",
        kind="social_audit",
        issuer="Example Assurance",
        scope="Factory site and dormitory",
        issued_date="2025-06-01",
        expiry_date="2026-05-15",
    )
    assert certificate["status"] == "valid"
    factory.ok("certificate transition", key="CERT-1", to="expiring")
    watch = factory.ok("pipeline run", kind="certificate_watch", as_of="2026-04-10")
    assert watch["summary"]["certificates_expiring"] == 1
    factory.ok("certificate transition", key="CERT-1", to="expired")
    # Renewal returns an expired certificate to valid; revoked is terminal.
    renewed = factory.ok("certificate transition", key="CERT-1", to="valid")
    assert renewed["status"] == "valid"
    factory.ok("certificate transition", key="CERT-1", to="revoked")
    factory.refused("certificate transition", key="CERT-1", to="valid", error="bad_transition")

    finding = factory.create(
        "audit-finding",
        "FND-1",
        category="quality",
        description="Needle control log gaps",
        due_date="2026-04-15",
    )
    assert finding["status"] == "open"
    factory.ok("audit-finding transition", key="FND-1", to="corrective_action")
    factory.ok("audit-finding transition", key="FND-1", to="verified")
    closed = factory.ok("audit-finding close", key="FND-1")
    assert closed["status"] == "closed"
    open_findings = factory.ok("report run", name="audit-findings-open", as_of="2026-04-10")
    assert open_findings["rows"] == []


def test_trim_stock_and_carton_lifecycle(factory: Cli) -> None:
    trim = factory.create(
        "trim-stock",
        "TRM-1",
        item_code="LBL-1",
        description="Care labels",
        quantity=1000,
        unit="piece",
        unit_cost_cents="0.10",
    )
    assert trim["status"] == "available"
    factory.ok("trim-stock update", key="TRM-1", quantity=40)
    factory.ok("trim-stock transition", key="TRM-1", to="low")
    low = factory.ok("report run", name="trim-low-stock", as_of="2026-04-10")
    assert low["rows"][0]["quantity"] == 40
    factory.ok("trim-stock transition", key="TRM-1", to="exhausted")
    # Restocking returns exhausted trim to available.
    factory.ok("trim-stock update", key="TRM-1", quantity=2000)
    restocked = factory.ok("trim-stock transition", key="TRM-1", to="available")
    assert restocked["status"] == "available"
    assert restocked["quantity"] == 2000

    carton = factory.create("carton", code="CTN-1", quantity=24, gross_weight_kg="12.5")
    assert carton["status"] == "packed"
    factory.ok("carton transition", key="CTN-1", to="labelled")
    # Shipped is reached only by linking the carton to a shipment.
    trim_stock_code, _, stderr = factory.text("carton transition", key="CTN-1", to="shipped")
    assert trim_stock_code == 2
    assert "invalid choice" in stderr
    held = factory.ok("carton transition", key="CTN-1", to="held")
    assert held["status"] == "held"
