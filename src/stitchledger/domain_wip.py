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
from stitchledger.boards import declared_rows
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, row_int

# Declared completion factors: share of unit price earned per stage.
STAGE_FACTORS: dict[str, Decimal] = {
    "cut": Decimal("0.25"),
    "sewing": Decimal("0.60"),
    "finishing": Decimal("0.85"),
    "packing": Decimal("0.95"),
    "shipped": Decimal("1.00"),
}


def wip_value(session: Session, po_id: int) -> BoardResult:
    """Bundle pieces and earned value by stage for one order."""
    wip_value_order = fetch_record(session, "purchase-order", po_id)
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
    return ("rework_present" if rework_pieces else "valued"), {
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
    }


def wip_board(session: Session, *, limit: int = 50) -> BoardResult:
    """Open orders with bundle pieces pivoted by stage."""
    cap = v.int_range(limit, "limit", 1, 500)
    stage_sums = ", ".join(
        f"COALESCE(SUM(CASE WHEN b.stage = '{stage}' THEN b.quantity ELSE 0 END), 0)"
        f" AS {stage}_pieces"
        for stage in STAGE_FACTORS
    )
    return declared_rows(
        session,
        declared_sql(
            "SELECT po.code AS purchase_order, po.status, po.quantity, po.ship_date,"
            " COALESCE(SUM(b.quantity), 0) AS bundled_pieces, ",
            stage_sums,
            " FROM purchase_orders po"
            " LEFT JOIN cut_plans cp ON cp.po_id = po.id"
            " LEFT JOIN bundles b ON b.cut_plan_id = cp.id"
            " WHERE po.status IN ('confirmed', 'in_production')"
            " GROUP BY po.id, po.code, po.status, po.quantity, po.ship_date"
            " ORDER BY po.ship_date, po.code LIMIT ?",
        ),
        (cap,),
        "purchase_order;status;quantity;ship_date;bundled_pieces;"
        "bundled_pct=pct_text(bundled_pieces, quantity);"
        + ";".join(f"{stage}_pieces" for stage in STAGE_FACTORS),
        "'board' if entries else 'no_open_orders'",
        "open_orders=len(entries)",
    )
