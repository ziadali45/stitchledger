"""Fabric rules: inspection verdicts, reservations and issue control.

A roll can only be reserved after inspection passes the four-point limit.
Held reservations plus issued metres can never exceed inspected length;
over-issue is refused inside the write transaction, never clamped.
Roll position's depth switch carries the fabric depth simulations
(shade continuity across orders, remnant valuation optimisation);
see domain_fabric_depth.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_production import four_point
from stitchledger.domain_fabric_depth import fabric_depth
from stitchledger.engine import Values, calc_payload
from stitchledger.errors import bad_transition, refuse
from stitchledger.records import create_record, fetch_record, resolve_ref
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int, row_text

FOUR_POINT_LIMIT = Decimal(40)


def roll_position(session: Session, roll_id: int, *, depth: bool = False) -> Payload:
    """Inspected, held, issued and free metres for one roll.

    Reservations for the single roll are summed by the exact
    dec_sum aggregate grouped by status, in one query. The depth
    switch attaches the fabric-wide continuity and remnant-valuation
    optimisation simulations (writing nothing); without it the plain
    position is returned exactly as before.
    """
    roll = fetch_record(session, "fabric-roll", roll_id)
    totals = {}
    for row in session.fetchall(
        "SELECT status, dec_sum(metres) AS total,"
        " MAX(CASE WHEN instr(metres, '.') > 0"
        " THEN length(metres) - instr(metres, '.') ELSE 0 END) AS scale"
        " FROM reservations"
        " WHERE roll_id = ? AND status IN ('held','issued') GROUP BY status",
        (roll_id,),
    ):
        # dec_sum normalises trailing zeros; restore the stored scale.
        totals[str(row["status"])] = row_decimal(row, "total").quantize(
            Decimal(1).scaleb(-row_int(row, "scale"))
        )
    held = totals.get("held", Decimal(0))
    issued = totals.get("issued", Decimal(0))
    inspected = row_decimal(roll, "inspected_m")
    length = row_decimal(roll, "length_m")
    position = {
        "roll": roll["code"],
        "status": roll["status"],
        "length_m": str(length),
        "inspected_m": str(inspected),
        "held_m": str(held),
        "issued_m": str(issued),
        "free_m": str(inspected - held - issued),
        "uninspected_m": str(length - inspected),
    }
    if depth:
        position["depth"] = fabric_depth(session, str(roll["fabric_code"]), str(roll["colour"]))
    return position


def inspect_roll(
    session: Session,
    key: object,
    *,
    inspected_m: object,
    points: int,
    length_yards: object,
    width_inches: object,
    actor: str,
) -> Payload:
    """Record inspection; a failing four-point score rejects the roll."""
    values = Values(
        points=v.nonnegative_int(points, "points"),
        length_yards=v.decimal_range(length_yards, "length_yards", "0", "100000"),
        width_inches=v.decimal_range(width_inches, "width_inches", "0", "500"),
        limit_points=session.setting_decimal("four_point_limit", str(FOUR_POINT_LIMIT)),
    )
    inspect_roll_score = calc_payload(four_point(values), "four-point")
    metres = v.decimal_range(inspected_m, "inspected_m", "0", "100000")
    with session.transaction():
        roll = fetch_record(session, "fabric-roll", key)
        if roll["status"] not in {"received", "inspected"}:
            raise bad_transition(f"fabric-roll in status {roll['status']} cannot be inspected")
        if metres > row_decimal(roll, "length_m"):
            refuse("inspected_exceeds_length", "inspected metres exceed roll length")
        new_status = "inspected" if inspect_roll_score["verdict"] == "accept" else "rejected"
        session.update(
            "fabric_rolls",
            row_int(roll, "id"),
            {"inspected_m": str(metres), "points": int(values["points"]), "status": new_status},
            action="fabric-roll.inspect",
            expect={"status": row_text(roll, "status")},
        )
        result = fetch_record(session, "fabric-roll", row_int(roll, "id"))
        result["four_point"] = inspect_roll_score
        return result


def reserve_fabric(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Create a reservation only against inspected, uncommitted metres."""
    with session.transaction():
        # Resolve the roll first so the availability check and the insert
        # share one write transaction; create_record re-resolves cheaply.
        roll_id = resolve_ref(session, "fabric_rolls", raw.get("roll_id"), "roll_id")
        roll = fetch_record(session, "fabric-roll", roll_id)
        if roll["status"] not in {"inspected", "reserved"}:
            refuse(
                "roll_not_inspected",
                f"fabric-roll {roll['code']} is {roll['status']}; inspect it before reserving",
            )
        metres = v.decimal_range(raw.get("metres"), "metres", "0", "100000")
        position = roll_position(session, roll_id)
        free = row_decimal(position, "free_m")
        if metres > free:
            refuse(
                "insufficient_fabric",
                f"requested {metres} m but only {free} m inspected and free",
                free_m=str(free),
            )
        raw = {**raw, "created_by": actor}
        reservation = create_record(session, entity("reservation"), raw, internal=True)
        if roll["status"] == "inspected":
            session.transition(
                "fabric_rolls",
                roll_id,
                "reserved",
                action="fabric-roll.reserve",
                expect_status="inspected",
            )
        reservation["position"] = roll_position(session, roll_id)
        return reservation


def _sync_roll_status(session: Session, roll_id: int, *, action: str) -> None:
    """Derive roll status from held/issued/free metres, one home for the rule."""
    position = roll_position(session, roll_id)
    roll = fetch_record(session, "fabric-roll", roll_id)
    held = row_decimal(position, "held_m")
    issued = row_decimal(position, "issued_m")
    free = row_decimal(position, "free_m")
    # A roll with free inspected metres is reservable again even after a
    # partial issue, so it returns to inspected rather than issued.
    if held > 0:
        new_status = "reserved"
    elif issued > 0 and free == 0:
        new_status = "exhausted"
    else:
        new_status = "inspected"
    if roll["status"] in {"inspected", "reserved", "issued"} and roll["status"] != new_status:
        session.transition(
            "fabric_rolls",
            roll_id,
            new_status,
            action=action,
            expect_status=row_text(roll, "status"),
        )


def _move_reservation(session: Session, key: object, *, to_status: str, verb: str) -> Payload:
    """Held -> issued/released/expired with roll status resynced atomically."""
    with session.transaction():
        reservation = fetch_record(session, "reservation", key)
        if reservation["status"] != "held":
            raise bad_transition(f"reservation is {reservation['status']}, only held can {verb}")
        session.transition(
            "reservations",
            row_int(reservation, "id"),
            to_status,
            action=f"reservation.{verb}",
            expect_status="held",
        )
        roll_id = row_int(reservation, "roll_id")
        _sync_roll_status(session, roll_id, action=f"fabric-roll.{verb}")
        result = fetch_record(session, "reservation", row_int(reservation, "id"))
        result["position"] = roll_position(session, roll_id)
        return result


def issue_reservation(session: Session, key: object, *, actor: str) -> Payload:
    """Issue a held reservation to cutting and update the roll status."""
    return _move_reservation(session, key, to_status="issued", verb="issue")


def release_reservation(session: Session, key: object, *, actor: str) -> Payload:
    return _move_reservation(session, key, to_status="released", verb="release")


def expire_reservation(session: Session, key: object, *, actor: str) -> Payload:
    """Expire a held reservation and return the roll to inspected atomically."""
    return _move_reservation(session, key, to_status="expired", verb="expire")
