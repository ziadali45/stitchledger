"""TNA generation, status, late risk and order closing split from order rules."""

from __future__ import annotations

from datetime import date

from stitchledger import domain_dispatch as dd
from stitchledger import validate as v
from stitchledger.dates import add_business_days, business_days_between, parse_weekend
from stitchledger.domain_dispatch import OPEN_PO_WHERE
from stitchledger.errors import bad_transition, refuse
from stitchledger.records import create_record, get_record
from stitchledger.render import BoardResult, Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int

# Default time-and-action milestones as business days before ship date.
TNA_TEMPLATE: tuple[tuple[str, int], ...] = (
    ("order_confirmation", 90),
    ("fabric_booking", 80),
    ("lab_dip_approval", 70),
    ("fabric_inhouse", 45),
    ("trim_inhouse", 40),
    ("pp_sample_approval", 35),
    ("cutting_start", 30),
    ("sewing_start", 25),
    ("inline_inspection", 15),
    ("finishing_complete", 7),
    ("final_audit", 3),
    ("shipment", 0),
)


def generate_tna(session: Session, po_id: int, *, weekend: str = "sat,sun", actor: str) -> Payload:
    """Create the TNA calendar backwards from the PO ship date.

    Existing tasks are kept (idempotent by name); only missing milestones
    are inserted, so re-running after a ship-date change reports the delta
    instead of duplicating the calendar.
    """
    generate_tna_order = get_record(session, entity("purchase-order"), po_id)
    ship = v.parse_date(generate_tna_order["ship_date"], "ship_date")
    weekend_days = parse_weekend(weekend)
    created: list[Payload] = []
    existing = {
        str(row["name"])
        for row in session.fetchall("SELECT name FROM tna_tasks WHERE po_id = ?", (po_id,))
    }
    with session.transaction():
        for name, days_before in TNA_TEMPLATE:
            if name in existing:
                continue
            planned = add_business_days(ship, -days_before, weekend_days)
            task = create_record(
                session,
                entity("tna-task"),
                {"po_id": po_id, "name": name, "planned_date": planned.isoformat()},
            )
            created.append(task)
    return {
        "po": generate_tna_order["code"],
        "ship_date": ship.isoformat(),
        "created": len(created),
        "existing": len(existing),
        "rows": created,
    }


def tna_status(session: Session, po_id: int, *, as_of: date) -> BoardResult:
    tna_status_order = get_record(session, entity("purchase-order"), po_id)
    tna_status_rows = session.fetchall(
        "SELECT name, owner, planned_date, done_date, status FROM tna_tasks"
        " WHERE po_id = ? ORDER BY planned_date, id",
        (po_id,),
    )
    overdue = []
    for row in tna_status_rows:
        planned = v.parse_date(row["planned_date"], "planned_date")
        if row["status"] in {"pending", "blocked"} and planned < as_of:
            overdue.append(
                {
                    **row,
                    "days_overdue": (as_of - planned).days,
                    "business_days_overdue": business_days_between(planned, as_of),
                }
            )
    ship = v.parse_date(tna_status_order["ship_date"], "ship_date")
    return ("late" if overdue and ship <= as_of else "at_risk" if overdue else "on_track"), {
        "po": tna_status_order["code"],
        "as_of": as_of.isoformat(),
        "ship_date": ship.isoformat(),
        "days_to_ship": (ship - as_of).days,
        "tasks": len(tna_status_rows),
        "done": sum(1 for r in tna_status_rows if r["status"] == "done"),
        "overdue": len(overdue),
        "rows": overdue,
    }


def late_risk(session: Session, *, as_of: date) -> Payload:
    """Open POs whose ship date is near with matrix or audit gaps."""
    late_risk_rows = session.fetchall(
        "SELECT po.id, po.code, po.quantity, po.ship_date, po.status,"  # noqa: S608
        " COALESCE((SELECT SUM(quantity) FROM po_lines WHERE po_id = po.id), 0) AS matrix_total,"
        " COALESCE((SELECT SUM(quantity) FROM shipments WHERE po_id = po.id"
        "   AND status IN ('loaded','in_transit','delivered')), 0) AS shipped"
        + dd.ORDER_FROM + OPEN_PO_WHERE +
        " ORDER BY po.ship_date, po.id"
    )
    out = []
    for row in late_risk_rows:
        ship = v.parse_date(row["ship_date"], "ship_date")
        late_risk_days = (ship - as_of).days
        remaining = row_int(row, "quantity") - row_int(row, "shipped")
        if late_risk_days <= 14 or (remaining > 0 and late_risk_days < 0):
            out.append(
                {
                    "po": row["code"],
                    "ship_date": row["ship_date"],
                    "days_to_ship": late_risk_days,
                    "ordered": row["quantity"],
                    "shipped": row["shipped"],
                    "remaining": remaining,
                    "matrix_balanced": row_int(row, "matrix_total") == row_int(row, "quantity"),
                    "verdict": "overdue"
                    if late_risk_days < 0
                    else "due_soon"
                    if late_risk_days <= 7
                    else "watch",
                }
            )
    return {"as_of": as_of.isoformat(), "at_risk": len(out), "rows": out}


def close_order(
    session: Session, key: object, *, actor: str, allow_uninvoiced: bool = False
) -> Payload:
    """Close a shipped order only when pieces and money reconcile.

    Shipped pieces must cover the ordered quantity and any invoice
    balance must be settled. An order with no invoice at all closes
    only when the caller explicitly allows it (for example CMT work
    billed outside the system), never by omission.
    """
    with session.transaction():
        close_order_value = get_record(session, entity("purchase-order"), key)
        if close_order_value["status"] != "shipped":
            raise bad_transition(
                f"purchase-order cannot move {close_order_value['status']} -> closed",
                **{"from": str(close_order_value["status"]), "to": "closed"},
            )
        po_id = row_int(close_order_value, "id")
        ordered = row_int(close_order_value, "quantity")
        shipped = session.scalar_int(
            "SELECT COALESCE(SUM(quantity), 0) AS n FROM shipments" + dd.OPEN_PO_LINES_WHERE,  # noqa: S608
            (po_id,),
        )
        if shipped < ordered:
            refuse(
                "shipment_short",
                f"shipped {shipped} of {ordered} pieces; order stays open",
                ordered=ordered,
                shipped=shipped,
                short=ordered - shipped,
            )
        close_order_invoices = session.fetchone(
            "SELECT COUNT(*) AS invoices,"
            " COALESCE(SUM(amount_cents - paid_cents), 0) AS outstanding"
            " FROM invoices WHERE po_id = ? AND status != 'void'",
            (po_id,),
        )
        invoice_count = row_int(close_order_invoices, "invoices") if close_order_invoices else 0
        outstanding = row_int(close_order_invoices, "outstanding") if close_order_invoices else 0
        if outstanding:
            refuse(
                "invoice_outstanding",
                f"invoice balance {outstanding} cents is still outstanding",
                outstanding_cents=outstanding,
            )
        if not invoice_count and not allow_uninvoiced:
            refuse(
                "invoice_missing",
                "order has no invoice; pass --allow-uninvoiced to close anyway",
                po=str(close_order_value["code"]),
            )
        session.update(
            "purchase_orders",
            po_id,
            {"status": "closed"},
            action="purchase-order.close",
            expect={"status": "shipped"},
        )
        result = get_record(session, entity("purchase-order"), po_id)
        result["shipped_pieces"] = shipped
        result["invoices"] = invoice_count
        result["outstanding_cents"] = outstanding
        return result
