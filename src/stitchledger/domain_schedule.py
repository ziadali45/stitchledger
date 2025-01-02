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
from stitchledger.render import Payload, dated_payload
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


def _final_result(session: Session, po_id: int) -> str:
    final_result_row = session.fetchone(
        "SELECT result FROM inspections WHERE po_id = ? AND kind = 'final'"
        " AND status = 'closed' ORDER BY inspected_date DESC, id DESC LIMIT 1",
        (po_id,),
    )
    return str(final_result_row["result"]) if final_result_row else "none"


def order_readiness(session: Session, po_id: int, *, as_of: date) -> Payload:
    """Stage-by-stage shipment readiness with named blockers."""
    order_readiness_order = get_record(session, entity("purchase-order"), po_id)
    order_readiness_quantity = row_int(order_readiness_order, "quantity")
    ship = v.parse_date(order_readiness_order["ship_date"], "ship_date")
    stages: list[Payload] = []
    blockers: list[str] = []
    done_by_stage: dict[str, int] = {}
    for stage, sql in _STAGE_SQL:
        done = session.scalar_int(sql, (po_id,))
        done_by_stage[stage] = done
        complete = done >= order_readiness_quantity
        stages.append(
            {
                "stage": stage,
                "done": done,
                "required": order_readiness_quantity,
                "pct": v.percent_text(done, order_readiness_quantity, zero="100.00"),
                "complete": complete,
            }
        )
        if stage != "shipped" and not complete:
            blockers.append(f"{stage} short by {order_readiness_quantity - done}")
    final = _final_result(session, po_id)
    if final != "accept":
        blockers.append(f"final inspection {final}")
    ready = not blockers
    order_readiness_days = business_days_between(as_of, ship)
    if ready:
        order_readiness_verdict = "ready"
    elif as_of > ship:
        order_readiness_verdict = "overdue"
    elif order_readiness_days <= 5:
        order_readiness_verdict = "at_risk"
    else:
        order_readiness_verdict = "on_track"
    return {
        "purchase_order": order_readiness_order["code"],
        "status": order_readiness_order["status"],
        "quantity": order_readiness_quantity,
        "ship_date": ship.isoformat(),
        "as_of": as_of.isoformat(),
        "business_days_to_ship": order_readiness_days,
        "stages": stages,
        "final_inspection": final,
        "blockers": blockers,
        "verdict": order_readiness_verdict,
    }


def required_output(
    session: Session, po_id: int, *, as_of: date, efficiency_bp: int = 8000
) -> Payload:
    """Pieces per business day still needed versus demonstrated rate."""
    required_output_order = get_record(session, entity("purchase-order"), po_id)
    required_output_quantity = row_int(required_output_order, "quantity")
    ship = v.parse_date(required_output_order["ship_date"], "ship_date")
    efficiency = Decimal(v.bp_range(efficiency_bp, "efficiency_bp")) / Decimal(10000)
    produced_row = session.fetchone(
        "SELECT COALESCE(SUM(produced), 0) AS produced,"
        " COUNT(DISTINCT entry_date) AS days"
        " FROM production_entries WHERE po_id = ?",
        (po_id,),
    )
    produced = row_int(produced_row, "produced") if produced_row else 0
    entry_days = row_int(produced_row, "days") if produced_row else 0
    remaining = max(required_output_quantity - produced, 0)
    days_left = max(business_days_between(as_of, ship), 0)
    required_per_day = -(-remaining // days_left) if days_left else remaining
    demonstrated = Decimal(produced) / Decimal(entry_days) if entry_days else Decimal(0)
    style = session.fetchone(
        "SELECT smv_minutes FROM styles WHERE id = ?", (row_int(required_output_order, "style_id"),)
    )
    smv = row_decimal(style, "smv_minutes") if style else Decimal(0)
    lines = session.fetchall(
        "SELECT operators, shift_minutes FROM sewing_lines WHERE status = 'active'"
    )
    daily_minutes = sum(row_int(r, "operators") * row_int(r, "shift_minutes") for r in lines)
    required_output_capacity = Decimal(daily_minutes) * efficiency / smv if smv > 0 else Decimal(0)
    if remaining == 0:
        required_output_verdict = "complete"
    elif days_left == 0:
        required_output_verdict = "overdue"
    elif Decimal(required_per_day) <= demonstrated:
        required_output_verdict = "feasible"
    elif Decimal(required_per_day) <= required_output_capacity:
        required_output_verdict = "tight"
    else:
        required_output_verdict = "infeasible"
    return {
        "purchase_order": required_output_order["code"],
        "quantity": required_output_quantity,
        "produced": produced,
        "remaining": remaining,
        "ship_date": ship.isoformat(),
        "as_of": as_of.isoformat(),
        "business_days_left": days_left,
        "required_per_day": required_per_day,
        "demonstrated_per_day": str(v.quantize(demonstrated)),
        "capacity_per_day": str(v.quantize(required_output_capacity)),
        "efficiency_bp": int(efficiency * 10000),
        "verdict": required_output_verdict,
    }


def order_board(session: Session, *, as_of: date, limit: int = 50) -> Payload:
    """Every open order with stage percentages, soonest ship first."""
    cap = v.require_range(v.parse_int(limit, "limit"), "limit", 1, 500)
    order_rows = session.fetchall(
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
    board: list[Payload] = []
    overdue = 0
    for row in order_rows:
        order_board_quantity = row_int(row, "quantity")
        ship = v.parse_date(row["ship_date"], "ship_date")
        order_board_days = business_days_between(as_of, ship)
        if order_board_days < 0:
            overdue += 1
        board.append(
            {
                "purchase_order": row["code"],
                "status": row["status"],
                "quantity": order_board_quantity,
                "ship_date": ship.isoformat(),
                "business_days_to_ship": order_board_days,
                "cut_pct": v.percent_text(row_int(row, "cut"), order_board_quantity, zero="100.00"),
                "sewn_pct": v.percent_text(
                    row_int(row, "sewn"), order_board_quantity, zero="100.00"
                ),
                "packed_pct": v.percent_text(
                    row_int(row, "packed"), order_board_quantity, zero="100.00"
                ),
                "cartoned_pct": v.percent_text(
                    row_int(row, "cartoned"), order_board_quantity, zero="100.00"
                ),
            }
        )
    return dated_payload(
        as_of,
        open_orders=len(board),
        overdue_orders=overdue,
        rows=board,
        verdict="overdue_orders" if overdue else "on_schedule",
    )
