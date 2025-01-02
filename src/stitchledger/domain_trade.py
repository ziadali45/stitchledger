"""Trade finance: LC milestones, cost-actual variance, buyer scorecard.

An LC milestone amount is derived from the purchase-order value and its
basis-point share at creation; generic create cannot write the amount.
Milestone shares for one order can never exceed 100% in total, and the
final milestone absorbs rounding so scheduled amounts sum exactly to
the order value when shares total 100%.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

from stitchledger import validate as v
from stitchledger.errors import refused
from stitchledger.records import create_record, get_record, resolve_ref
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int


def po_value_cents(po: dict[str, object]) -> int:
    return row_int(po, "quantity") * row_int(po, "unit_price_cents")


def _milestone_rows(session: Session, po_id: int) -> list[Payload]:
    return session.fetchall(
        "SELECT id, code, name, pct_bp, amount_cents, due_date, status FROM lc_milestones"
        " WHERE po_id = ? ORDER BY due_date, id",
        (po_id,),
    )


def create_lc_milestone(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Create one milestone with amount derived from PO value and share."""
    with session.transaction():
        po_id = resolve_ref(session, "purchase_orders", raw.get("po_id"), "po_id")
        create_lc_order = get_record(session, entity("purchase-order"), po_id)
        pct_bp = v.bp_range(raw.get("pct_bp", 0), "pct_bp")
        existing = _milestone_rows(session, po_id)
        allocated_bp = sum(row_int(row, "pct_bp") for row in existing)
        if allocated_bp + pct_bp > 10000:
            raise refused(
                "lc_over_allocated",
                f"milestone shares would total {allocated_bp + pct_bp} bp, over 10000",
                allocated_bp=allocated_bp,
            )
        create_lc_value = po_value_cents(create_lc_order)
        allocated_cents = sum(row_int(row, "amount_cents") for row in existing)
        if allocated_bp + pct_bp == 10000:
            # Final milestone absorbs rounding: schedule sums to order value.
            create_lc_amount = create_lc_value - allocated_cents
        else:
            create_lc_amount = int(
                (Decimal(create_lc_value) * Decimal(pct_bp) / Decimal(10000)).to_integral_value(
                    rounding=ROUND_HALF_EVEN
                )
            )
        record = create_record(
            session,
            entity("lc-milestone"),
            {**raw, "po_id": po_id, "pct_bp": pct_bp, "amount_cents": create_lc_amount},
            internal=True,
        )
        record["po_value_cents"] = create_lc_value
        record["allocated_bp"] = allocated_bp + pct_bp
        return record


def lc_schedule(session: Session, po_id: int, *, as_of: date) -> Payload:
    """Milestone schedule with due/overdue derivation as of a date."""
    lc_schedule_order = get_record(session, entity("purchase-order"), po_id)
    lc_schedule_rows = _milestone_rows(session, po_id)
    lc_schedule_value = po_value_cents(lc_schedule_order)
    scheduled = sum(row_int(row, "amount_cents") for row in lc_schedule_rows)
    paid = sum(row_int(row, "amount_cents") for row in lc_schedule_rows if row["status"] == "paid")
    claimed = sum(
        row_int(row, "amount_cents") for row in lc_schedule_rows if row["status"] == "claimed"
    )
    overdue = [
        row
        for row in lc_schedule_rows
        if row["status"] in {"pending", "due", "overdue"}
        and v.parse_date(row["due_date"], "due_date") < as_of
    ]
    return {
        "po": lc_schedule_order["code"],
        "po_value_cents": lc_schedule_value,
        "scheduled_cents": scheduled,
        "unscheduled_cents": lc_schedule_value - scheduled,
        "allocated_bp": sum(row_int(row, "pct_bp") for row in lc_schedule_rows),
        "claimed_cents": claimed,
        "paid_cents": paid,
        "outstanding_cents": scheduled - paid,
        "overdue": [row["code"] for row in overdue],
        "rows": lc_schedule_rows,
        "verdict": "overdue" if overdue else "scheduled" if lc_schedule_rows else "none",
    }


def move_lc_milestone(session: Session, key: object, *, to_status: str, actor: str) -> Payload:
    """Claim or pay a milestone through its guarded transitions."""
    allowed = {"claimed": {"due", "overdue"}, "paid": {"claimed"}}
    if to_status not in allowed:
        raise refused("bad_transition", f"milestone cannot move to {to_status} here")
    with session.transaction():
        milestone = get_record(session, entity("lc-milestone"), key)
        if milestone["status"] not in allowed[to_status]:
            raise refused(
                "bad_transition",
                f"lc-milestone is {milestone['status']}, cannot move to {to_status}",
            )
        session.update(
            "lc_milestones",
            row_int(milestone, "id"),
            {"status": to_status},
            action=f"lc-milestone.{to_status}",
            expect={"status": str(milestone["status"])},
        )
        return get_record(session, entity("lc-milestone"), row_int(milestone, "id"))


