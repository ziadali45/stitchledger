"""Shipment scheduling: bookings against cutoffs, quotes and late risk.

A booking is a promise against a vessel or flight cutoff, so the rules
live here rather than in generic record writes: dates must order
cutoff <= ETD <= ETA, one active booking per order, loading requires an
accepted final audit and packed cartons, and the board names every open
order that is unbooked, past cutoff or short of packed quantity as the
cutoff approaches. All board reads are set-based: one aggregate query
answers for every open order.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_quality import shipment_release_check
from stitchledger.errors import refused
from stitchledger.records import create_record, get_record, transition_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int

ACTIVE_BOOKING = ("booked", "confirmed", "loaded")
OPEN_PO = ("confirmed", "in_production")


def _booking_dates(raw: dict[str, object]) -> tuple[date, date, date]:
    etd = v.parse_date(raw.get("etd"), "etd")
    eta = v.parse_date(raw.get("eta"), "eta")
    cutoff = v.parse_date(raw.get("cutoff_date"), "cutoff_date")
    if cutoff > etd:
        raise refused("cutoff_after_etd", "cutoff_date cannot be after etd")
    if eta < etd:
        raise refused("eta_before_etd", "eta cannot be before etd")
    return etd, eta, cutoff


def book_shipment(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Book freight for an open order; one active booking per order."""
    _booking_dates(raw)
    with session.transaction():
        book_shipment_order = get_record(session, entity("purchase-order"), raw.get("po_id"))
        if book_shipment_order["status"] not in OPEN_PO:
            raise refused(
                "order_not_open",
                f"purchase order is {book_shipment_order['status']}, not open for booking",
            )
        active = session.scalar_int(
            "SELECT COUNT(*) AS n FROM shipment_bookings"
            " WHERE po_id = ? AND status IN ('booked', 'confirmed', 'loaded')",
            (row_int(book_shipment_order, "id"),),
        )
        if active:
            raise refused(
                "booking_exists",
                "order already has an active booking; cancel or reschedule it first",
            )
        record = create_record(session, entity("shipment-booking"), raw)
        record["po_code"] = book_shipment_order["code"]
        record["ship_date"] = book_shipment_order["ship_date"]
        record["days_before_ship_date"] = (
            v.parse_date(book_shipment_order["ship_date"], "ship_date")
            - v.parse_date(record["etd"], "etd")
        ).days
        return record


def advance_booking(session: Session, booking_id: int, *, to_status: str, actor: str) -> Payload:
    """Move a booking forward; loading checks audit release and packing."""
    with session.transaction():
        booking = get_record(session, entity("shipment-booking"), booking_id)
        if to_status == "loaded":
            po_id = row_int(booking, "po_id")
            release = shipment_release_check(session, po_id)
            if not release["releasable"]:
                raise refused(
                    "shipment_not_released",
                    "final audit has not accepted this order; it cannot load",
                    details={"release": release},
                )
            packed = session.scalar_int(
                "SELECT COALESCE(SUM(quantity), 0) AS n FROM cartons"
                " WHERE po_id = ? AND status IN ('packed', 'labelled')",
                (po_id,),
            )
            if packed <= 0:
                raise refused("nothing_packed", "no packed cartons to load for this order")
        moved = transition_record(
            session, entity("shipment-booking"), booking_id, to_status, internal=True
        )
        moved["verdict"] = to_status
        return moved


def reschedule_booking(
    session: Session, booking_id: int, *, etd: str, eta: str, cutoff_date: str, actor: str
) -> Payload:
    """Move an unloaded booking to new dates, keeping date order rules."""
    _booking_dates({"etd": etd, "eta": eta, "cutoff_date": cutoff_date})
    with session.transaction():
        booking = get_record(session, entity("shipment-booking"), booking_id)
        if booking["status"] not in ("booked", "confirmed"):
            raise refused(
                "booking_locked",
                f"booking is {booking['status']}; only booked/confirmed can reschedule",
            )
        session.update(
            "shipment_bookings",
            booking_id,
            {"etd": etd, "eta": eta, "cutoff_date": cutoff_date},
            action="shipment-booking.reschedule",
            expect={"status": str(booking["status"])},
        )
        moved = get_record(session, entity("shipment-booking"), booking_id)
        moved["verdict"] = "rescheduled"
        return moved


