"""Forward-looking risk boards over orders, fabric, lines and defects.

Each board aggregates in SQL and scores with the weights stated in
its docstring, so a merchandiser can see why an order or line is
flagged instead of trusting a colour. Verdicts name the worst band
present; negative verdicts answer exit 1 at the CLI.
"""

from __future__ import annotations

from datetime import date

from stitchledger import domain_dispatch as dd
from stitchledger.boards import board
from stitchledger.domain_dispatch import OPEN_PO_WHERE
from stitchledger.store import Session


@board(
    "SELECT po.code AS po, b.code AS buyer, po.quantity, po.ship_date,"  # noqa: S608
    " CAST(julianday(po.ship_date) - julianday(?) AS INTEGER) AS days_to_ship,"
    " COALESCE((SELECT SUM(produced) FROM production_entries pe"
    "   WHERE pe.po_id = po.id), 0) AS produced,"
    " COALESCE((SELECT SUM(quantity) FROM cartons c"
    "   WHERE c.po_id = po.id AND c.status != 'held'), 0) AS packed,"
    " (SELECT COUNT(*) FROM tna_tasks t WHERE t.po_id = po.id"
    "   AND t.status IN ('pending', 'blocked') AND t.planned_date < ?)"
    "   AS tna_overdue"
    " FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id" + OPEN_PO_WHERE +
    dd.ORDER_BY_SHIP_DATE,
    "po; buyer; quantity; ship_date; days_to_ship; produced; packed;"
    " tna_overdue;"
    " _pressure=dec(40) if days_to_ship <= 0"
    "   else max(dec(0), dec(40) * (30 - days_to_ship) / 30);"
    " _unproduced=max(quantity - produced, 0) / quantity if quantity else dec(0);"
    " _unpacked=max(quantity - packed, 0) / quantity if quantity else dec(0);"
    " _score=_pressure + 30 * _unproduced + 20 * _unpacked"
    "   + 2 * min(tna_overdue, 5);"
    " risk_score=q(_score);"
    " band='critical' if _score >= 70 else 'watch' if _score >= 45 else 'steady'",
    "'critical_present' if n_where('band', 'critical')"
    " else 'watch_present' if n_where('band', 'watch') else 'steady_book'",
    "open_orders=len(entries); critical=n_where('band', 'critical');"
    " watch=n_where('band', 'watch')",
    params=("as_of", "as_of"),
)
def order_risk_scoreboard(session: Session, *, as_of: date) -> None:
    """Open orders scored by time, production, packing and TNA slippage.

    Score is 0-100: up to 40 for ship-date pressure inside thirty
    days, 30 for the unproduced share, 20 for the unpacked share and
    10 for overdue TNA tasks capped at five. Bands: 70+ critical,
    45+ watch, otherwise steady. Produced and packed come from the
    entry and carton ledgers, never from order status text.
    """


@board(
    "SELECT fr.fabric_code, fr.colour,"
    " dec_sum(fr.inspected_m) AS inspected_total,"
    " dec_sum(CASE WHEN fr.status = 'received' THEN fr.length_m"
    "     ELSE '0' END) AS uninspected_total,"
    " COUNT(*) AS rolls,"
    " COALESCE((SELECT dec_sum(r.metres) FROM reservations r"
    "   JOIN fabric_rolls held_roll ON held_roll.id = r.roll_id"
    "   JOIN purchase_orders po ON po.id = r.po_id"
    "   WHERE r.status = 'held'"
    "   AND po.status IN ('confirmed', 'in_production')"
    "   AND held_roll.fabric_code = fr.fabric_code"
    "   AND held_roll.colour = fr.colour), '0') AS held_total,"
    " (SELECT COUNT(DISTINCT r.po_id) FROM reservations r"
    "   JOIN fabric_rolls held_roll ON held_roll.id = r.roll_id"
    "   JOIN purchase_orders po ON po.id = r.po_id"
    "   WHERE r.status = 'held'"
    "   AND po.status IN ('confirmed', 'in_production')"
    "   AND held_roll.fabric_code = fr.fabric_code"
    "   AND held_roll.colour = fr.colour) AS held_orders"
    " FROM fabric_rolls fr WHERE fr.status != 'rejected'"
    " GROUP BY fr.fabric_code, fr.colour"
    " ORDER BY fr.fabric_code, fr.colour",
    "fabric_code; colour; rolls;"
    " _inspected=dec(inspected_total) if inspected_total else dec(0);"
    " _held=dec(held_total); _free=_inspected - _held;"
    " _ratio=_free / _held if _held > 0 else None;"
    " inspected_m=q(_inspected, '0.001'); held_m=q(_held, '0.001');"
    " free_m=q(_free, '0.001');"
    " uninspected_m=q(dec(uninspected_total), '0.001')"
    "   if uninspected_total else q(dec(0), '0.001');"
    " held_orders; cover_ratio=q(_ratio, '0.0001') if _ratio is not None else None;"
    " state='short' if _free < 0"
    "   else 'thin' if _ratio is not None and _ratio < dec('0.25')"
    "   else 'covered'",
    "'cover_short' if n_state('short')"
    " else 'cover_thin' if n_state('thin') else 'cover_ok'",
    "fabric_colours=len(entries); short=n_state('short'); thin=n_state('thin')",
)
def fabric_cover_horizon(session: Session, *, as_of: date) -> None:
    """Inspected free metres against held demand, by fabric and colour.

    Cover is free inspected metres over metres already held in
    reservations for open orders. Below one means held orders alone
    exhaust inspected stock and new cutting must wait for inspection;
    uninspected length is named separately so it is never counted as
    cover it has not earned yet.
    """
