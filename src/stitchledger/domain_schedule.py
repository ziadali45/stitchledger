"""Shipment readiness, required daily output and the open-order board.

Readiness walks the physical chain an order must complete before it can
ship — cut bundles, sewn production, packed finishing, cartons and an
accepted final inspection — and names every stage still short, so a
merchandiser sees blockers rather than a single percentage. Required
output compares the pieces still to sew with the business days left,
the demonstrated daily rate and the theoretical line capacity at a
stated efficiency. The board answers the same stage question for every
open order with set-based aggregates, never a query per order.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.dates import business_days_between
from stitchledger.records import get_record
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int

# Stage aggregates for one order, in physical sequence. Each query is a
# single bound aggregate; readiness never loops queries over rows.
_STAGE_SQL: tuple[tuple[str, str], ...] = (
    (
        "cut",
        "SELECT COALESCE(SUM(b.quantity), 0) AS n FROM bundles b"
        " JOIN cut_plans cp ON cp.id = b.cut_plan_id WHERE cp.po_id = ?",
    ),
    ("sewn", "SELECT COALESCE(SUM(produced), 0) AS n FROM production_entries WHERE po_id = ?"),
    (
        "packed",
        "SELECT COALESCE(SUM(quantity), 0) AS n FROM finishing_entries"
        " WHERE po_id = ? AND process = 'pack' AND status = 'done'",
    ),
    (
        "cartoned",
        "SELECT COALESCE(SUM(quantity), 0) AS n FROM cartons"
        " WHERE po_id = ? AND status IN ('packed', 'labelled', 'shipped')",
    ),
    (
        "shipped",
        "SELECT COALESCE(SUM(quantity), 0) AS n FROM shipments"
        " WHERE po_id = ? AND status != 'cancelled'",
    ),
)


def _pct(done: int, required: int) -> str:
    if required <= 0:
        return "100.00"
    return str(v.quantize(Decimal(done * 100) / Decimal(required)))


def _final_result(session: Session, po_id: int) -> str:
    row = session.fetchone(
        "SELECT result FROM inspections WHERE po_id = ? AND kind = 'final'"
        " AND status = 'closed' ORDER BY inspected_date DESC, id DESC LIMIT 1",
        (po_id,),
    )
    return str(row["result"]) if row else "none"


def order_readiness(session: Session, po_id: int, *, as_of: date) -> dict[str, object]:
    """Stage-by-stage shipment readiness with named blockers."""
    po = get_record(session, entity("purchase-order"), po_id)
    quantity = row_int(po, "quantity")
    ship = v.parse_date(po["ship_date"], "ship_date")
    stages: list[dict[str, object]] = []
    blockers: list[str] = []
    done_by_stage: dict[str, int] = {}
    for stage, sql in _STAGE_SQL:
        row = session.fetchone(sql, (po_id,))
        done = row_int(row, "n") if row else 0
        done_by_stage[stage] = done
        complete = done >= quantity
        stages.append(
            {
                "stage": stage,
                "done": done,
                "required": quantity,
                "pct": _pct(done, quantity),
                "complete": complete,
            }
        )
        if stage != "shipped" and not complete:
            blockers.append(f"{stage} short by {quantity - done}")
    final = _final_result(session, po_id)
    if final != "accept":
        blockers.append(f"final inspection {final}")
    ready = not blockers
    days = business_days_between(as_of, ship)
    if ready:
        verdict = "ready"
    elif as_of > ship:
        verdict = "overdue"
    elif days <= 5:
        verdict = "at_risk"
    else:
        verdict = "on_track"
    return {
        "purchase_order": po["code"],
        "status": po["status"],
        "quantity": quantity,
        "ship_date": ship.isoformat(),
        "as_of": as_of.isoformat(),
        "business_days_to_ship": days,
        "stages": stages,
        "final_inspection": final,
        "blockers": blockers,
        "verdict": verdict,
    }


def required_output(
    session: Session, po_id: int, *, as_of: date, efficiency_bp: object = 8000
) -> dict[str, object]:
    """Pieces per business day still needed versus demonstrated rate."""
    po = get_record(session, entity("purchase-order"), po_id)
    quantity = row_int(po, "quantity")
    ship = v.parse_date(po["ship_date"], "ship_date")
    efficiency = Decimal(v.bp_range(efficiency_bp, "efficiency_bp")) / Decimal(10000)
    produced_row = session.fetchone(
        "SELECT COALESCE(SUM(produced), 0) AS produced,"
        " COUNT(DISTINCT entry_date) AS days"
        " FROM production_entries WHERE po_id = ?",
        (po_id,),
    )
    produced = row_int(produced_row, "produced") if produced_row else 0
    entry_days = row_int(produced_row, "days") if produced_row else 0
    remaining = max(quantity - produced, 0)
    days_left = max(business_days_between(as_of, ship), 0)
    required_per_day = -(-remaining // days_left) if days_left else remaining
    demonstrated = Decimal(produced) / Decimal(entry_days) if entry_days else Decimal(0)
    style = session.fetchone(
        "SELECT smv_minutes FROM styles WHERE id = ?", (row_int(po, "style_id"),)
    )
    smv = row_decimal(style, "smv_minutes") if style else Decimal(0)
    lines = session.fetchall(
        "SELECT operators, shift_minutes FROM sewing_lines WHERE status = 'active'"
    )
    daily_minutes = sum(row_int(r, "operators") * row_int(r, "shift_minutes") for r in lines)
    capacity = Decimal(daily_minutes) * efficiency / smv if smv > 0 else Decimal(0)
    if remaining == 0:
        verdict = "complete"
    elif days_left == 0:
        verdict = "overdue"
    elif Decimal(required_per_day) <= demonstrated:
        verdict = "feasible"
    elif Decimal(required_per_day) <= capacity:
        verdict = "tight"
    else:
        verdict = "infeasible"
    return {
        "purchase_order": po["code"],
        "quantity": quantity,
        "produced": produced,
        "remaining": remaining,
        "ship_date": ship.isoformat(),
        "as_of": as_of.isoformat(),
        "business_days_left": days_left,
        "required_per_day": required_per_day,
        "demonstrated_per_day": str(v.quantize(demonstrated)),
        "capacity_per_day": str(v.quantize(capacity)),
        "efficiency_bp": int(efficiency * 10000),
        "verdict": verdict,
    }


def order_board(session: Session, *, as_of: date, limit: object = 50) -> dict[str, object]:
    """Every open order with stage percentages, soonest ship first."""
    cap = v.require_range(v.parse_int(limit, "limit"), "limit", 1, 500)
    rows = session.fetchall(
        "SELECT po.code, po.quantity, po.ship_date, po.status,"
        " COALESCE(cut.n, 0) AS cut, COALESCE(sewn.n, 0) AS sewn,"
        " COALESCE(packed.n, 0) AS packed, COALESCE(cartoned.n, 0) AS cartoned"
        " FROM purchase_orders po"
        " LEFT JOIN (SELECT cp.po_id AS po_id, SUM(b.quantity) AS n FROM bundles b"
        "   JOIN cut_plans cp ON cp.id = b.cut_plan_id GROUP BY cp.po_id) cut"
        "   ON cut.po_id = po.id"
        " LEFT JOIN (SELECT po_id, SUM(produced) AS n FROM production_entries"
        "   GROUP BY po_id) sewn ON sewn.po_id = po.id"
        " LEFT JOIN (SELECT po_id, SUM(quantity) AS n FROM finishing_entries"
        "   WHERE process = 'pack' AND status = 'done' GROUP BY po_id) packed"
        "   ON packed.po_id = po.id"
        " LEFT JOIN (SELECT po_id, SUM(quantity) AS n FROM cartons"
        "   WHERE status IN ('packed', 'labelled', 'shipped') GROUP BY po_id) cartoned"
        "   ON cartoned.po_id = po.id"
        " WHERE po.status IN ('confirmed', 'in_production')"
        " ORDER BY po.ship_date, po.code LIMIT ?",
        (cap,),
    )
    board: list[dict[str, object]] = []
    overdue = 0
    for row in rows:
        quantity = row_int(row, "quantity")
        ship = v.parse_date(row["ship_date"], "ship_date")
        days = business_days_between(as_of, ship)
        if days < 0:
            overdue += 1
        board.append(
            {
                "purchase_order": row["code"],
                "status": row["status"],
                "quantity": quantity,
                "ship_date": ship.isoformat(),
                "business_days_to_ship": days,
                "cut_pct": _pct(row_int(row, "cut"), quantity),
                "sewn_pct": _pct(row_int(row, "sewn"), quantity),
                "packed_pct": _pct(row_int(row, "packed"), quantity),
                "cartoned_pct": _pct(row_int(row, "cartoned"), quantity),
            }
        )
    return {
        "as_of": as_of.isoformat(),
        "open_orders": len(board),
        "overdue_orders": overdue,
        "rows": board,
        "verdict": "overdue_orders" if overdue else "on_schedule",
    }
