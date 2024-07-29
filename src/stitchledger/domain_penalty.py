"""Late-delivery penalty accrual, debit notes and exposure.

The buyer clause is basis points of order value per late week, capped
at a factory-wide share of order value. Accruals are computed, never
typed: one row per order per late week, unique in the schema, so the
nightly accrual run is idempotent. Waiving needs an approver and a
reason; collecting runs through a debit note whose amount is the sum
of the accruals it invoices, so the note can never disagree with the
accrual ledger.
"""

from __future__ import annotations

import math
from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import refused
from stitchledger.records import create_record, get_record
from stitchledger.specs import entity
from stitchledger.store import Session, row_int

DEFAULT_CAP_BP = 1000  # 10% of order value unless the factory tunes it


def _cap_bp(session: Session) -> int:
    raw = session.get_setting("penalty_cap_bp")
    return v.bp_range(raw, "penalty_cap_bp") if raw else DEFAULT_CAP_BP


def accrual_amount(order_value_cents: int, penalty_bp: int, week_no: int, cap_bp: int) -> int:
    """Cumulative penalty through a late week, exact cents, capped."""
    uncapped = Decimal(order_value_cents) * Decimal(penalty_bp) * week_no / 10_000
    cap = Decimal(order_value_cents) * Decimal(cap_bp) / 10_000
    return int(min(uncapped, cap).quantize(Decimal("1")))


def _order_value(po: dict[str, object]) -> int:
    return row_int(po, "quantity") * row_int(po, "unit_price_cents")


def create_accrual(session: Session, raw: dict[str, object], *, actor: str) -> dict[str, object]:
    """Accrue one late week for an order from its penalty clause."""
    days_late = v.nonnegative_int(raw.get("days_late"), "days_late")
    if days_late == 0:
        raise refused("not_late", "days_late is zero; nothing to accrue")
    week_no = v.positive_int(raw.get("week_no"), "week_no")
    if week_no != math.ceil(days_late / 7):
        raise refused(
            "week_mismatch",
            f"week_no {week_no} does not match {days_late} late days",
            expected_week=math.ceil(days_late / 7),
        )
    with session.transaction():
        po = get_record(session, entity("purchase-order"), raw.get("po_id"))
        penalty_bp = row_int(po, "penalty_bp_per_week")
        if penalty_bp == 0:
            raise refused("no_penalty_clause", "order carries no late-penalty clause")
        existing = session.fetchone(
            "SELECT code FROM penalty_accruals WHERE po_id = ? AND week_no = ?",
            (row_int(po, "id"), week_no),
        )
        if existing:
            raise refused("accrual_exists", f"week {week_no} already accrued as {existing['code']}")
        amount = accrual_amount(_order_value(po), penalty_bp, week_no, _cap_bp(session))
        # Each row carries the incremental week charge so summing rows
        # never double-counts earlier weeks.
        prior = accrual_amount(_order_value(po), penalty_bp, week_no - 1, _cap_bp(session))
        record = create_record(
            session,
            entity("penalty-accrual"),
            {**raw, "amount_cents": amount - prior},
            actor=actor,
            internal=True,
        )
        record["po_code"] = po["code"]
        record["cumulative_cents"] = amount
        record["amount_usd"] = v.format_money(amount - prior)
        return record


def accrue_penalties(session: Session, *, as_of: date, actor: str) -> dict[str, object]:
    """Accrue every missing late week for open orders as of a date.

    Two set-based reads (late orders, existing accrual weeks) decide the
    work; inserts then run in one transaction. Re-running the same date
    creates nothing, which is what makes it safe as a scheduled job.
    """
    orders = session.fetchall(
        "SELECT id, code, quantity, unit_price_cents, ship_date, penalty_bp_per_week"
        " FROM purchase_orders"
        " WHERE status IN ('confirmed', 'in_production', 'shipped')"
        " AND penalty_bp_per_week > 0 AND ship_date < ? ORDER BY ship_date, code",
        (as_of.isoformat(),),
    )
    existing = {
        (row_int(row, "po_id"), row_int(row, "week_no"))
        for row in session.fetchall("SELECT po_id, week_no FROM penalty_accruals")
    }
    created: list[dict[str, object]] = []
    with session.transaction():
        for po in orders:
            days_late = (as_of - v.parse_date(po["ship_date"], "ship_date")).days
            for week_no in range(1, math.ceil(days_late / 7) + 1):
                if (row_int(po, "id"), week_no) in existing:
                    continue
                record = create_accrual(
                    session,
                    {
                        "code": f"PEN-{po['code']}-W{week_no}",
                        "po_id": row_int(po, "id"),
                        "week_no": week_no,
                        "days_late": min(days_late, week_no * 7),
                        "accrued_date": as_of.isoformat(),
                    },
                    actor=actor,
                )
                created.append(
                    {
                        "code": record["code"],
                        "po_code": po["code"],
                        "week_no": week_no,
                        "amount_cents": record["amount_cents"],
                    }
                )
    total = sum(row_int(row, "amount_cents") for row in created)
    return {
        "as_of": as_of.isoformat(),
        "created": created,
        "created_count": len(created),
        "created_cents": total,
        "created_usd": v.format_money(total),
        "verdict": "accrued" if created else "nothing_due",
    }


def waive_accrual(
    session: Session, accrual_id: int, *, reason: str, actor: str
) -> dict[str, object]:
    """Waive an accrued penalty with a recorded reason (approver only)."""
    text = v.require_text(reason, "reason")
    with session.transaction():
        accrual = get_record(session, entity("penalty-accrual"), accrual_id)
        if accrual["status"] != "accrued":
            raise refused(
                "bad_transition", f"accrual is {accrual['status']}; only accrued can waive"
            )
        session.update(
            "penalty_accruals",
            accrual_id,
            {"status": "waived", "waiver_reason": text},
            actor=actor,
            action="penalty-accrual.waive",
            expect={"status": "accrued"},
        )
        waived = get_record(session, entity("penalty-accrual"), accrual_id)
        waived["verdict"] = "waived"
        return waived


