"""Order amendment outcomes: propose, approve, apply with floor checks."""

from __future__ import annotations

from tests.conftest import Cli, make_invoice, produce


def propose(cli: Cli, code: str, kind: str, **fields: object) -> dict:
    return cli.ok("order-amendment create", code=code, po_id="PO-1", kind=kind, **fields)


def test_quantity_amendment_lifecycle(factory: Cli) -> None:
    created = propose(factory, "AMD-1", "quantity", new_quantity=1200)
    assert created["current_value"] == 1000
    assert created["proposed_value"] == 1200
    assert created["status"] == "proposed"
    code, impact, _ = factory.run("purchase-order", "amendments", "--key", "PO-1")
    assert code == 1
    assert impact["open_amendments"][0]["value_delta_cents"] == 125000
    assert impact["total_value_delta_cents"] == 125000
    refused = factory.refused("order-amendment apply", key="AMD-1", as_of="2026-03-20")
    assert refused["error"] == "amendment_not_approved"
    factory.ok("actor create", code="merch", name="Merch", role="merchandiser")
    code, payload, _ = factory.run("order-amendment", "approve", "--key", "AMD-1", actor="merch")
    assert code == 1
    assert payload["error"] == "permission_denied"
    approved = factory.ok("order-amendment approve", key="AMD-1")
    assert approved["status"] == "approved"
    applied = factory.ok("order-amendment apply", key="AMD-1", as_of="2026-03-20")
    assert applied["previous_value"] == 1000
    assert applied["applied_value"] == 1200
    assert applied["value_delta_cents"] == 125000
    order = factory.ok("purchase-order show", key="PO-1")
    assert order["quantity"] == 1200
    impact = factory.ok("purchase-order amendments", key="PO-1")
    assert impact["verdict"] == "no_open_amendments"


def test_propose_validation(factory: Cli) -> None:
    mismatch = factory.refused(
        "order-amendment create",
        code="AMD-X",
        po_id="PO-1",
        kind="quantity",
        new_price_cents="6.50",
    )
    assert mismatch["error"] == "amendment_field_mismatch"
    no_change = factory.refused(
        "order-amendment create", code="AMD-Y", po_id="PO-1", kind="price", new_price_cents="6.25"
    )
    assert no_change["error"] == "amendment_no_change"
    both = factory.refused(
        "order-amendment create",
        code="AMD-Z",
        po_id="PO-1",
        kind="quantity",
        new_quantity=1100,
        new_ship_date="2026-04-15",
    )
    assert both["error"] == "amendment_field_mismatch"


def test_quantity_floor_and_price_lock(factory: Cli) -> None:
    produce(factory, 800)
    propose(factory, "AMD-2", "quantity", new_quantity=700)
    factory.ok("order-amendment approve", key="AMD-2")
    refused = factory.refused("order-amendment apply", key="AMD-2", as_of="2026-03-20")
    assert refused["error"] == "quantity_below_produced"
    assert refused["details"]["floor"] == 800
    order = factory.ok("purchase-order show", key="PO-1")
    assert order["quantity"] == 1000
    propose(factory, "AMD-3", "price", new_price_cents="6.50")
    factory.ok("order-amendment approve", key="AMD-3")
    make_invoice(factory)
    refused = factory.refused("order-amendment apply", key="AMD-3", as_of="2026-03-20")
    assert refused["error"] == "price_locked_by_invoice"


def test_price_and_ship_date_apply(factory: Cli) -> None:
    propose(factory, "AMD-4", "price", new_price_cents="6.50")
    factory.ok("order-amendment approve", key="AMD-4")
    applied = factory.ok("order-amendment apply", key="AMD-4", as_of="2026-03-20")
    assert applied["applied_value"] == 650
    assert applied["value_delta_cents"] == 25000
    propose(factory, "AMD-5", "ship_date", new_ship_date="2026-04-15")
    code, impact, _ = factory.run("purchase-order", "amendments", "--key", "PO-1")
    assert code == 1
    assert impact["open_amendments"][0]["ship_shift_days"] == 14
    factory.ok("order-amendment approve", key="AMD-5")
    refused = factory.refused("order-amendment apply", key="AMD-5", as_of="2026-04-20")
    assert refused["error"] == "ship_date_in_past"
    applied = factory.ok("order-amendment apply", key="AMD-5", as_of="2026-03-20")
    assert applied["applied_value"] == "2026-04-15"


def test_generic_transition_cannot_approve_or_apply(factory: Cli) -> None:
    propose(factory, "AMD-6", "quantity", new_quantity=1100)
    code, _payload, _ = factory.run(
        "order-amendment", "transition", "--key", "AMD-6", "--to", "approved"
    )
    assert code == 2
    rejected = factory.ok("order-amendment transition", key="AMD-6", to="rejected")
    assert rejected["status"] == "rejected"
    refused = factory.refused("order-amendment approve", key="AMD-6")
    assert refused["error"] == "amendment_not_proposed"
