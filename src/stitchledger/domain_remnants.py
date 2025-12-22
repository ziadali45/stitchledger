"""Remnant return, stock and shade-risk boards split from materials."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.boards import board
from stitchledger.domain_fabric import roll_position
from stitchledger.errors import refuse
from stitchledger.records import create_record, get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int


def return_remnant(
    session: Session, roll_key: object, *, code: str, metres: object, actor: str
) -> Payload:
    """Return cut remnants to stock against their source roll.

    Remnants only come from rolls that reached cutting (issued/reserved/
    exhausted) and cannot exceed the issued metres for the roll, so
    phantom fabric cannot enter stock through the remnant door.
    """
    remnant_amount = v.decimal_range(metres, "metres", "0", "100000")
    if remnant_amount <= 0:
        refuse("bad_remnant", "remnant metres must be positive")
    with session.transaction():
        roll = get_record(session, entity("fabric-roll"), roll_key)
        position = roll_position(session, row_int(roll, "id"))
        issued = row_decimal(position, "issued_m")
        if issued <= 0:
            # Eligibility is issued metres, not current status: a partial
            # issue returns the roll to inspected while cutting holds fabric.
            refuse(
                "roll_not_issued",
                f"fabric-roll {roll['code']} has no issued metres; remnants come from cutting",
            )
        existing = session.fetchall(
            "SELECT metres FROM remnants WHERE roll_id = ? AND status != 'scrapped'",
            (row_int(roll, "id"),),
        )
        returned = sum((row_decimal(r, "metres") for r in existing), Decimal(0))
        if returned + remnant_amount > issued:
            refuse(
                "remnant_exceeds_issued",
                f"remnants {returned + remnant_amount} m exceed issued {issued} m "
                f"for roll {roll['code']}",
                issued_m=str(issued),
                already_returned_m=str(returned),
            )
        return create_record(
            session,
            entity("remnant"),
            {
                "code": code,
                "roll_id": row_int(roll, "id"),
                "metres": str(remnant_amount),
                "colour": roll["colour"],
                "shade_lot": roll["shade_lot"],
            },
        )


def remnant_stock(session: Session, *, colour: str | None = "") -> Payload:
    """Available remnant metres by colour and shade lot."""
    colour = colour or ""
    remnant_stock_rows = session.fetchall(
        "SELECT colour, shade_lot, metres FROM remnants"
        " WHERE status = 'available' AND (? = '' OR colour = ?) ORDER BY colour, shade_lot",
        (colour, colour),
    )
    grouped: dict[tuple[str, str], tuple[int, Decimal]] = {}
    for row in remnant_stock_rows:
        key = (str(row["colour"]), str(row["shade_lot"]))
        remnant_stock_pieces, metres = grouped.get(key, (0, Decimal(0)))
        grouped[key] = (remnant_stock_pieces + 1, metres + row_decimal(row, "metres"))
    result: list[Payload] = [
        {"colour": colour, "shade_lot": lot, "pieces": remnant_stock_pieces, "metres": str(metres)}
        for (colour, lot), (remnant_stock_pieces, metres) in grouped.items()
    ]
    remnant_stock_total = sum((metres for _, metres in grouped.values()), Decimal(0))
    return {"rows": result, "total_available_m": str(remnant_stock_total)}


@board(
    "SELECT f.fabric_code, f.colour, f.shade_lot, COUNT(*) AS rolls,"
    " COALESCE(dec_sum(f.inspected_m), '0') AS inspected_total,"
    " COALESCE(dec_sum(held.metres), '0') AS held_total,"
    " COALESCE(dec_sum(issued.metres), '0') AS issued_total,"
    " MIN(f.received_date) AS oldest_received"
    " FROM fabric_rolls f"
    " LEFT JOIN (SELECT roll_id, dec_sum(metres) AS metres"
    "   FROM reservations WHERE status = 'held' GROUP BY roll_id) held"
    "   ON held.roll_id = f.id"
    " LEFT JOIN (SELECT roll_id, dec_sum(metres) AS metres"
    "   FROM reservations WHERE status = 'issued' GROUP BY roll_id) issued"
    "   ON issued.roll_id = f.id"
    " WHERE f.status IN ('inspected', 'reserved')"
    " GROUP BY f.fabric_code, f.colour, f.shade_lot"
    " ORDER BY f.fabric_code, f.colour, f.shade_lot",
    "fabric_code; colour; shade_lot; rolls;"
    " _free=dec(inspected_total) - dec(held_total) - dec(issued_total);"
    " free_m=str(q(_free)); oldest_received;"
    " age_days=days_since(oldest_received);"
    " flags=[name for name, hit in"
    "   (('continuity_risk', dec(0) < _free < required),"
    "    ('aged', age_days > 90)) if hit];"
    " verdict='risk' if flags else 'ok'",
    "'risk_present' if n_where('verdict', 'risk') else 'no_shade_risk'",
    "required_m=str(required); lots=len(entries);"
    " risk_lots=n_where('verdict', 'risk')",
)
def shade_risk(
    session: Session, *, as_of: date, required_m: object = "1236"
) -> dict[str, object]:
    """Shade lots whose free metres cannot cover a typical order lay.

    Continuity risk is a lot with some free fabric but less than the
    requirement: the next order in that shade would force mixing lots
    or a re-dye. Aged lots (oldest roll received over 90 days ago)
    are flagged on the same board for store rotation.
    """
    return {"required": v.decimal_range(required_m, "required_m", "0", "1000000")}
