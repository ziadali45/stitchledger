"""Booking cutoff risk board split from schedule-risk boards."""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.boards import declared_board
from stitchledger.render import BoardResult
from stitchledger.store import Session


def booking_cutoff_board(session: Session, *, as_of: date, horizon_days: int = 14) -> BoardResult:
    """Active bookings against cutoff, ship date and packed quantity.

    A booked or confirmed booking past cutoff has missed its vessel
    whether or not anyone cancelled it. An ETD after the order ship
    date is late by construction. Loaded bookings are past the
    cutoff question and report as loaded.
    """
    horizon = v.require_range(v.parse_int(horizon_days, "horizon_days"), "horizon_days", 0, 365)
    return declared_board(
        session,
        as_of,
        "SELECT bk.code AS booking, bk.carrier, bk.method, bk.etd, bk.eta,"
        " bk.cutoff_date, bk.status, po.code AS po, po.quantity, po.ship_date,"
        " COALESCE((SELECT SUM(c.quantity) FROM cartons c WHERE c.po_id = po.id"
        "   AND c.status IN ('packed', 'labelled', 'shipped')), 0) AS packed"
        " FROM shipment_bookings bk JOIN purchase_orders po ON po.id = bk.po_id"
        " WHERE bk.status IN ('booked', 'confirmed', 'loaded')"
        " ORDER BY bk.cutoff_date, bk.code",
        (),
        "booking=booking; po=po; carrier=carrier; method=method; status=status;"
        " cutoff_date=cutoff_date; etd=etd; eta=eta; ship_date=ship_date;"
        " days_to_cutoff=days_to(cutoff_date); days_to_etd=days_to(etd);"
        " transit_days=between(etd, eta); ship_gap_days=between(etd, ship_date);"
        " quantity=quantity; packed=packed; packed_pct=pct_text(packed, quantity);"
        " state='cutoff_missed' if status in ('booked', 'confirmed')"
        " and days_to_cutoff < 0 else 'etd_after_ship' if ship_gap_days < 0"
        " else 'cutoff_imminent' if status in ('booked', 'confirmed')"
        " and days_to_cutoff <= 3 and packed < quantity"
        " else 'loaded' if status == 'loaded'"
        " else 'cutoff_within_horizon' if days_to_cutoff <= horizon else 'booked_ok'",
        "'cutoff_missed_present' if n_state('cutoff_missed')"
        " else 'etd_after_ship_present' if n_state('etd_after_ship')"
        " else 'cutoff_imminent_present' if n_state('cutoff_imminent')"
        " else 'bookings_ready' if entries else 'no_active_bookings'",
        "horizon_days=horizon; active_bookings=len(entries);"
        " cutoff_missed=n_state('cutoff_missed');"
        " cutoff_imminent=n_state('cutoff_imminent');"
        " etd_after_ship=n_state('etd_after_ship')",
        extra={"horizon": horizon},
    )
