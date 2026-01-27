"""Packing integrity: the packing floor audited against open orders.

Per-order carton plans live in domain_packing; this board judges
every open order's packed cartons against ordered pieces, colour
matrix coverage and the handling weight cap in one set-based query.
"""

from __future__ import annotations

from datetime import date

from stitchledger import domain_dispatch as dd
from stitchledger import validate as v
from stitchledger.boards import board
from stitchledger.domain_dispatch import OPEN_PO_WHERE
from stitchledger.store import Session


@board(
    "SELECT po.code AS po, po.quantity AS ordered, po.ship_date, po.status,"  # noqa: S608
    " COUNT(c.id) AS cartons,"
    " COALESCE(SUM(c.quantity), 0) AS packed_pieces,"
    " COALESCE(SUM(CASE WHEN c.status = 'held' THEN 1 ELSE 0 END), 0) AS held,"
    " COALESCE(SUM(CASE WHEN c.status = 'packed' THEN 1 ELSE 0 END), 0)"
    "   AS unlabelled,"
    " COALESCE(SUM(CASE WHEN c.gross_weight_kg COLLATE DEC > ?"
    "   THEN 1 ELSE 0 END), 0) AS overweight,"
    " COALESCE(dec_sum(c.gross_weight_kg), '0') AS gross_total,"
    " (SELECT group_concat(colour, char(31)) FROM ("
    "   SELECT DISTINCT colour FROM po_lines WHERE po_id = po.id"
    "   AND colour NOT IN (SELECT colour FROM cartons"
    "     WHERE po_id = po.id AND status != 'shipped')"
    "   ORDER BY colour)) AS missing_text" + dd.ORDER_FROM +
    " LEFT JOIN cartons c ON c.po_id = po.id AND c.status != 'shipped'" + OPEN_PO_WHERE +
    " GROUP BY po.id ORDER BY po.ship_date, po.code",
    "po; ship_date; status; ordered_pieces=ordered; packed_pieces;"
    " remaining_pieces=max(ordered - packed_pieces, 0);"
    " overpacked_pieces=max(packed_pieces - ordered, 0);"
    " packed_pct=pct_text(packed_pieces, ordered); cartons;"
    " held_cartons=held; unlabelled_cartons=unlabelled;"
    " overweight_cartons=overweight;"
    " gross_kg=str(q(dec(gross_total), '0.001'));"
    " missing_colours=text_list(missing_text);"
    " state='integrity_issue'"
    "   if overweight or missing_colours or overpacked_pieces"
    "   else 'packing_incomplete' if packed_pieces < ordered"
    "   else 'packing_complete'",
    "'integrity_issues' if n_state('integrity_issue')"
    " else 'packing_incomplete' if n_state('packing_incomplete')"
    " else 'packing_complete'",
    "max_carton_kg=str(weight_cap); open_orders=len(entries);"
    " orders_with_issues=n_state('integrity_issue');"
    " orders_incomplete=n_state('packing_incomplete');"
    " ordered_pieces=total('ordered_pieces');"
    " packed_pieces=total('packed_pieces');"
    " packed_pct=pct_text(total('packed_pieces'), total('ordered_pieces'))",
    params=("weight_cap_text",),
)
def packing_integrity_board(
    session: Session, *, as_of: date, max_carton_kg: str = "25"
) -> dict[str, object]:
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
    floor this board audits.
    """
    weight_cap = v.decimal_range(max_carton_kg, "max_carton_kg", "0", "1000")
    return {"weight_cap": weight_cap, "weight_cap_text": str(weight_cap)}