def cost_variance(session: Session, po_id: int) -> Payload:
    """Actual cost by category versus target cost and order value."""
    cost_variance_order = get_record(session, entity("purchase-order"), po_id)
    style = get_record(session, entity("style"), row_int(cost_variance_order, "style_id"))
    cost_variance_rows = session.fetchall(
        "SELECT category, SUM(amount_cents) AS total, COUNT(*) AS entries"
        " FROM cost_actuals WHERE po_id = ? GROUP BY category ORDER BY category",
        (po_id,),
    )
    actual = sum(row_int(row, "total") for row in cost_variance_rows)
    cost_variance_quantity = row_int(cost_variance_order, "quantity")
    target_per_garment = row_int(style, "target_cost_cents")
    target_total = target_per_garment * cost_variance_quantity
    cost_variance_value = po_value_cents(cost_variance_order)
    per_garment = (
        Decimal(actual) / Decimal(cost_variance_quantity) if cost_variance_quantity else Decimal(0)
    )
    return {
        "po": cost_variance_order["code"],
        "quantity": cost_variance_quantity,
        "po_value_cents": cost_variance_value,
        "target_cost_cents_per_garment": target_per_garment,
        "target_total_cents": target_total,
        "actual_total_cents": actual,
        "actual_per_garment_cents": str(v.quantize(per_garment, "0.01")),
        "variance_cents": actual - target_total,
        "variance_pct": str(
            v.quantize(Decimal(actual - target_total) * 100 / Decimal(target_total), "0.01")
        )
        if target_total
        else "0",
        "margin_cents": cost_variance_value - actual,
        "margin_pct": str(
            v.quantize(
                Decimal(cost_variance_value - actual) * 100 / Decimal(cost_variance_value), "0.01"
            )
        )
        if cost_variance_value
        else "0",
        "rows": cost_variance_rows,
        "verdict": "over_target" if target_total and actual > target_total else "within_target",
    }


def buyer_scorecard(session: Session, buyer_id: int, *, as_of: date) -> Payload:
    """Orders, shipment punctuality, payment behaviour and findings."""
    buyer = get_record(session, entity("buyer"), buyer_id)
    buyer_scorecard_orders = session.fetchall(
        "SELECT id, code, quantity, unit_price_cents, ship_date, status FROM purchase_orders"
        " WHERE buyer_id = ? ORDER BY ship_date",
        (buyer_id,),
    )
    order_value = sum(po_value_cents(order) for order in buyer_scorecard_orders)
    open_orders = [
        o for o in buyer_scorecard_orders if o["status"] in {"confirmed", "in_production"}
    ]
    late_open = [o for o in open_orders if v.parse_date(o["ship_date"], "ship_date") < as_of]
    buyer_scorecard_invoices = session.fetchall(
        "SELECT amount_cents, paid_cents, due_date, status FROM invoices WHERE buyer_id = ?",
        (buyer_id,),
    )
    invoiced = sum(
        row_int(row, "amount_cents") for row in buyer_scorecard_invoices if row["status"] != "void"
    )
    paid = sum(
        row_int(row, "paid_cents") for row in buyer_scorecard_invoices if row["status"] != "void"
    )
    overdue_invoices = [
        row
        for row in buyer_scorecard_invoices
        if row["status"] in {"issued", "part_paid", "overdue"}
        and v.parse_date(row["due_date"], "due_date") < as_of
        and row_int(row, "paid_cents") < row_int(row, "amount_cents")
    ]
    findings = session.fetchall(
        "SELECT severity, status FROM audit_findings WHERE buyer_id = ?", (buyer_id,)
    )
    open_findings = [f for f in findings if f["status"] != "closed"]
    critical_open = [f for f in open_findings if f["severity"] == "critical"]
    return {
        "buyer": buyer["code"],
        "status": buyer["status"],
        "orders": len(buyer_scorecard_orders),
        "open_orders": len(open_orders),
        "late_open_orders": [o["code"] for o in late_open],
        "order_value_cents": order_value,
        "invoiced_cents": invoiced,
        "paid_cents": paid,
        "outstanding_cents": invoiced - paid,
        "overdue_invoices": len(overdue_invoices),
        "open_findings": len(open_findings),
        "critical_open_findings": len(critical_open),
        "verdict": "attention" if late_open or overdue_invoices or critical_open else "healthy",
    }
