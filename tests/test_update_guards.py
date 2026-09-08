"""Generic update guards: declared floors over the merged row.

Update used to accept any field value the spec allowed, so an
invoice could shrink below its payments, an order below its
shipments and a roll below its reservations. Declared validators
now refuse those rewrites with the typed ``update_guard`` code,
while updates that respect the floors still land.
"""

from __future__ import annotations

from tests.conftest import Cli, accept_final, inspect_roll_ok, make_invoice, pack, reserve, ship


def test_invoice_amount_cannot_drop_below_paid(factory: Cli) -> None:
    make_invoice(factory, amount="1000.00")
    factory.ok("invoice pay", key="INV-1", amount="400.00")
    refused = factory.refused(
        "invoice update", key="INV-1", amount_cents="300.00", error="update_guard"
    )
    assert refused["details"]["field"] == "amount_cents"
    assert refused["details"]["floor"] == "40000"
    shown = factory.ok("invoice show", key="INV-1")
    assert shown["amount_cents"] == 100000
    lowered = factory.ok("invoice update", key="INV-1", amount_cents="500.00")
    assert lowered["amount_cents"] == 50000


def test_invoice_buyer_must_match_order_buyer(factory: Cli) -> None:
    factory.buyer("B-02", name="Second Buyer", country="FR")
    make_invoice(factory, amount="100.00")
    refused = factory.refused( "invoice update", key="INV-1", buyer_id="B-02", error="update_guard"
    )
    assert refused["details"]["field"] == "buyer_id"


def test_order_quantity_and_price_floors_from_invoice(factory: Cli) -> None:
    make_invoice(factory)  # 625000 cents against 1000 pieces at 625
    for fields, expect, error, detail_field in (
        ({"unit_price_cents": "5.00"}, 1, "update_guard", "unit_price_cents"),
        ({"quantity": 900}, 1, "update_guard", "quantity"),
    ):
        refused = factory.refused(
            "purchase-order update", key="PO-1", expect=expect, error=error, **fields
        )
        assert refused["details"]["field"] == detail_field
    raised = factory.ok("purchase-order update", key="PO-1", unit_price_cents="6.50")
    assert raised["unit_price_cents"] == 650


def test_order_quantity_cannot_drop_below_shipped(factory: Cli) -> None:
    pack(factory, 600)
    accept_final(factory)
    ship(factory, quantity=600)
    refused = factory.refused(
        "purchase-order update", key="PO-1", quantity=500, error="update_guard"
    )
    assert refused["details"]["floor"] == "600"
    assert factory.ok("purchase-order show", key="PO-1")["quantity"] == 1000


def test_order_buyer_and_style_locked_by_dependents(factory: Cli) -> None:
    factory.buyer("B-02", name="Second Buyer", country="FR")
    factory.style("ST-200", name="Other style")
    make_invoice(factory, amount="100.00")
    for fields, expect, error, detail_field in (
        ({"buyer_id": "B-02"}, 1, "update_guard", "buyer_id"),
        ({"style_id": "ST-200"}, 1, "update_guard", "style_id"),
    ):
        refused = factory.refused(
            "purchase-order update", key="PO-1", expect=expect, error=error, **fields
        )
        assert refused["details"]["field"] == detail_field


def test_roll_length_cannot_drop_below_reserved_or_inspected(factory: Cli) -> None:
    inspect_roll_ok(factory)
    reserve(factory, "RSV-G", "900")
    refused = factory.refused( "fabric-roll update", key="R-1", length_m="800", error="update_guard"
    )
    assert refused["details"]["field"] == "length_m"
    assert factory.ok("fabric-roll show", key="R-1")["length_m"] == "1500"
    renamed = factory.ok("fabric-roll update", key="R-1", supplier="Mill B")
    assert renamed["supplier"] == "Mill B"


def test_subcontract_and_cutplan_quantity_floors(factory: Cli) -> None:
    factory.subcontract_order( "SUB-G", vendor="WashCo", process="washing", quantity=100,
        rate_cents_per_piece="0.40",
    )
    factory.ok("subcontract-order receive", key="SUB-G", received=70, rejected=10)
    sub_refused = factory.refused(
        "subcontract-order update", key="SUB-G", quantity=50, error="update_guard"
    )
    assert sub_refused["details"]["floor"] == "80"
    factory.cut_plan("CP-G", marker_length_m="5", plies=10, planned_qty=100)
    factory.bundle("BND-G", cut_plan_id="CP-G", quantity=60)
    plan_refused = factory.refused(
        "cut-plan update", key="CP-G", planned_qty=40, error="update_guard"
    )
    assert plan_refused["details"]["floor"] == "60"


def test_buyer_currency_locked_by_live_invoice(factory: Cli) -> None:
    make_invoice(factory, amount="100.00")
    refused = factory.refused("buyer update", key="B-01", currency="EUR", error="update_guard")
    assert refused["details"]["field"] == "currency"
    renamed = factory.ok("buyer update", key="B-01", name="Northwind Renamed")
    assert renamed["name"] == "Northwind Renamed"


def test_buyer_currency_locked_by_order_without_invoice(factory: Cli) -> None:
    # The seeded PO-1 carries a buyer-currency unit price even with
    # no invoice yet; redenominating would rewrite its meaning.
    refused = factory.refused("buyer update", key="B-01", currency="EUR", error="update_guard")
    assert refused["details"]["floor"] == "buyer-money records"
    factory.buyer("B-02", name="Free Buyer", currency="USD")
    changed = factory.ok("buyer update", key="B-02", currency="EUR")
    assert changed["currency"] == "EUR"


def test_lc_share_cannot_exceed_order(factory: Cli) -> None:
    factory.lc_milestone("LC-G1", name="Deposit", pct_bp=6000, due_date="2026-02-01")
    factory.lc_milestone("LC-G2", name="Balance", pct_bp=4000, due_date="2026-04-01")
    refused = factory.refused( "lc-milestone update", key="LC-G2", pct_bp=5000, error="update_guard"
    )
    assert refused["details"]["field"] == "pct_bp"


def test_bundle_quantity_floor_counts_only_live_rework(factory: Cli) -> None:
    factory.cut_plan("CP-G", marker_length_m="5", plies=10, planned_qty=100)
    factory.bundle("BND-G", cut_plan_id="CP-G", quantity=50)
    factory.rework_order("RW-G", bundle_id="BND-G", quantity=40, opened_date="2026-03-10")
    refused = factory.refused(
        "bundle update", key="BND-G", quantity=30, error="update_guard"
    )
    assert refused["details"]["floor"] == "40"
    factory.ok("rework-order transition", key="RW-G", to="in_progress")
    still = factory.refused("bundle update", key="BND-G", quantity=35, error="update_guard")
    assert still["details"]["floor"] == "40"
    factory.ok("rework-order transition", key="RW-G", to="done")
    shrunk = factory.ok("bundle update", key="BND-G", quantity=30)
    assert shrunk["quantity"] == 30