def penalty_exposure(session: Session, *, as_of: date) -> dict[str, object]:
    """Open penalty exposure by order with next-week projection."""
    rows = session.fetchall(
        "SELECT po.code AS po_code, b.code AS buyer_code, po.ship_date,"
        " po.quantity * po.unit_price_cents AS order_value_cents,"
        " po.penalty_bp_per_week,"
        " COALESCE(SUM(CASE WHEN pa.status = 'accrued' THEN pa.amount_cents END), 0)"
        "   AS accrued_cents,"
        " COALESCE(SUM(CASE WHEN pa.status = 'invoiced' THEN pa.amount_cents END), 0)"
        "   AS invoiced_cents,"
        " COALESCE(SUM(CASE WHEN pa.status = 'waived' THEN pa.amount_cents END), 0)"
        "   AS waived_cents,"
        " COALESCE(MAX(pa.week_no), 0) AS weeks_accrued"
        " FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id"
        " LEFT JOIN penalty_accruals pa ON pa.po_id = po.id"
        " WHERE po.penalty_bp_per_week > 0"
        " AND po.status IN ('confirmed', 'in_production', 'shipped')"
        " GROUP BY po.id ORDER BY po.ship_date, po.code"
    )
    cap_bp = _cap_bp(session)
    exposure: list[dict[str, object]] = []
    for row in rows:
        weeks = row_int(row, "weeks_accrued")
        value = row_int(row, "order_value_cents")
        bp = row_int(row, "penalty_bp_per_week")
        next_week = accrual_amount(value, bp, weeks + 1, cap_bp) - accrual_amount(
            value, bp, weeks, cap_bp
        )
        open_cents = row_int(row, "accrued_cents") + row_int(row, "invoiced_cents")
        exposure.append(
            {
                "po_code": row["po_code"],
                "buyer_code": row["buyer_code"],
                "ship_date": row["ship_date"],
                "order_value_cents": value,
                "weeks_accrued": weeks,
                "accrued_cents": row_int(row, "accrued_cents"),
                "invoiced_cents": row_int(row, "invoiced_cents"),
                "waived_cents": row_int(row, "waived_cents"),
                "open_cents": open_cents,
                "open_usd": v.format_money(open_cents),
                "next_week_cents": next_week,
                "cap_cents": accrual_amount(value, bp, 10_000, cap_bp),
            }
        )
    total_open = sum(row_int(row, "open_cents") for row in exposure)
    return {
        "as_of": as_of.isoformat(),
        "rows": exposure,
        "total_open_cents": total_open,
        "total_open_usd": v.format_money(total_open),
        "verdict": "exposure" if total_open else "clear",
    }


def issue_debit_note(session: Session, raw: dict[str, object], *, actor: str) -> dict[str, object]:
    """Invoice every accrued penalty week of an order on one debit note."""
    with session.transaction():
        po = get_record(session, entity("purchase-order"), raw.get("po_id"))
        accrued = session.fetchall(
            "SELECT id, amount_cents FROM penalty_accruals"
            " WHERE po_id = ? AND status = 'accrued' ORDER BY week_no",
            (row_int(po, "id"),),
        )
        if not accrued:
            raise refused("nothing_accrued", "order has no accrued penalty weeks to invoice")
        total = sum(row_int(row, "amount_cents") for row in accrued)
        note = create_record(
            session,
            entity("debit-note"),
            {**raw, "amount_cents": total},
            actor=actor,
            internal=True,
        )
        for row in accrued:
            session.update(
                "penalty_accruals",
                row_int(row, "id"),
                {"status": "invoiced"},
                actor=actor,
                action="penalty-accrual.invoice",
                expect={"status": "accrued"},
            )
        note["po_code"] = po["code"]
        note["accruals_invoiced"] = len(accrued)
        note["amount_usd"] = v.format_money(total)
        return note


def settle_debit_note(
    session: Session, note_id: int, *, amount: str, actor: str
) -> dict[str, object]:
    """Record a debit-note payment; full payment settles its accruals."""
    cents = v.money_range(amount, "amount")
    with session.transaction():
        note = get_record(session, entity("debit-note"), note_id)
        if note["status"] != "accepted":
            raise refused(
                "bad_transition", f"debit note is {note['status']}; only accepted can settle"
            )
        outstanding = row_int(note, "amount_cents") - row_int(note, "paid_cents")
        if cents > outstanding:
            raise refused(
                "overpayment",
                f"payment exceeds outstanding {v.format_money(outstanding)}",
                outstanding_cents=outstanding,
            )
        paid = row_int(note, "paid_cents") + cents
        settled = paid == row_int(note, "amount_cents")
        session.update(
            "debit_notes",
            note_id,
            {"paid_cents": paid, "status": "settled" if settled else "accepted"},
            actor=actor,
            action="debit-note.settle",
            expect={"status": "accepted", "paid_cents": row_int(note, "paid_cents")},
        )
        if settled:
            session.execute(
                "UPDATE penalty_accruals SET status = 'settled'"
                " WHERE po_id = ? AND status = 'invoiced'",
                (row_int(note, "po_id"),),
            )
        result = get_record(session, entity("debit-note"), note_id)
        result["outstanding_cents"] = row_int(note, "amount_cents") - paid
        result["verdict"] = "settled" if settled else "part_paid"
        return result
