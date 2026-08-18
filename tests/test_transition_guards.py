"""Transition guards: dependent records refuse a status move.

The transition graph says which moves exist; these guards say when
a move would contradict records that depend on the row -- an invoice
with payment recorded, a finding whose CAPA actions are still open,
a bundle still at the cut stage, an order with shipments, invoices
or production behind it, a buyer or style with open orders, a
machine with open jobs, a line with operators still assigned. Each
refusal is the typed ``transition_guard`` code at exit 1, the row
keeps its status, and the same move lands once the blocker clears.
"""

from __future__ import annotations

import sqlite3

from tests.conftest import (
    Cli,
    close,
    cut_plan,
    finding_with_capa,
    make_invoice,
    mark_absent,
    operator,
    refused_call,
    second_order,
)


def test_invoice_with_payment_cannot_void(factory: Cli) -> None:
    make_invoice(factory, amount="1000.00")
    factory.ok("invoice pay", key="INV-1", amount="400.00")
    # Payment moves the invoice to part_paid, which the graph
    # already keeps from void.
    factory.refused("invoice transition", key="INV-1", to="void", error="bad_transition")
    # An imported or legacy row can still read issued with payment
    # recorded; the guard refuses that void by name.
    make_invoice(factory, code="INV-2", amount="100.00")
    with sqlite3.connect(factory.db_path) as conn:
        conn.execute("UPDATE invoices SET paid_cents = 100 WHERE code = 'INV-2'")
    refused = factory.refused(
        "invoice transition", key="INV-2", to="void", error="transition_guard"
    )
    assert refused["details"] == {"entity": "invoice", "to": "void", "blockers": 1}
    assert factory.ok("invoice show", key="INV-2")["status"] == "issued"
    # An unpaid invoice still voids.
    make_invoice(factory, code="INV-3", amount="100.00")
    assert factory.ok("invoice transition", key="INV-3", to="void")["status"] == "void"


def test_finding_cannot_verify_while_capa_open(factory: Cli) -> None:
    finding_with_capa(factory)
    factory.ok("audit-finding transition", key="FND-1", to="corrective_action")
    refused = factory.refused(
        "audit-finding transition", key="FND-1", to="verified", error="transition_guard"
    )
    assert refused["details"]["blockers"] == 2
    assert factory.ok("audit-finding show", key="FND-1")["status"] == "corrective_action"
    for code in ("CAPA-1", "CAPA-2"):
        factory.ok("capa-action transition", key=code, to="in_progress")
        factory.ok("capa-action transition", key=code, to="done")
    verified = factory.ok("audit-finding transition", key="FND-1", to="verified")
    assert verified["status"] == "verified"


def test_bundle_cannot_complete_at_cut_stage(factory: Cli) -> None:
    cut_plan(factory)
    factory.bundle("BND-1", quantity=50)
    refused = factory.refused(
        "bundle transition", key="BND-1", to="complete", error="transition_guard"
    )
    assert refused["details"]["blockers"] == 1
    assert factory.ok("bundle show", key="BND-1")["status"] == "open"
    factory.ok("bundle move", key="BND-1", to_stage="sewing")
    assert factory.ok("bundle transition", key="BND-1", to="complete")["status"] == "complete"


def test_order_cannot_cancel_with_dependents(factory: Cli) -> None:
    make_invoice(factory, amount="100.00")
    refused = factory.refused(
        "purchase-order transition", key="PO-1", to="cancelled", error="transition_guard"
    )
    assert refused["details"]["blockers"] == 1
    assert factory.ok("purchase-order show", key="PO-1")["status"] == "confirmed"

    second_order(factory, "PO-2")
    factory.production_entry(po_id="PO-2", produced=10, operators_present=5)
    factory.refused(
        "purchase-order transition", key="PO-2", to="cancelled", error="transition_guard"
    )

    second_order(factory, "PO-3")
    factory.inspection("INS-3", po_id="PO-3", lot_size=500, aql="2.5")
    close(factory, "INS-3", 0)
    factory.carton("CTN-3", po_id="PO-3", quantity=10, gross_weight_kg="5")
    factory.shipment("SHP-3", po_id="PO-3", quantity=10)
    factory.refused(
        "purchase-order transition", key="PO-3", to="cancelled", error="transition_guard"
    )

    # A void invoice is history, not a dependent: cancellation lands.
    second_order(factory, "PO-4")
    factory.invoice("INV-4", po_id="PO-4", amount_cents="100.00")
    factory.ok("invoice transition", key="INV-4", to="void")
    cancelled = factory.ok("purchase-order transition", key="PO-4", to="cancelled")
    assert cancelled["status"] == "cancelled"


def test_buyer_and_style_cannot_close_with_open_orders(factory: Cli) -> None:
    from stitchledger.records import transition_record
    from stitchledger.specs import entity
    from stitchledger.store import Session

    session = Session.connect(factory.db_path)
    try:
        error = refused_call(
            transition_record, session, entity("buyer"), "B-01", "closed", actor="amina"
        )
    finally:
        session.close()
    assert error.code == "transition_guard"
    assert error.exit_code == 1
    factory.refused(
        "style transition", key="ST-100", to="discontinued", error="transition_guard"
    )
    assert factory.ok("buyer show", key="B-01")["status"] == "active"
    assert factory.ok("style show", key="ST-100")["status"] == "development"

    factory.ok("purchase-order transition", key="PO-1", to="cancelled")
    assert factory.ok("buyer transition", key="B-01", to="closed")["status"] == "closed"
    discontinued = factory.ok("style transition", key="ST-100", to="discontinued")
    assert discontinued["status"] == "discontinued"


def test_machine_cannot_retire_with_open_jobs(factory: Cli) -> None:
    factory.machine("M-1")
    factory.maintenance_job("JOB-1", scheduled_date="2026-03-25")
    refused = factory.refused(
        "machine transition", key="M-1", to="retired", error="transition_guard"
    )
    assert refused["details"]["blockers"] == 1
    factory.ok("maintenance-job transition", key="JOB-1", to="in_progress")
    factory.refused("machine transition", key="M-1", to="retired", error="transition_guard")
    factory.ok("maintenance-job transition", key="JOB-1", to="cancelled")
    assert factory.ok("machine transition", key="M-1", to="retired")["status"] == "retired"


def test_line_cannot_enter_maintenance_with_roster(factory: Cli) -> None:
    operator(factory, "L-1", "OP-1", "A", 9000)
    refused = factory.refused(
        "sewing-line transition", key="L-1", to="maintenance", error="transition_guard"
    )
    assert refused["details"]["blockers"] == 1
    assert factory.ok("sewing-line show", key="L-1")["status"] == "active"
    # An absent operator is not on the active roster the line runs
    # with, so maintenance may proceed.
    mark_absent(factory, "OP-1")
    moved = factory.ok("sewing-line transition", key="L-1", to="maintenance")
    assert moved["status"] == "maintenance"
