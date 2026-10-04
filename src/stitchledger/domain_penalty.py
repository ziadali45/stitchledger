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

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.errors import bad_transition, refuse
from stitchledger.records import create_record, fetch_record
from stitchledger.render import Payload, dated_payload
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


def _insert_accrual(
    session: Session, order: dict[str, object], raw: dict[str, object], *, week_no: int, cap_bp: int
) -> Payload:
    """Insert one accrual week for a known order at a known cap.

    The single-order path and the nightly sweep share this insert;
    the sweep already holds the order rows and the cap, so it does
    not re-read either per week.
    """
    value = _order_value(order)
    penalty_bp = row_int(order, "penalty_bp_per_week")
    amount = accrual_amount(value, penalty_bp, week_no, cap_bp)
    # Each row carries the incremental week charge so summing rows
    # never double-counts earlier weeks.
    prior = accrual_amount(value, penalty_bp, week_no - 1, cap_bp)
    record = create_record(
        session, entity("penalty-accrual"), {**raw, "amount_cents": amount - prior}, internal=True
    )
    record["po_code"] = order["code"]
    record["cumulative_cents"] = amount
    return record


def create_accrual(session: Session, raw: dict[str, object], *, actor: str = "") -> Payload:
    """Accrue one late week for an order from its penalty clause."""
    days_late = v.nonnegative_int(raw.get("days_late"), "days_late")
    if days_late == 0:
        refuse("not_late", "days_late is zero; nothing to accrue")
    week_no = v.positive_int(raw.get("week_no"), "week_no")
    if week_no != math.ceil(days_late / 7):
        refuse(
            "week_mismatch",
            f"week_no {week_no} does not match {days_late} late days",
            expected_week=math.ceil(days_late / 7),
        )
    with session.transaction():
        order = fetch_record(session, "purchase-order", raw.get("po_id"))
        if row_int(order, "penalty_bp_per_week") == 0:
            refuse("no_penalty_clause", "order carries no late-penalty clause")
        existing = session.fetchone(
            "SELECT code FROM penalty_accruals WHERE po_id = ? AND week_no = ?",
            (row_int(order, "id"), week_no),
        )
        if existing:
            refuse("accrual_exists", f"week {week_no} already accrued as {existing['code']}")
        return _insert_accrual(session, order, raw, week_no=week_no, cap_bp=_cap_bp(session))


def accrue_penalties(session: Session, *, as_of: date, actor: str) -> Payload:
    """Accrue every missing late week for open orders as of a date.

    Two set-based reads (late orders, existing accrual weeks) inside
    the write transaction decide the work; inserts share the
    single-order insert with the cap read once. Re-running the same
    date creates nothing, which is what makes it safe as a
    scheduled job.
    """
    created: list[Payload] = []
    with session.transaction():
        orders = session.fetchall(
            "SELECT id, code, quantity, unit_price_cents, ship_date,"
            " penalty_bp_per_week FROM purchase_orders"
            " WHERE status IN ('confirmed', 'in_production', 'shipped')"
            " AND penalty_bp_per_week > 0 AND ship_date < ?"
            " ORDER BY ship_date, code",
            (as_of.isoformat(),),
        )
        existing = {
            (row_int(row, "po_id"), row_int(row, "week_no"))
            for row in session.fetchall("SELECT po_id, week_no FROM penalty_accruals")
        }
        cap_bp = _cap_bp(session)
        for order in orders:
            order_id = row_int(order, "id")
            days_late = (as_of - v.parse_date(order["ship_date"], "ship_date")).days
            for week_no in range(1, math.ceil(days_late / 7) + 1):
                if (order_id, week_no) in existing:
                    continue
                record = _insert_accrual(
                    session,
                    order,
                    {
                        "code": f"PEN-{order['code']}-W{week_no}",
                        "po_id": order_id,
                        "week_no": week_no,
                        "days_late": min(days_late, week_no * 7),
                        "accrued_date": as_of.isoformat(),
                    },
                    week_no=week_no,
                    cap_bp=cap_bp,
                )
                created.append(
                    {
                        "code": record["code"],
                        "po_code": order["code"],
                        "week_no": week_no,
                        "amount_cents": record["amount_cents"],
                    }
                )
    total = sum(row_int(row, "amount_cents") for row in created)
    return dated_payload(
        as_of,
        created=created,
        created_count=len(created),
        created_cents=total,
        created_usd=v.format_money(total),
        verdict="accrued" if created else "nothing_due",
    )


