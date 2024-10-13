"""Order rules: size-matrix reconciliation, style costing, TNA calendars."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.dates import add_business_days, business_days_between, parse_weekend
from stitchledger.errors import refused
from stitchledger.records import create_record, get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int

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


def po_matrix_check(session: Session, po_id: int) -> Payload:
    """Colour/size matrix must sum to the purchase-order quantity."""
    po = get_record(session, entity("purchase-order"), po_id)
    row = session.fetchone(
        "SELECT COALESCE(SUM(quantity), 0) AS total, COUNT(*) AS lines"
        " FROM po_lines WHERE po_id = ?",
        (po_id,),
    )
    matrix_total = row_int(row, "total") if row else 0
    ordered = row_int(po, "quantity")
    return {
        "po": po["code"],
        "ordered": ordered,
        "matrix_total": matrix_total,
        "lines": row_int(row, "lines") if row else 0,
        "variance": matrix_total - ordered,
        "balanced": matrix_total == ordered,
    }


def require_matrix_balanced(session: Session, po_id: int) -> Payload:
    check = po_matrix_check(session, po_id)
    if not check["balanced"]:
        raise refused(
            "matrix_unbalanced",
            f"size matrix totals {check['matrix_total']} but PO quantity is {check['ordered']}",
            variance=check["variance"],
        )
    return check


def style_cost_rollup(
    session: Session,
    style_id: int,
    *,
    labour_rate_cents_per_minute: object,
    overhead_bp: object = 1000,
) -> Payload:
    """Cost a style from its BOM lines, SMV and declared overhead.

    Each BOM line contributes consumption x (1 + wastage) x unit cost;
    labour is SMV x rate. Exact Decimal throughout, cents rounded up once
    at the total so line items always reconcile to the headline.
    """
    style = get_record(session, entity("style"), style_id)
    rate = Decimal(v.nonnegative_int(labour_rate_cents_per_minute, "labour_rate"))
    overhead_rate = Decimal(v.bp_range(overhead_bp, "overhead_bp")) / 10_000
    lines = session.fetchall(
        "SELECT item_kind, item_code, consumption, unit, wastage_bp, unit_cost_cents"
        " FROM bom_lines WHERE style_id = ? ORDER BY id",
        (style_id,),
    )
    items: list[Payload] = []
    material = Decimal(0)
    for line in lines:
        consumption = row_decimal(line, "consumption")
        wastage = Decimal(row_int(line, "wastage_bp")) / 10_000
        cost = consumption * (1 + wastage) * Decimal(row_int(line, "unit_cost_cents"))
        material += cost
        items.append(
            {
                "item_kind": line["item_kind"],
                "item_code": line["item_code"],
                "consumption": str(consumption),
                "unit": line["unit"],
                "cost_cents": str(v.quantize(cost)),
            }
        )
    smv = row_decimal(style, "smv_minutes")
    labour = smv * rate
    subtotal = material + labour
    overhead = subtotal * overhead_rate
    total = subtotal + overhead
    total_cents = int(total.to_integral_value(rounding="ROUND_CEILING"))
    target = row_int(style, "target_cost_cents")
    return {
        "style": style["code"],
        "smv_minutes": str(smv),
        "material_cents": str(v.quantize(material)),
        "labour_cents": str(v.quantize(labour)),
        "overhead_cents": str(v.quantize(overhead)),
        "total_cost_cents": total_cents,
        "total_cost_usd": v.format_money(total_cents),
        "target_cost_cents": target,
        "variance_cents": total_cents - target if target else 0,
        "rows": items,
    }


def operation_smv_total(session: Session, style_id: int) -> Payload:
    """Bulletin SMV sum versus the style header SMV: drift is reported."""
    style = get_record(session, entity("style"), style_id)
    operation_smv_total_rows = session.fetchall(
        "SELECT machine, smv_minutes FROM operations WHERE style_id = ? ORDER BY seq", (style_id,)
    )
    total = sum((row_decimal(r, "smv_minutes") for r in operation_smv_total_rows), Decimal(0))
    by_machine: dict[str, Decimal] = {}
    for row in operation_smv_total_rows:
        machine = str(row["machine"])
        by_machine[machine] = by_machine.get(machine, Decimal(0)) + Decimal(str(row["smv_minutes"]))
    header = row_decimal(style, "smv_minutes")
    return {
        "style": style["code"],
        "operations": len(operation_smv_total_rows),
        "bulletin_smv": str(v.quantize(total, "0.0001")),
        "header_smv": str(header),
        "drift_minutes": str(v.quantize(total - header, "0.0001")),
        "by_machine": {
            name: str(v.quantize(val, "0.0001")) for name, val in sorted(by_machine.items())
        },
    }


def generate_tna(session: Session, po_id: int, *, weekend: str = "sat,sun", actor: str) -> Payload:
    """Create the TNA calendar backwards from the PO ship date.

    Existing tasks are kept (idempotent by name); only missing milestones
    are inserted, so re-running after a ship-date change reports the delta
    instead of duplicating the calendar.
    """
    po = get_record(session, entity("purchase-order"), po_id)
    ship = v.parse_date(po["ship_date"], "ship_date")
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
        "po": po["code"],
        "ship_date": ship.isoformat(),
        "created": len(created),
        "existing": len(existing),
        "rows": created,
    }


def tna_status(session: Session, po_id: int, *, as_of: date) -> Payload:
    po = get_record(session, entity("purchase-order"), po_id)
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
    ship = v.parse_date(po["ship_date"], "ship_date")
    return {
        "po": po["code"],
        "as_of": as_of.isoformat(),
        "ship_date": ship.isoformat(),
        "days_to_ship": (ship - as_of).days,
        "tasks": len(tna_status_rows),
        "done": sum(1 for r in tna_status_rows if r["status"] == "done"),
        "overdue": len(overdue),
        "verdict": "late" if overdue and ship <= as_of else "at_risk" if overdue else "on_track",
        "rows": overdue,
    }


def late_risk(session: Session, *, as_of: date) -> Payload:
    """Open POs whose ship date is near with matrix or audit gaps."""
    late_risk_rows = session.fetchall(
        "SELECT po.id, po.code, po.quantity, po.ship_date, po.status,"
        " COALESCE((SELECT SUM(quantity) FROM po_lines WHERE po_id = po.id), 0) AS matrix_total,"
        " COALESCE((SELECT SUM(quantity) FROM shipments WHERE po_id = po.id"
        "   AND status IN ('loaded','in_transit','delivered')), 0) AS shipped"
        " FROM purchase_orders po"
        " WHERE po.status IN ('confirmed', 'in_production')"
        " ORDER BY po.ship_date, po.id"
    )
    out = []
    for row in late_risk_rows:
        ship = v.parse_date(row["ship_date"], "ship_date")
        days = (ship - as_of).days
        remaining = row_int(row, "quantity") - row_int(row, "shipped")
        if days <= 14 or (remaining > 0 and days < 0):
            out.append(
                {
                    "po": row["code"],
                    "ship_date": row["ship_date"],
                    "days_to_ship": days,
                    "ordered": row["quantity"],
                    "shipped": row["shipped"],
                    "remaining": remaining,
                    "matrix_balanced": row_int(row, "matrix_total") == row_int(row, "quantity"),
                    "verdict": "overdue" if days < 0 else "due_soon" if days <= 7 else "watch",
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
        po = get_record(session, entity("purchase-order"), key)
        if po["status"] != "shipped":
            raise refused(
                "bad_transition",
                f"purchase-order cannot move {po['status']} -> closed",
                **{"from": str(po["status"]), "to": "closed"},
            )
        po_id = row_int(po, "id")
        ordered = row_int(po, "quantity")
        shipped = session.scalar_int(
            "SELECT COALESCE(SUM(quantity), 0) AS n FROM shipments"
            " WHERE po_id = ? AND status != 'cancelled'",
            (po_id,),
        )
        if shipped < ordered:
            raise refused(
                "shipment_short",
                f"shipped {shipped} of {ordered} pieces; order stays open",
                ordered=ordered,
                shipped=shipped,
                short=ordered - shipped,
            )
        invoices = session.fetchone(
            "SELECT COUNT(*) AS invoices,"
            " COALESCE(SUM(amount_cents - paid_cents), 0) AS outstanding"
            " FROM invoices WHERE po_id = ? AND status != 'void'",
            (po_id,),
        )
        invoice_count = row_int(invoices, "invoices") if invoices else 0
        outstanding = row_int(invoices, "outstanding") if invoices else 0
        if outstanding:
            raise refused(
                "invoice_outstanding",
                f"invoice balance {outstanding} cents is still outstanding",
                outstanding_cents=outstanding,
            )
        if not invoice_count and not allow_uninvoiced:
            raise refused(
                "invoice_missing",
                "order has no invoice; pass --allow-uninvoiced to close anyway",
                po=str(po["code"]),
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
