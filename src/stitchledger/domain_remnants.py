"""Remnant return, stock and shade-risk boards split from materials."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_fabric import roll_position
from stitchledger.errors import refused
from stitchledger.records import create_record, get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int

# Kinds where a higher result is better (grade scales); the rest are
# ceilings where lower is better.
HIGHER_IS_BETTER = frozenset({"colourfastness"})


@dataclass(frozen=True)
def return_remnant(
    session: Session, roll_key: object, *, code: str, metres: object, actor: str
) -> Payload:
    """Return cut remnants to stock against their source roll.

    Remnants only come from rolls that reached cutting (issued/reserved/
    exhausted) and cannot exceed the issued metres for the roll, so
    phantom fabric cannot enter stock through the remnant door.
    """
    amount = v.decimal_range(metres, "metres", "0", "100000")
    if amount <= 0:
        raise refused("bad_remnant", "remnant metres must be positive")
    with session.transaction():
        roll = get_record(session, entity("fabric-roll"), roll_key)
        position = roll_position(session, row_int(roll, "id"))
        issued = row_decimal(position, "issued_m")
        if issued <= 0:
            # Eligibility is issued metres, not current status: a partial
            # issue returns the roll to inspected while cutting holds fabric.
            raise refused(
                "roll_not_issued",
                f"fabric-roll {roll['code']} has no issued metres; remnants come from cutting",
            )
        existing = session.fetchall(
            "SELECT metres FROM remnants WHERE roll_id = ? AND status != 'scrapped'",
            (row_int(roll, "id"),),
        )
        returned = sum((row_decimal(r, "metres") for r in existing), Decimal(0))
        if returned + amount > issued:
            raise refused(
                "remnant_exceeds_issued",
                f"remnants {returned + amount} m exceed issued {issued} m for roll {roll['code']}",
                issued_m=str(issued),
                already_returned_m=str(returned),
            )
        return create_record(
            session,
            entity("remnant"),
            {
                "code": code,
                "roll_id": row_int(roll, "id"),
                "metres": str(amount),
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
        pieces, metres = grouped.get(key, (0, Decimal(0)))
        grouped[key] = (pieces + 1, metres + row_decimal(row, "metres"))
    result: list[Payload] = [
        {"colour": colour, "shade_lot": lot, "pieces": pieces, "metres": str(metres)}
        for (colour, lot), (pieces, metres) in grouped.items()
    ]
    total = sum((metres for _, metres in grouped.values()), Decimal(0))
    return {"rows": result, "total_available_m": str(total)}


def shade_risk(session: Session, *, as_of: date, required_m: object = "1236") -> Payload:
    """Shade lots whose free metres cannot cover a typical order lay.

    Continuity risk is a lot with some free fabric but less than the
    requirement: the next order in that shade would force mixing lots
    or a re-dye. Aged lots (oldest roll received over 90 days ago)
    are flagged on the same board for store rotation.
    """
    required = v.decimal_range(required_m, "required_m", "0", "1000000")
    shade_risk_rows = session.fetchall(
        "SELECT f.fabric_code, f.colour, f.shade_lot, COUNT(*) AS rolls,"
        " COALESCE(SUM(CAST(f.inspected_m AS REAL)), 0) AS inspected_m,"
        " COALESCE(SUM(held.metres), 0) AS held_m,"
        " COALESCE(SUM(issued.metres), 0) AS issued_m,"
        " MIN(f.received_date) AS oldest_received"
        " FROM fabric_rolls f"
        " LEFT JOIN (SELECT roll_id, SUM(CAST(metres AS REAL)) AS metres"
        "   FROM reservations WHERE status = 'held' GROUP BY roll_id) held"
        "   ON held.roll_id = f.id"
        " LEFT JOIN (SELECT roll_id, SUM(CAST(metres AS REAL)) AS metres"
        "   FROM reservations WHERE status = 'issued' GROUP BY roll_id) issued"
        "   ON issued.roll_id = f.id"
        " WHERE f.status IN ('inspected', 'reserved')"
        " GROUP BY f.fabric_code, f.colour, f.shade_lot"
        " ORDER BY f.fabric_code, f.colour, f.shade_lot"
    )
    out: list[Payload] = []
    risks = 0
    for row in shade_risk_rows:
        free = (
            Decimal(str(row["inspected_m"]))
            - Decimal(str(row["held_m"]))
            - Decimal(str(row["issued_m"]))
        )
        oldest = v.parse_date(row["oldest_received"], "received_date")
        age_days = (as_of - oldest).days
        flags: list[str] = []
        if Decimal(0) < free < required:
            flags.append("continuity_risk")
        if age_days > 90:
            flags.append("aged")
        if flags:
            risks += 1
        out.append(
            {
                "fabric_code": row["fabric_code"],
                "colour": row["colour"],
                "shade_lot": row["shade_lot"],
                "rolls": row_int(row, "rolls"),
                "free_m": str(v.quantize(free)),
                "oldest_received": row["oldest_received"],
                "age_days": age_days,
                "flags": flags,
                "verdict": "risk" if flags else "ok",
            }
        )
    return {
        "as_of": as_of.isoformat(),
        "required_m": str(required),
        "lots": len(out),
        "risk_lots": risks,
        "rows": out,
        "verdict": "risk_present" if risks else "no_shade_risk",
    }