def waive_accrual(session: Session, accrual_id: int, *, reason: str, actor: str) -> Payload:
    """Waive an accrued penalty with a recorded reason (approver only)."""
    text = v.require_text(reason, "reason")
    with session.transaction():
        accrual = fetch_record(session, "penalty-accrual", accrual_id)
        if accrual["status"] != "accrued":
            raise bad_transition(f"accrual is {accrual['status']}; only accrued can waive")
        session.update(
            "penalty_accruals",
            accrual_id,
            {"status": "waived", "waiver_reason": text},
            action="penalty-accrual.waive",
            expect={"status": "accrued"},
        )
        waived = fetch_record(session, "penalty-accrual", accrual_id)
        waived["verdict"] = "waived"
        return waived


def _penalty_exposure_derived(session: Session, *, as_of: date) -> dict[str, object]:
    """Derive the penalty cap the exposure board states."""
    return {"cap_bp": _cap_bp(session)}


penalty_exposure = board_row(
    "penalty_exposure",
    "SELECT po.code AS po_code, b.code AS buyer_code, b.currency, po.ship_date,"
    " po.quantity * po.unit_price_cents AS order_value_cents,"
    " po.penalty_bp_per_week,"
    " COALESCE(SUM(CASE WHEN pa.status = 'accrued'"
    "     THEN pa.amount_cents END), 0) AS accrued_cents,"
    " COALESCE(SUM(CASE WHEN pa.status = 'invoiced'"
    "     THEN pa.amount_cents END), 0) AS invoiced_cents,"
    " COALESCE(SUM(CASE WHEN pa.status = 'waived'"
    "     THEN pa.amount_cents END), 0) AS waived_cents,"
    " COALESCE(MAX(pa.week_no), 0) AS weeks_accrued"
    + rt.ORDER_BUYER_FROM_SQL
    + " LEFT JOIN penalty_accruals pa ON pa.po_id = po.id"
    " WHERE po.penalty_bp_per_week > 0"
    " AND po.status IN ('confirmed', 'in_production', 'shipped')"
    " GROUP BY po.id ORDER BY po.ship_date, po.code",
    "po_code; buyer_code; currency; ship_date; order_value_cents; weeks_accrued;"
    " accrued_cents; invoiced_cents; waived_cents;"
    " open_cents=accrued_cents + invoiced_cents;"
    " open_amount=v.format_money(open_cents);"
    " _cap=min(order_value_cents * cap_bp / 10000,"
    "   order_value_cents * penalty_bp_per_week * 10000 / 10000);"
    " _next=min(order_value_cents * penalty_bp_per_week"
    "     * (weeks_accrued + 1) / 10000, _cap);"
    " _prior=min(order_value_cents * penalty_bp_per_week"
    "     * weeks_accrued / 10000, _cap);"
    " next_week_cents=int(q(_next, '1')) - int(q(_prior, '1'));"
    " cap_cents=int(q(_cap, '1'))",
    "'exposure' if total('open_cents') else 'clear'",
    "total_open_by_currency=totals_by('currency', 'open_cents')",
    derive_fn=_penalty_exposure_derived,
    doc="Open penalty exposure by order with next-week projection.",
)


