"""Reservation expiry board: held fabric ageing against ship dates.

Reservation continuity proves held metres cover orders; expiry
risk names held metres whose order ships soon or whose hold is
old enough to be fiction. Fabric held for a shipped or distant
order is fabric another order cannot cut.
"""

from __future__ import annotations

from datetime import date

from stitchledger.boards import declared_board
from stitchledger.render import BoardResult
from stitchledger.store import Session


def reservation_expiry_board(session: Session, *, as_of: date) -> BoardResult:
    """Held reservations by order with hold age and days to ship.

    Only held reservations tie fabric up; issued metres are gone
    and released metres are free. A hold older than thirty days
    or shipping within a week is named at risk.
    """
    return declared_board(
        session,
        as_of,
        "SELECT po.code AS po, po.ship_date, COUNT(*) AS reservations,"
        " dec_round(dec_sum(r.metres), 1) AS held_m,"
        " MAX(CAST(julianday(?) - julianday(date(r.created_at)) AS INTEGER)) AS oldest_hold_days,"
        " CAST(julianday(po.ship_date) - julianday(?) AS INTEGER) AS days_to_ship"
        " FROM reservations r JOIN purchase_orders po ON po.id = r.po_id"
        " WHERE r.status = 'held'"
        " GROUP BY po.code, po.ship_date ORDER BY days_to_ship, po",
        (as_of.isoformat(), as_of.isoformat()),
        "po=po;ship_date=ship_date;reservations=reservations;"
        "held_m=q(dec(held_m), '0.001');oldest_hold_days=oldest_hold_days;"
        "days_to_ship=days_to_ship;"
        "state='at_risk' if oldest_hold_days > 30 or days_to_ship <= 7 else 'held'",
        "'holds_at_risk' if n_state('at_risk') else 'holds_current'",
        "orders=len(entries);at_risk_orders=n_state('at_risk');"
        "held_m=q(total('held_m'), '0.001')",
    )
