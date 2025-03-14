"""Forward-looking risk boards over orders, fabric, lines and defects.

Each board aggregates in SQL and scores in Python with the weights
stated in its docstring, so a merchandiser can see why an order or
line is flagged instead of trusting a colour. Verdicts name the
worst band present; negative verdicts answer exit 1 at the CLI.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import Payload, board_payload, verdict_payload
from stitchledger.store import Session, row_int, row_text


def order_risk_scoreboard(session: Session, *, as_of: date) -> Payload:
    """Open orders scored by time, production, packing and TNA slippage.

    Score is 0-100: up to 40 for ship-date pressure inside thirty
    days, 30 for the unproduced share, 20 for the unpacked share and
    10 for overdue TNA tasks capped at five. Bands: 70+ critical,
    45+ watch, otherwise steady. Produced and packed come from the
    entry and carton ledgers, never from order status text.
    """
    day = as_of.isoformat()
    order_rows = session.fetchall(
        "SELECT po.code AS po, b.code AS buyer, po.quantity, po.ship_date,"
        " CAST(julianday(po.ship_date) - julianday(?) AS INTEGER) AS days_to_ship,"
        " COALESCE((SELECT SUM(produced) FROM production_entries pe"
        "   WHERE pe.po_id = po.id), 0) AS produced,"
        " COALESCE((SELECT SUM(quantity) FROM cartons c"
        "   WHERE c.po_id = po.id AND c.status != 'held'), 0) AS packed,"
        " (SELECT COUNT(*) FROM tna_tasks t WHERE t.po_id = po.id"
        "   AND t.status IN ('pending', 'blocked') AND t.planned_date < ?) AS tna_overdue"
        " FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id"
        " WHERE po.status IN ('confirmed', 'in_production')"
        " ORDER BY po.ship_date, po.code",
        (day, day),
    )
    risk_entries: list[Payload] = []
    for order_row in order_rows:
        order_risk_quantity = row_int(order_row, "quantity")
        days_to_ship = row_int(order_row, "days_to_ship")
        produced = row_int(order_row, "produced")
        packed = row_int(order_row, "packed")
        overdue_tasks = row_int(order_row, "tna_overdue")
        time_pressure = (
            Decimal(40)
            if days_to_ship <= 0
            else max(Decimal(0), Decimal(40) * (30 - days_to_ship) / 30)
        )
        unproduced_share = (
            Decimal(max(order_risk_quantity - produced, 0)) / order_risk_quantity
            if order_risk_quantity
            else Decimal(0)
        )
        unpacked_share = (
            Decimal(max(order_risk_quantity - packed, 0)) / order_risk_quantity
            if order_risk_quantity
            else Decimal(0)
        )
        order_risk_score = (
            time_pressure + 30 * unproduced_share + 20 * unpacked_share + 2 * min(overdue_tasks, 5)
        )
        band = (
            "critical"
            if order_risk_score >= 70
            else "watch"
            if order_risk_score >= 45
            else "steady"
        )
        risk_entries.append(
            {
                "po": order_row["po"],
                "buyer": order_row["buyer"],
                "quantity": order_risk_quantity,
                "ship_date": order_row["ship_date"],
                "days_to_ship": days_to_ship,
                "produced": produced,
                "packed": packed,
                "tna_overdue": overdue_tasks,
                "risk_score": v.quantize(order_risk_score),
                "band": band,
            }
        )
    critical = sum(1 for order_risk_entry in risk_entries if order_risk_entry["band"] == "critical")
    watch = sum(1 for order_risk_entry in risk_entries if order_risk_entry["band"] == "watch")
    return verdict_payload(
        "critical_present" if critical else "watch_present" if watch else "steady_book",
        as_of=day,
        open_orders=len(risk_entries),
        critical=critical,
        watch=watch,
        rows=risk_entries,
    )


def fabric_cover_horizon(session: Session, *, as_of: date) -> Payload:
    """Inspected free metres against held demand, by fabric and colour.

    Cover is free inspected metres over metres already held in
    reservations for open orders. Below one means held orders alone
    exhaust inspected stock and new cutting must wait for inspection;
    uninspected length is named separately so it is never counted as
    cover it has not earned yet.
    """
    cover_rows = session.fetchall(
        "SELECT fr.fabric_code, fr.colour,"
        " dec_sum(fr.inspected_m) AS inspected_m,"
        " dec_sum(CASE WHEN fr.status = 'received' THEN fr.length_m"
        "     ELSE '0' END) AS uninspected_m,"
        " COUNT(*) AS rolls"
        " FROM fabric_rolls fr WHERE fr.status != 'rejected'"
        " GROUP BY fr.fabric_code, fr.colour"
        " ORDER BY fr.fabric_code, fr.colour",
        (),
    )
    held_rows = session.fetchall(
        "SELECT fr.fabric_code, fr.colour, dec_sum(r.metres) AS held_m,"
        " COUNT(DISTINCT r.po_id) AS held_orders"
        " FROM reservations r JOIN fabric_rolls fr ON fr.id = r.roll_id"
        " JOIN purchase_orders po ON po.id = r.po_id"
        " WHERE r.status = 'held' AND po.status IN ('confirmed', 'in_production')"
        " GROUP BY fr.fabric_code, fr.colour",
        (),
    )
    held_by_key = {
        (row_text(held_row, "fabric_code"), row_text(held_row, "colour")): held_row
        for held_row in held_rows
    }
    cover_entries: list[Payload] = []
    for cover_row in cover_rows:
        key = (row_text(cover_row, "fabric_code"), row_text(cover_row, "colour"))
        inspected = Decimal(str(cover_row["inspected_m"] or 0))
        held_match = held_by_key.get(key)
        held = Decimal(str(held_match["held_m"])) if held_match else Decimal(0)
        free = inspected - held
        cover_ratio = free / held if held > 0 else None
        fabric_cover_state = (
            "short"
            if free < 0
            else "thin"
            if cover_ratio is not None and cover_ratio < Decimal("0.25")
            else "covered"
        )
        cover_entries.append(
            {
                "fabric_code": key[0],
                "colour": key[1],
                "rolls": row_int(cover_row, "rolls"),
                "inspected_m": v.quantize(inspected, "0.001"),
                "held_m": v.quantize(held, "0.001"),
                "free_m": v.quantize(free, "0.001"),
                "uninspected_m": v.quantize(Decimal(str(cover_row["uninspected_m"] or 0)), "0.001"),
                "held_orders": row_int(held_match, "held_orders") if held_match else 0,
                "cover_ratio": v.quantize(cover_ratio, "0.0001")
                if cover_ratio is not None
                else None,
                "state": fabric_cover_state,
            }
        )
    short = sum(1 for fabric_cover_entry in cover_entries if fabric_cover_entry["state"] == "short")
    thin = sum(1 for fabric_cover_entry in cover_entries if fabric_cover_entry["state"] == "thin")
    return board_payload(
        as_of,
        cover_entries,
        "cover_short" if short else "cover_thin" if thin else "cover_ok",
        fabric_colours=len(cover_entries),
        short=short,
        thin=thin,
    )
