"""Packing integrity: the packing floor audited against open orders.

Per-order carton plans live in domain_packing; this board judges
every open order's packed cartons against ordered pieces, colour
matrix coverage and the handling weight cap in two set-based
queries.
"""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_decimal, row_int


def packing_integrity_board(
    session: Session, *, as_of: date, max_carton_kg: str = "25"
) -> BoardResult:
    """Packed cartons audited against open orders, colour matrix and weight cap.

    Per-order plans judge one order at a time; this board judges the
    packing floor. For every confirmed or in-production order it
    states pieces packed against pieces ordered, cartons held or
    still unlabelled, cartons over the handling weight cap, and
    matrix colours with no carton yet. Overpacking, an overweight
    carton, or a missing colour is an integrity issue -- the kind
    that becomes a buyer claim -- while simply packing fewer pieces
    than ordered is work in progress and answers as incomplete, not
    as an error. Shipped cartons are excluded: they have left the
    floor this board audits. Two set-based queries carry the whole
    board, one for carton aggregates and one for colour coverage.
    """
    weight_cap = v.decimal_range(max_carton_kg, "max_carton_kg", "0", "1000")
    order_rows = session.fetchall(
        "SELECT po.id, po.code, po.quantity AS ordered, po.ship_date, po.status,"
        " COUNT(c.id) AS cartons,"
        " COALESCE(SUM(c.quantity), 0) AS packed_pieces,"
        " COALESCE(SUM(CASE WHEN c.status = 'held' THEN 1 ELSE 0 END), 0) AS held,"
        " COALESCE(SUM(CASE WHEN c.status = 'packed' THEN 1 ELSE 0 END), 0)"
        "   AS unlabelled,"
        " COALESCE(SUM(CASE WHEN c.gross_weight_kg COLLATE DEC > ?"
        "   THEN 1 ELSE 0 END), 0) AS overweight,"
        " COALESCE(dec_sum(c.gross_weight_kg), '0') AS gross_kg"
        " FROM purchase_orders po"
        " LEFT JOIN cartons c ON c.po_id = po.id AND c.status != 'shipped'"
        " WHERE po.status IN ('confirmed', 'in_production')"
        " GROUP BY po.id ORDER BY po.ship_date, po.code",
        (str(weight_cap),),
    )
    matrix_colours: dict[int, set[str]] = {}
    for colour_row in session.fetchall(
        "SELECT po_id, colour FROM po_lines GROUP BY po_id, colour", ()
    ):
        matrix_colours.setdefault(row_int(colour_row, "po_id"), set()).add(
            str(colour_row["colour"])
        )
    carton_colours: dict[int, set[str]] = {}
    for colour_row in session.fetchall(
        "SELECT po_id, colour FROM cartons WHERE status != 'shipped' GROUP BY po_id, colour", ()
    ):
        carton_colours.setdefault(row_int(colour_row, "po_id"), set()).add(
            str(colour_row["colour"])
        )
    entries: list[Payload] = []
    issues = 0
    incomplete = 0
    total_packed = 0
    total_ordered = 0
    for row in order_rows:
        po_id = row_int(row, "id")
        ordered = row_int(row, "ordered")
        packed = row_int(row, "packed_pieces")
        overweight = row_int(row, "overweight")
        missing = sorted(matrix_colours.get(po_id, set()) - carton_colours.get(po_id, set()))
        overpacked = max(packed - ordered, 0)
        if overweight or missing or overpacked:
            state = "integrity_issue"
            issues += 1
        elif packed < ordered:
            state = "packing_incomplete"
            incomplete += 1
        else:
            state = "packing_complete"
        total_packed += packed
        total_ordered += ordered
        entries.append(
            {
                "po": row["code"],
                "ship_date": row["ship_date"],
                "status": row["status"],
                "ordered_pieces": ordered,
                "packed_pieces": packed,
                "remaining_pieces": max(ordered - packed, 0),
                "overpacked_pieces": overpacked,
                "packed_pct": v.percent_text(packed, ordered),
                "cartons": row_int(row, "cartons"),
                "held_cartons": row_int(row, "held"),
                "unlabelled_cartons": row_int(row, "unlabelled"),
                "overweight_cartons": overweight,
                "gross_kg": str(v.quantize(row_decimal(row, "gross_kg"), "0.001")),
                "missing_colours": missing,
                "state": state,
            }
        )
    if issues:
        board_verdict = "integrity_issues"
    elif incomplete:
        board_verdict = "packing_incomplete"
    else:
        board_verdict = "packing_complete"
    return (
        as_of,
        entries,
        board_verdict,
        {
            "max_carton_kg": str(weight_cap),
            "open_orders": len(entries),
            "orders_with_issues": issues,
            "orders_incomplete": incomplete,
            "ordered_pieces": total_ordered,
            "packed_pieces": total_packed,
            "packed_pct": v.percent_text(total_packed, total_ordered),
        },
    )
