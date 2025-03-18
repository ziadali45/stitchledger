"""Booking cutoff risk board split from schedule-risk boards."""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int


def booking_cutoff_board(session: Session, *, as_of: date, horizon_days: int = 14) -> BoardResult:
    """Active bookings against cutoff, ship date and packed quantity.

    A booked or confirmed booking past cutoff has missed its vessel
    whether or not anyone cancelled it. An ETD after the order ship
    date is late by construction. Loaded bookings are past the
    cutoff question and report as loaded.
    """
    horizon = v.require_range(v.parse_int(horizon_days, "horizon_days"), "horizon_days", 0, 365)
    booking_cutoff_rows = session.fetchall(
        "SELECT bk.code AS booking, bk.carrier, bk.method, bk.etd, bk.eta,"
        " bk.cutoff_date, bk.status, po.code AS po, po.quantity, po.ship_date,"
        " COALESCE((SELECT SUM(c.quantity) FROM cartons c WHERE c.po_id = po.id"
        "   AND c.status IN ('packed', 'labelled', 'shipped')), 0) AS packed"
        " FROM shipment_bookings bk JOIN purchase_orders po ON po.id = bk.po_id"
        " WHERE bk.status IN ('booked', 'confirmed', 'loaded')"
        " ORDER BY bk.cutoff_date, bk.code",
        (),
    )
    booking_cutoff_entries: list[Payload] = []
    for row in booking_cutoff_rows:
        cutoff = v.parse_date(row["cutoff_date"], "cutoff_date")
        etd = v.parse_date(row["etd"], "etd")
        eta = v.parse_date(row["eta"], "eta")
        ship_date = v.parse_date(row["ship_date"], "ship_date")
        booking_cutoff_quantity = row_int(row, "quantity")
        packed = row_int(row, "packed")
        days_to_cutoff = (cutoff - as_of).days
        if row["status"] in ("booked", "confirmed") and days_to_cutoff < 0:
            booking_cutoff_state = "cutoff_missed"
        elif etd > ship_date:
            booking_cutoff_state = "etd_after_ship"
        elif (
            row["status"] in ("booked", "confirmed")
            and days_to_cutoff <= 3
            and packed < booking_cutoff_quantity
        ):
            booking_cutoff_state = "cutoff_imminent"
        elif row["status"] == "loaded":
            booking_cutoff_state = "loaded"
        elif days_to_cutoff <= horizon:
            booking_cutoff_state = "cutoff_within_horizon"
        else:
            booking_cutoff_state = "booked_ok"
        booking_cutoff_entries.append(
            {
                "booking": row["booking"],
                "po": row["po"],
                "carrier": row["carrier"],
                "method": row["method"],
                "status": row["status"],
                "cutoff_date": row["cutoff_date"],
                "etd": row["etd"],
                "eta": row["eta"],
                "ship_date": row["ship_date"],
                "days_to_cutoff": days_to_cutoff,
                "days_to_etd": (etd - as_of).days,
                "transit_days": (eta - etd).days,
                "ship_gap_days": (ship_date - etd).days,
                "quantity": booking_cutoff_quantity,
                "packed": packed,
                "packed_pct": v.percent_text(packed, booking_cutoff_quantity),
                "state": booking_cutoff_state,
            }
        )
    states = {str(row["state"]) for row in booking_cutoff_entries}
    if "cutoff_missed" in states:
        booking_cutoff_verdict = "cutoff_missed_present"
    elif "etd_after_ship" in states:
        booking_cutoff_verdict = "etd_after_ship_present"
    elif "cutoff_imminent" in states:
        booking_cutoff_verdict = "cutoff_imminent_present"
    elif booking_cutoff_entries:
        booking_cutoff_verdict = "bookings_ready"
    else:
        booking_cutoff_verdict = "no_active_bookings"
    return (
        as_of,
        booking_cutoff_entries,
        booking_cutoff_verdict,
        {
            "horizon_days": horizon_days,
            "active_bookings": len(booking_cutoff_entries),
            "cutoff_missed": sum(
                1 for row in booking_cutoff_entries if row["state"] == "cutoff_missed"
            ),
            "cutoff_imminent": sum(
                1 for row in booking_cutoff_entries if row["state"] == "cutoff_imminent"
            ),
            "etd_after_ship": sum(
                1 for row in booking_cutoff_entries if row["state"] == "etd_after_ship"
            ),
        },
    )
