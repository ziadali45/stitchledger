"""Fanout regressions: two child rows must not multiply parent sums.

Each report here joins a parent to a child collection; seeding at
least two children per parent is what exposes a missing
pre-aggregation, so every case states both children explicitly.
"""

from __future__ import annotations

import sqlite3

from tests.conftest import Cli, cut_plan


def _only(factory: Cli, name: str) -> dict:
    rows = factory.ok("report run", name=name, as_of="2026-04-10")["rows"]
    assert len(rows) == 1, (name, rows)
    return rows[0]


def test_cutting_progress_planned_counted_once(factory: Cli) -> None:
    cut_plan(factory, planned_qty=1000)
    factory.bundle("BND-1", quantity=30)
    factory.bundle("BND-2", quantity=20)
    assert _only(factory, "cutting-progress") == {"po": "PO-1", "planned": 1000, "bundled": 50}


def test_carton_shipment_cover_children_not_crossed(final_accepted: Cli) -> None:
    factory = final_accepted
    factory.carton("CTN-1", quantity=100, gross_weight_kg="10")
    factory.carton("CTN-2", quantity=200, gross_weight_kg="20")
    factory.shipment("SHP-1", quantity=150, ship_date="2026-04-01")
    factory.shipment("SHP-2", quantity=150, ship_date="2026-04-02")
    row = _only(factory, "carton-shipment-cover")
    assert (row["cartons"], row["packed_pieces"], row["shipped_pieces"]) == (2, 300, 300)


def test_invoice_shipment_lag_invoices_counted_once(final_accepted: Cli) -> None:
    factory = final_accepted
    factory.carton("CTN-1", quantity=1000, gross_weight_kg="420")
    factory.shipment("SHP-1", quantity=400, ship_date="2026-04-01")
    factory.shipment("SHP-2", quantity=600, ship_date="2026-04-03")
    factory.invoice("INV-1", amount_cents="100.00", issued_date="2026-04-05")
    factory.invoice("INV-2", amount_cents="200.00", issued_date="2026-04-07")
    row = _only(factory, "invoice-shipment-lag")
    # Lag is measured from the latest shipment (2026-04-03): 2 and 4 days.
    assert (row["invoices"], row["billed_cents"], row["avg_lag_days"]) == (2, 30000, "3.00")


def test_roll_order_allocation_roll_length_counted_once(roll_inspected: Cli) -> None:
    roll_inspected.reservation("RSV-1", metres="100")
    roll_inspected.reservation("RSV-2", metres="200")
    row = _only(roll_inspected, "roll-order-allocation")
    assert (row["reservations"], row["reserved_length_m"]) == (2, "1500.0")


def test_bookings_by_carrier_order_quantity_counted_once(factory: Cli) -> None:
    factory.shipment_booking("BK-1", carrier="Maersk", cutoff_date="2026-03-27")
    factory.purchase_order("PO-2", quantity=500)
    factory.shipment_booking("BK-2", carrier="Maersk", po_id="PO-2", cutoff_date="2026-03-28")
    # A legacy second active booking for PO-1, as pre-guard rows arrive.
    with sqlite3.connect(factory.db_path) as conn:
        conn.execute(
            "UPDATE shipment_bookings SET po_id = (SELECT id FROM purchase_orders"
            " WHERE code = 'PO-1') WHERE code = 'BK-2'"
        )
    row = _only(factory, "bookings-by-carrier")
    assert (row["bookings"], row["orders"], row["quantity"]) == (2, 1, 1000)


def test_shade_lot_depth_roll_length_counted_once(roll_inspected: Cli) -> None:
    roll_inspected.reservation("RSV-1", metres="100")
    roll_inspected.reservation("RSV-2", metres="200")
    row = _only(roll_inspected, "supply-shade-lot-depth")
    assert (row["rolls"], row["length_m"], row["reserved_orders"]) == (1, "1500.0", 1)


def test_remnant_recovery_roll_length_counted_once(factory: Cli) -> None:
    factory.remnant("REM-1", metres="15")
    factory.remnant("REM-2", metres="15")
    row = _only(factory, "supply-remnant-recovery")
    assert (row["remnants"], row["remnant_m"], row["recovery_pct"]) == (2, "30.0", "2.00")