def issue_debit_note(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Invoice every accrued penalty week of an order on one debit note."""
    with session.transaction():
        issue_debit_order = fetch_record(session, "purchase-order", raw.get("po_id"))
        accrued = session.fetchall(
            "SELECT id, amount_cents FROM penalty_accruals"
            " WHERE po_id = ? AND status = 'accrued' ORDER BY week_no",
            (row_int(issue_debit_order, "id"),),
        )
        if not accrued:
            refuse("nothing_accrued", "order has no accrued penalty weeks to invoice")
        issue_debit_total = sum(row_int(row, "amount_cents") for row in accrued)
        note = create_record(
            session, entity("debit-note"), {**raw, "amount_cents": issue_debit_total}, internal=True
        )
        for row in accrued:
            # The note link is a column (v16); the audit detail
            # still names it for the trail and for legacy readers.
            session.update(
                "penalty_accruals",
                row_int(row, "id"),
                {"status": "invoiced", "debit_note_id": row_int(note, "id")},
                action="penalty-accrual.invoice",
                expect={"status": "accrued"},
                detail=f"debit-note id={row_int(note, 'id')}",
            )
        note["po_code"] = issue_debit_order["code"]
        note["accruals_invoiced"] = len(accrued)
        return note


def settle_debit_note(session: Session, note_id: int, *, amount: str, actor: str) -> Payload:
    """Record a debit-note payment; full payment settles its accruals."""
    cents = v.money_range(amount, "amount")
    with session.transaction():
        note = fetch_record(session, "debit-note", note_id)
        if note["status"] != "accepted":
            raise bad_transition(f"debit note is {note['status']}; only accepted can settle")
        outstanding = row_int(note, "amount_cents") - row_int(note, "paid_cents")
        if cents > outstanding:
            refuse(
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
            action="debit-note.settle",
            expect={"status": "accepted", "paid_cents": row_int(note, "paid_cents")},
        )
        settled_accruals = _settle_note_accruals(session, note) if settled else 0
        result = fetch_record(session, "debit-note", note_id)
        result["outstanding_cents"] = row_int(note, "amount_cents") - paid
        result["accruals_settled"] = settled_accruals
        result["verdict"] = "settled" if settled else "part_paid"
        return result


def _settle_note_accruals(session: Session, note: dict[str, object]) -> int:
    """Settle exactly the accruals this note invoiced, one audit each.

    Scope comes from the invoice audit detail naming the note, so
    settling an early note never sweeps a later note's weeks with
    it. Notes issued before that detail existed fall back to the
    oldest invoiced weeks whose amounts sum exactly to the note:
    notes invoice in week order, so that prefix is the note's own.
    Each accrual transitions through the audited path; a bulk
    UPDATE would settle rows the trail never names.
    """
    note_id = row_int(note, "id")
    scoped = session.fetchall(
        "SELECT id FROM penalty_accruals"
        " WHERE debit_note_id = ? AND status = 'invoiced'"
        " ORDER BY week_no, id",
        (note_id,),
    )
    if not scoped:
        # Pre-v16 rows carry no column link; their invoice audit
        # detail is the only scope record that exists.
        scoped = session.fetchall(
            "SELECT pa.id FROM penalty_accruals pa"
            " WHERE pa.po_id = ? AND pa.status = 'invoiced'"
            " AND pa.debit_note_id IS NULL"
            " AND EXISTS (SELECT 1 FROM audit_log al"
            "   WHERE al.action = 'penalty-accrual.invoice'"
            "   AND al.entity = 'penalty_accruals' AND al.entity_id = pa.id"
            "   AND al.detail LIKE ? ESCAPE '\\')"
            " ORDER BY pa.week_no, pa.id",
            (row_int(note, "po_id"), f"%| debit-note id={note_id}"),
        )
    if not scoped:
        invoiced = session.fetchall(
            "SELECT id, amount_cents FROM penalty_accruals"
            " WHERE po_id = ? AND status = 'invoiced' ORDER BY week_no, id",
            (row_int(note, "po_id"),),
        )
        running = 0
        for row in invoiced:
            running += row_int(row, "amount_cents")
            scoped.append(row)
            if running >= row_int(note, "amount_cents"):
                break
        if running != row_int(note, "amount_cents"):
            scoped = []
    for row in scoped:
        session.transition(
            "penalty_accruals",
            row_int(row, "id"),
            "settled",
            action="penalty-accrual.settle",
            expect_status="invoiced",
            detail=f"debit-note id={note_id}",
        )
    return len(scoped)
