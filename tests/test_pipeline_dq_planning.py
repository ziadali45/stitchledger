"""Planning data-quality assertions: seeded pass, legacy rows fail."""

from __future__ import annotations

import sqlite3

import pytest

from tests.conftest import Cli, accept_final, assert_dq_row, produce


def _seed_planning(factory: Cli) -> None:
    factory.tna_task(name="Fabric approval", owner="Merch", planned_date="2026-03-20")
    factory.shipment_booking()
    factory.line_operator(operator_code="OP-01", name="Mona", efficiency_bp=9200)
    produce(factory, 500, defects=10)
    factory.carton(quantity=600, gross_weight_kg="180")
    factory.carton("CTN-2", quantity=100, gross_weight_kg="30")
    accept_final(factory)
    factory.shipment(quantity=600, tracking_ref="MSKU-9")
    factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")


FAILING_ROWS = [
    (
        "dq_tna_planned_after_ship",
        "tna_tasks_planned_after_ship",
        "UPDATE tna_tasks SET planned_date = '2026-04-15'",
    ),
    (
        "dq_tna_done_after_ship",
        "tna_tasks_done_after_ship",
        "UPDATE tna_tasks SET status = 'done', done_date = '2026-04-15'",
    ),
    (
        "dq_tna_waived_done_date",
        "tna_tasks_waived_with_done_date",
        "UPDATE tna_tasks SET status = 'waived', done_date = '2026-03-21'",
    ),
    (
        "dq_tna_blocked_closed_order",
        "blocked_tna_on_closed_orders",
        "UPDATE tna_tasks SET status = 'blocked' WHERE id IN "
        "(SELECT t.id FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id "
        "WHERE po.code = 'PO-1')",
    ),
    (
        "dq_tna_planned_before_order",
        "tna_tasks_planned_before_order",
        "UPDATE tna_tasks SET planned_date = '2025-12-01'",
    ),
    (
        "dq_booking_cutoff_after_ship",
        "booking_cutoffs_after_ship_date",
        "UPDATE shipment_bookings SET cutoff_date = '2026-04-15'",
    ),
    (
        "dq_shipment_before_order",
        "shipments_before_order_date",
        "UPDATE shipments SET ship_date = '2025-12-01'",
    ),
    (
        "dq_carton_held_linked",
        "held_cartons_linked_to_shipments",
        "UPDATE cartons SET status = 'held' WHERE code = 'CTN-1'",
    ),
    (
        "dq_line_idle_roster",
        "active_operators_on_idle_lines",
        "UPDATE sewing_lines SET status = 'idle' WHERE code = 'L-1'",
    ),
    (
        "dq_production_future_entry",
        "production_entries_after_as_of",
        "UPDATE production_entries SET entry_date = '2026-06-01'",
    ),
]


@pytest.mark.parametrize(("kind", "key", "corruption"), FAILING_ROWS)
def test_planning_dq_assertions(factory: Cli, kind: str, key: str, corruption: str) -> None:
    _seed_planning(factory)
    if kind == "dq_tna_blocked_closed_order":
        # Seed the closed order; the corruption blocks its task.
        with sqlite3.connect(factory.db_path) as conn:
            conn.execute("UPDATE purchase_orders SET status = 'closed' WHERE code = 'PO-1'")
    assert_dq_row(factory, kind, key, corruption)
