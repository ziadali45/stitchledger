"""Reservation expiry board: held fabric ageing against ship dates.

Reservation continuity proves held metres cover orders; expiry
risk names held metres whose order ships soon or whose hold is
old enough to be fiction. Fabric held for a shipped or distant
order is fabric another order cannot cut.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_decimal, row_int, row_text


def reservation_expiry_board(session: Session, *, as_of: date) -> BoardResult:
    """Held reservations by order with hold age and days to ship.

    Only held reservations tie fabric up; issued metres are gone
    and released metres are free. A hold older than thirty days
    or shipping within a week is named at risk.
    """
    expiry_rows = session.fetchall(
        "SELECT po.code AS po, po.ship_date, COUNT(*) AS reservations,"
        " dec_round(dec_sum(r.metres), 1) AS held_m,"
        " MAX(CAST(julianday(?) - julianday(date(r.created_at)) AS INTEGER)) AS oldest_hold_days,"
        " CAST(julianday(po.ship_date) - julianday(?) AS INTEGER) AS days_to_ship"
        " FROM reservations r JOIN purchase_orders po ON po.id = r.po_id"
        " WHERE r.status = 'held'"
        " GROUP BY po.code, po.ship_date ORDER BY days_to_ship, po",
        (as_of.isoformat(), as_of.isoformat()),
    )
    expiry_entries: list[Payload] = []
    at_risk = 0
    total_held = Decimal(0)
    for expiry_row in expiry_rows:
        held_m = row_decimal(expiry_row, "held_m")
        total_held += held_m
        oldest_days = row_int(expiry_row, "oldest_hold_days")
        days_to_ship = row_int(expiry_row, "days_to_ship")
        state = "at_risk" if oldest_days > 30 or days_to_ship <= 7 else "held"
        at_risk += state == "at_risk"
        expiry_entries.append(
            {
                "po": row_text(expiry_row, "po"),
                "ship_date": row_text(expiry_row, "ship_date"),
                "reservations": row_int(expiry_row, "reservations"),
                "held_m": v.quantize(held_m, "0.001"),
                "oldest_hold_days": oldest_days,
                "days_to_ship": days_to_ship,
                "state": state,
            }
        )
    return (
        as_of,
        expiry_entries,
        ("holds_at_risk" if at_risk else "holds_current"),
        {
            "orders": len(expiry_entries),
            "at_risk_orders": at_risk,
            "held_m": v.quantize(total_held, "0.001"),
        },
    )
