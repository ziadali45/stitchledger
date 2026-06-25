"""Generic create guards: declared cross-entity rules at write time.

Create used to accept any spec-valid row, so an invoice could name
a buyer its order never had and bundles could exceed the cut plan
they join; the DQ catalogue flagged both after the fact. Declared
create validators now refuse those rows with ``create_guard`` while
boundary-exact rows still land.
"""

from __future__ import annotations

from tests.conftest import Cli


def test_invoice_create_buyer_must_match_order(factory: Cli) -> None:
    factory.buyer("B-02", name="Second Buyer", country="FR")
    refused = factory.refused_create(
        "invoice", "INV-X", buyer_id="B-02", amount_cents="100.00", error="create_guard"
    )
    assert refused["details"]["field"] == "buyer_id"
    created = factory.create("invoice", "INV-OK", amount_cents="100.00")
    assert created["buyer_id"] == 1


def test_bundle_create_capped_by_cut_plan(factory: Cli) -> None:
    factory.cut_plan("CP-G", marker_length_m="5", plies=10, planned_qty=100)
    factory.bundle("BND-A", cut_plan_id="CP-G", quantity=60)
    refused = factory.refused_create(
        "bundle", "BND-B", cut_plan_id="CP-G", quantity=41, error="create_guard"
    )
    assert refused["details"]["field"] == "quantity"
    assert refused["details"]["floor"] == "40"
    exact = factory.bundle("BND-C", cut_plan_id="CP-G", quantity=40)
    assert exact["quantity"] == 40


def test_bundle_create_refuses_finished_plan(factory: Cli) -> None:
    factory.cut_plan("CP-G", marker_length_m="5", plies=10, planned_qty=100)
    factory.ok("cut-plan transition", key="CP-G", to="cancelled")
    refused = factory.refused_create(
        "bundle", "BND-X", cut_plan_id="CP-G", quantity=10, error="create_guard"
    )
    assert refused["details"]["field"] == "cut_plan_id"
    assert refused["details"]["floor"] == "cancelled"
