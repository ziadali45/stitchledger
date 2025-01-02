"""Work-in-progress valuation and the cross-order stage board.

Cut bundles are cash on the floor: fabric and labour already spent,
revenue not yet invoiced. Valuation applies a declared completion
factor per stage to the order unit price — cut pieces carry a
quarter of value, sewn three-fifths, finished most of it, packed
nearly all — so finance sees how much working capital each order
ties up and where it sits. The board pivots bundle pieces by stage
for every open order with one set-based query.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int

# Declared completion factors: share of unit price earned per stage.
STAGE_FACTORS: dict[str, Decimal] = {
    "cut": Decimal("0.25"),
    "sewing": Decimal("0.60"),
    "finishing": Decimal("0.85"),
    "packing": Decimal("0.95"),
    "shipped": Decimal("1.00"),
}


def wip_value(session: Session, po_id: int) -> Payload:
    """Bundle pieces and earned value by stage for one order."""
    wip_value_order = get_record(session, entity("purchase-order"), po_id)
    unit_price = row_int(wip_value_order, "unit_price_cents")
    wip_value_quantity = row_int(wip_value_order, "quantity")
    wip_value_rows = session.fetchall(
        "SELECT b.stage, b.status, COUNT(*) AS bundles,"
        " COALESCE(SUM(b.quantity), 0) AS pieces"
        " FROM bundles b JOIN cut_plans cp ON cp.id = b.cut_plan_id"
        " WHERE cp.po_id = ? GROUP BY b.stage, b.status ORDER BY b.stage, b.status",
        (po_id,),
    )
    by_stage: dict[str, dict[str, int]] = {
        stage: {"bundles": 0, "pieces": 0, "value_cents": 0} for stage in STAGE_FACTORS
    }
    rework_pieces = short_pieces = total_pieces = 0
    total_value = Decimal(0)
    for row in wip_value_rows:
        stage = str(row["stage"])
        wip_value_pieces = row_int(row, "pieces")
        total_pieces += wip_value_pieces
        if row["status"] == "rework":
            rework_pieces += wip_value_pieces
        if row["status"] == "short":
            short_pieces += wip_value_pieces
        wip_value_entry = by_stage.setdefault(stage, {"bundles": 0, "pieces": 0, "value_cents": 0})
        wip_value_value = Decimal(wip_value_pieces * unit_price) * STAGE_FACTORS.get(
            stage, Decimal(0)
        )
        total_value += wip_value_value
        wip_value_entry["bundles"] += row_int(row, "bundles")
        wip_value_entry["pieces"] += wip_value_pieces
        wip_value_entry["value_cents"] += int(wip_value_value)
    order_value = wip_value_quantity * unit_price
    return {
        "purchase_order": wip_value_order["code"],
        "quantity": wip_value_quantity,
        "unit_price_cents": unit_price,
        "order_value_cents": order_value,
        "bundled_pieces": total_pieces,
        "bundled_pct": v.percent_text(total_pieces, wip_value_quantity),
        "wip_value_cents": int(total_value),
        "wip_share_pct": v.percent_text(int(total_value), order_value),
        "rework_pieces": rework_pieces,
        "short_pieces": short_pieces,
        "by_stage": [{"stage": stage, **by_stage[stage]} for stage in STAGE_FACTORS],
        "verdict": "rework_present" if rework_pieces else "valued",
    }


def wip_board(session: Session, *, limit: int = 50) -> Payload:
    """Open orders with bundle pieces pivoted by stage."""
    cap = v.require_range(v.parse_int(limit, "limit"), "limit", 1, 500)
    wip_board_orders = session.fetchall(
        "SELECT id, code, quantity, ship_date, status FROM purchase_orders"
        " WHERE status IN ('confirmed', 'in_production')"
        " ORDER BY ship_date, code LIMIT ?",
        (cap,),
    )
    stage_rows = session.fetchall(
        "SELECT cp.po_id AS po_id, b.stage, COALESCE(SUM(b.quantity), 0) AS pieces"
        " FROM bundles b JOIN cut_plans cp ON cp.id = b.cut_plan_id"
        " JOIN purchase_orders po ON po.id = cp.po_id"
        " WHERE po.status IN ('confirmed', 'in_production')"
        " GROUP BY cp.po_id, b.stage"
    )
    pieces_by_order: dict[int, dict[str, int]] = {}
    for row in stage_rows:
        pieces_by_order.setdefault(row_int(row, "po_id"), {})[str(row["stage"])] = row_int(
            row, "pieces"
        )
    board: list[Payload] = []
    for order in wip_board_orders:
        stages = pieces_by_order.get(row_int(order, "id"), {})
        bundled = sum(stages.values())
        board.append(
            {
                "purchase_order": order["code"],
                "status": order["status"],
                "quantity": row_int(order, "quantity"),
                "ship_date": order["ship_date"],
                "bundled_pieces": bundled,
                "bundled_pct": v.percent_text(bundled, row_int(order, "quantity")),
                **{f"{stage}_pieces": stages.get(stage, 0) for stage in STAGE_FACTORS},
            }
        )
    return {
        "open_orders": len(board),
        "rows": board,
        "verdict": "board" if board else "no_open_orders",
    }