def schedule_board(session: Session, *, as_of: date) -> Payload:
    """Every open order with its booking, packing and cutoff risk.

    One set-based query joins the active booking, packed carton quantity
    and latest closed final-audit result per order; verdicts are then
    pure date arithmetic over those rows.
    """
    schedule_rows = session.fetchall(
        "SELECT po.id AS po_id, po.code AS po_code, po.quantity, po.ship_date,"
        " b.code AS booking_code, b.carrier, b.method, b.etd, b.cutoff_date,"
        " b.status AS booking_status,"
        " COALESCE((SELECT SUM(c.quantity) FROM cartons c WHERE c.po_id = po.id"
        "   AND c.status IN ('packed', 'labelled', 'shipped')), 0) AS packed,"
        " (SELECT i.result FROM inspections i WHERE i.po_id = po.id"
        "   AND i.kind IN ('final', 'pre_shipment') AND i.status = 'closed'"
        "   ORDER BY i.inspected_date DESC, i.id DESC LIMIT 1) AS final_result"
        " FROM purchase_orders po"
        " LEFT JOIN shipment_bookings b ON b.po_id = po.id"
        "   AND b.status IN ('booked', 'confirmed', 'loaded', 'sailed')"
        " WHERE po.status IN ('confirmed', 'in_production')"
        " ORDER BY po.ship_date, po.code"
    )
    board: list[Payload] = []
    counts = {"on_track": 0, "at_risk": 0, "cutoff_missed": 0, "unbooked": 0, "unbooked_late": 0}
    for row in schedule_rows:
        ship_date = v.parse_date(row["ship_date"], "ship_date")
        packed = row_int(row, "packed")
        schedule_board_quantity = row_int(row, "quantity")
        if row["booking_code"] is None:
            schedule_board_verdict = "unbooked_late" if ship_date < as_of else "unbooked"
            days_to_cutoff = None
        else:
            cutoff = v.parse_date(row["cutoff_date"], "cutoff_date")
            days_to_cutoff = (cutoff - as_of).days
            if days_to_cutoff < 0 and row["booking_status"] != "sailed":
                schedule_board_verdict = "cutoff_missed"
            elif days_to_cutoff <= 3 and packed < schedule_board_quantity:
                schedule_board_verdict = "at_risk"
            else:
                schedule_board_verdict = "on_track"
        counts[schedule_board_verdict] += 1
        board.append(
            {
                "po_code": row["po_code"],
                "quantity": schedule_board_quantity,
                "packed": packed,
                "ship_date": row["ship_date"],
                "booking_code": row["booking_code"],
                "carrier": row["carrier"],
                "method": row["method"],
                "etd": row["etd"],
                "cutoff_date": row["cutoff_date"],
                "booking_status": row["booking_status"],
                "final_result": row["final_result"] or "none",
                "days_to_cutoff": days_to_cutoff,
                "verdict": schedule_board_verdict,
            }
        )
    attention = counts["cutoff_missed"] + counts["unbooked_late"] + counts["at_risk"]
    return {
        "as_of": as_of.isoformat(),
        "rows": board,
        "counts": counts,
        "verdict": "attention" if attention else "clear",
    }


def quote_comparison(session: Session, po_id: int, *, cbm: str, as_of: date) -> Payload:
    """Price every still-valid freight quote for an order's volume.

    Quotes are ranked by total cost; the cheapest that still arrives by
    the order ship date is named separately, because the cheapest quote
    overall is useless if it lands after the buyer deadline.
    """
    volume = v.decimal_range(cbm, "cbm", low="0.001", high="100000")
    quote_comparison_order = get_record(session, entity("purchase-order"), po_id)
    ship_date = v.parse_date(quote_comparison_order["ship_date"], "ship_date")
    quote_comparison_rows = session.fetchall(
        "SELECT code, carrier, method, origin, destination, rate_cents_per_cbm,"
        " transit_days, valid_until FROM freight_quotes"
        " WHERE status = 'active' AND valid_until >= ?"
        " ORDER BY rate_cents_per_cbm, transit_days, code",
        (as_of.isoformat(),),
    )
    quotes: list[Payload] = []
    for row in quote_comparison_rows:
        quote_comparison_total = (Decimal(row_int(row, "rate_cents_per_cbm")) * volume).quantize(
            Decimal("1")
        )
        arrival = as_of + timedelta(days=row_int(row, "transit_days"))
        quotes.append(
            {
                "code": row["code"],
                "carrier": row["carrier"],
                "method": row["method"],
                "lane": f"{row['origin']}->{row['destination']}",
                "rate_cents_per_cbm": row_int(row, "rate_cents_per_cbm"),
                "total_cents": int(quote_comparison_total),
                "total_usd": v.format_money(int(quote_comparison_total)),
                "transit_days": row_int(row, "transit_days"),
                "arrival_date": arrival.isoformat(),
                "meets_ship_date": arrival <= ship_date,
                "valid_until": row["valid_until"],
            }
        )
    meeting = [q for q in quotes if q["meets_ship_date"]]
    return {
        "po_code": quote_comparison_order["code"],
        "ship_date": quote_comparison_order["ship_date"],
        "cbm": str(volume),
        "quotes": quotes,
        "cheapest": quotes[0]["code"] if quotes else None,
        "cheapest_meeting_ship_date": meeting[0]["code"] if meeting else None,
        "verdict": "quoted" if meeting else "no_quote",
    }


def consolidation_plan(session: Session, *, as_of: date) -> Payload:
    """Open orders grouped by buyer and ship week for consolidation.

    Orders for one buyer leaving in the same ISO week are candidates for
    one container; the plan shows quantity, booked share and the earliest
    cutoff in each group so a forwarder call can cover the group.
    """
    consolidation_rows = session.fetchall(
        "SELECT b.code AS buyer_code, strftime('%Y-W%W', po.ship_date) AS ship_week,"
        " COUNT(*) AS orders, SUM(po.quantity) AS quantity,"
        " SUM(CASE WHEN bk.id IS NOT NULL THEN 1 ELSE 0 END) AS booked,"
        " MIN(bk.cutoff_date) AS earliest_cutoff, MIN(po.ship_date) AS first_ship_date"
        " FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id"
        " LEFT JOIN shipment_bookings bk ON bk.po_id = po.id"
        "   AND bk.status IN ('booked', 'confirmed', 'loaded')"
        " WHERE po.status IN ('confirmed', 'in_production') AND po.ship_date >= ?"
        " GROUP BY b.code, ship_week ORDER BY ship_week, b.code",
        (as_of.isoformat(),),
    )
    groups = [
        {
            "buyer_code": row["buyer_code"],
            "ship_week": row["ship_week"],
            "orders": row_int(row, "orders"),
            "quantity": row_int(row, "quantity"),
            "booked": row_int(row, "booked"),
            "earliest_cutoff": row["earliest_cutoff"],
            "first_ship_date": row["first_ship_date"],
            "consolidatable": row_int(row, "orders") > 1,
        }
        for row in consolidation_rows
    ]
    return {
        "as_of": as_of.isoformat(),
        "groups": groups,
        "consolidatable_groups": sum(1 for g in groups if g["consolidatable"]),
        "verdict": "planned" if groups else "empty",
    }
