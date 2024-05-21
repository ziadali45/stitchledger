"""Fabric test verdicts, shade-lot allocation and remnant reuse.

A fabric test verdict is derived from kind, result and limit in one
place: shrinkage/formaldehyde/ph-style ceilings pass at or below the
limit, colourfastness grades pass at or above it. Shade allocation
plans which inspected rolls cover a requirement without mixing shade
lots inside one allocation unless the caller explicitly allows it, and
never plans more than each roll's free inspected metres.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_fabric import roll_position
from stitchledger.errors import refused
from stitchledger.records import create_record, get_record
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int

# Kinds where a higher result is better (grade scales); the rest are
# ceilings where lower is better.
HIGHER_IS_BETTER = frozenset({"colourfastness"})


@dataclass(frozen=True)
class _Candidate:
    roll: str
    shade_lot: str
    free_m: Decimal


def test_verdict(kind: str, result: Decimal, limit: Decimal) -> str:
    if kind in HIGHER_IS_BETTER:
        return "pass" if result >= limit else "fail"
    if kind == "ph":
        # pH is a band around neutral: limit is the allowed deviation.
        return "pass" if abs(result - Decimal("7")) <= limit else "fail"
    return "pass" if abs(result) <= limit else "fail"


def close_fabric_test(session: Session, key: object, *, actor: str) -> dict[str, object]:
    """Close an open fabric test with its derived verdict, atomically."""
    with session.transaction():
        test = get_record(session, entity("fabric-test"), key)
        if test["status"] != "open":
            raise refused("bad_transition", f"fabric-test is {test['status']}, only open closes")
        verdict = test_verdict(
            str(test["kind"]), row_decimal(test, "result_value"), row_decimal(test, "limit_value")
        )
        session.update(
            "fabric_tests",
            row_int(test, "id"),
            {"verdict": verdict, "status": "closed"},
            actor=actor,
            action="fabric-test.verdict",
            expect={"status": "open"},
        )
        result = get_record(session, entity("fabric-test"), row_int(test, "id"))
        result["roll"] = get_record(session, entity("fabric-roll"), row_int(test, "roll_id"))[
            "code"
        ]
        return result


def roll_test_summary(session: Session, roll_id: int) -> dict[str, object]:
    """Latest closed verdict per test kind for one roll, plus failures."""
    roll = get_record(session, entity("fabric-roll"), roll_id)
    rows = session.fetchall(
        "SELECT kind, verdict, result_value, limit_value, unit FROM fabric_tests"
        " WHERE roll_id = ? AND status = 'closed' ORDER BY id",
        (roll_id,),
    )
    latest: dict[str, dict[str, object]] = {}
    for row in rows:
        latest[str(row["kind"])] = row
    failures = sorted(kind for kind, row in latest.items() if row["verdict"] == "fail")
    return {
        "roll": roll["code"],
        "kinds_tested": sorted(latest),
        "latest": [latest[kind] for kind in sorted(latest)],
        "failures": failures,
        "verdict": "fail" if failures else "pass" if latest else "untested",
    }


def shade_allocation(
    session: Session,
    *,
    fabric_code: str,
    colour: str,
    required_m: object,
    allow_mixed_shade: bool = False,
) -> dict[str, object]:
    """Plan roll coverage for a fabric requirement, shade lot by lot.

    Rolls are considered only when inspected/reserved with free metres.
    Lots are tried largest-free-first; a single lot that covers the
    requirement wins outright (no shade mixing in one garment batch).
    Mixed planning happens only when allowed, and a shortfall is a
    negative answer with the exact missing metres, never a silent plan
    for less fabric than required.
    """
    required = v.decimal_range(required_m, "required_m", "0", "1000000")
    if required <= 0:
        raise refused("bad_requirement", "required_m must be positive")
    rolls = session.fetchall(
        "SELECT id, code, shade_lot FROM fabric_rolls"
        " WHERE fabric_code = ? AND colour = ? AND status IN ('inspected', 'reserved')"
        " ORDER BY shade_lot, code",
        (fabric_code, colour),
    )
    lots: dict[str, list[_Candidate]] = {}
    for roll in rolls:
        position = roll_position(session, row_int(roll, "id"))
        free = row_decimal(position, "free_m")
        if free <= 0:
            continue
        lot = str(roll["shade_lot"])
        lots.setdefault(lot, []).append(_Candidate(str(roll["code"]), lot, free))
    lot_free = {lot: sum((r.free_m for r in rs), Decimal(0)) for lot, rs in lots.items()}
    total_free = sum(lot_free.values(), Decimal(0))

    def plan_from(candidates: list[_Candidate]) -> list[dict[str, object]]:
        plan: list[dict[str, object]] = []
        remaining = required
        for candidate in candidates:
            if remaining <= 0:
                break
            take = min(remaining, candidate.free_m)
            plan.append(
                {"roll": candidate.roll, "shade_lot": candidate.shade_lot, "metres": str(take)}
            )
            remaining -= take
        return plan

    covering = [lot for lot, free in lot_free.items() if free >= required]
    if covering:
        lot = min(covering, key=lambda name: (lot_free[name], name))
        candidates = sorted(lots[lot], key=lambda r: -r.free_m)
        return {
            "fabric_code": fabric_code,
            "colour": colour,
            "required_m": str(required),
            "shade_lots": [lot],
            "mixed_shade": False,
            "plan": plan_from(candidates),
            "shortfall_m": "0",
            "verdict": "covered",
        }
    if allow_mixed_shade and total_free >= required:
        candidates = [r for lot in sorted(lots) for r in sorted(lots[lot], key=lambda r: -r.free_m)]
        plan = plan_from(candidates)
        return {
            "fabric_code": fabric_code,
            "colour": colour,
            "required_m": str(required),
            "shade_lots": sorted({str(row["shade_lot"]) for row in plan}),
            "mixed_shade": True,
            "plan": plan,
            "shortfall_m": "0",
            "verdict": "covered",
        }
    usable = total_free if allow_mixed_shade else max(lot_free.values(), default=Decimal(0))
    return {
        "fabric_code": fabric_code,
        "colour": colour,
        "required_m": str(required),
        "shade_lots": sorted(lots),
        "mixed_shade": False,
        "plan": [],
        "total_free_m": str(total_free),
        "largest_lot_m": str(max(lot_free.values(), default=Decimal(0))),
        "shortfall_m": str(required - usable),
        "verdict": "short",
    }


def return_remnant(
    session: Session, roll_key: object, *, code: str, metres: object, actor: str
) -> dict[str, object]:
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
            actor=actor,
        )


def remnant_stock(session: Session, *, colour: str | None = "") -> dict[str, object]:
    """Available remnant metres by colour and shade lot."""
    colour = colour or ""
    rows = session.fetchall(
        "SELECT colour, shade_lot, metres FROM remnants"
        " WHERE status = 'available' AND (? = '' OR colour = ?) ORDER BY colour, shade_lot",
        (colour, colour),
    )
    grouped: dict[tuple[str, str], tuple[int, Decimal]] = {}
    for row in rows:
        key = (str(row["colour"]), str(row["shade_lot"]))
        pieces, metres = grouped.get(key, (0, Decimal(0)))
        grouped[key] = (pieces + 1, metres + row_decimal(row, "metres"))
    result: list[dict[str, object]] = [
        {"colour": colour, "shade_lot": lot, "pieces": pieces, "metres": str(metres)}
        for (colour, lot), (pieces, metres) in grouped.items()
    ]
    total = sum((metres for _, metres in grouped.values()), Decimal(0))
    return {"rows": result, "total_available_m": str(total)}


def shade_risk(session: Session, *, as_of: date, required_m: object = "1236") -> dict[str, object]:
    """Shade lots whose free metres cannot cover a typical order lay.

    Continuity risk is a lot with some free fabric but less than the
    requirement: the next order in that shade would force mixing lots
    or a re-dye. Aged lots (oldest roll received over 90 days ago)
    are flagged on the same board for store rotation.
    """
    required = v.decimal_range(required_m, "required_m", "0", "1000000")
    rows = session.fetchall(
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
    out: list[dict[str, object]] = []
    risks = 0
    for row in rows:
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
