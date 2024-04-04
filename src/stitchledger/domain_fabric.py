"""Fabric rules: inspection verdicts, reservations and issue control.

A roll can only be reserved after inspection passes the four-point limit.
Held reservations plus issued metres can never exceed inspected length;
over-issue is refused inside the write transaction, never clamped.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_production import four_point
from stitchledger.engine import Values
from stitchledger.errors import refused
from stitchledger.records import create_record, get_record, resolve_ref
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int, row_text

FOUR_POINT_LIMIT = Decimal(40)


def roll_position(session: Session, roll_id: int) -> dict[str, object]:
    """Inspected, held, issued and free metres for one roll, set-based."""
    roll = get_record(session, entity("fabric-roll"), roll_id)
    rows = session.fetchall(
        "SELECT status, metres FROM reservations WHERE roll_id = ? AND status IN ('held','issued')",
        (roll_id,),
    )
    held = sum((row_decimal(r, "metres") for r in rows if r["status"] == "held"), Decimal(0))
    issued = sum((row_decimal(r, "metres") for r in rows if r["status"] == "issued"), Decimal(0))
    inspected = row_decimal(roll, "inspected_m")
    length = row_decimal(roll, "length_m")
    return {
        "roll": roll["code"],
        "status": roll["status"],
        "length_m": str(length),
        "inspected_m": str(inspected),
        "held_m": str(held),
        "issued_m": str(issued),
        "free_m": str(inspected - held - issued),
        "uninspected_m": str(length - inspected),
    }


def inspect_roll(
    session: Session,
    key: object,
    *,
    inspected_m: object,
    points: object,
    length_yards: object,
    width_inches: object,
    actor: str,
) -> dict[str, object]:
    """Record inspection; a failing four-point score rejects the roll."""
    values: Values = {
        "points": v.nonnegative_int(points, "points"),
        "length_yards": v.decimal_range(length_yards, "length_yards", "0", "100000"),
        "width_inches": v.decimal_range(width_inches, "width_inches", "0", "500"),
        "limit_points": FOUR_POINT_LIMIT,
    }
    score = four_point(values)
    metres = v.decimal_range(inspected_m, "inspected_m", "0", "100000")
    with session.transaction():
        roll = get_record(session, entity("fabric-roll"), key)
        if roll["status"] not in {"received", "inspected"}:
            raise refused(
                "bad_transition", f"fabric-roll in status {roll['status']} cannot be inspected"
            )
        if metres > row_decimal(roll, "length_m"):
            raise refused("inspected_exceeds_length", "inspected metres exceed roll length")
        new_status = "inspected" if score["verdict"] == "accept" else "rejected"
        session.update(
            "fabric_rolls",
            row_int(roll, "id"),
            {"inspected_m": str(metres), "points": int(values["points"]), "status": new_status},
            actor=actor,
            action="fabric-roll.inspect",
            expect={"status": row_text(roll, "status")},
        )
        result = get_record(session, entity("fabric-roll"), row_int(roll, "id"))
        result["four_point"] = score
        return result


def reserve_fabric(session: Session, raw: dict[str, object], *, actor: str) -> dict[str, object]:
    """Create a reservation only against inspected, uncommitted metres."""
    with session.transaction():
        # Resolve the roll first so the availability check and the insert
        # share one write transaction; create_record re-resolves cheaply.
        roll_id = resolve_ref(session, "fabric_rolls", raw.get("roll_id"), "roll_id")
        roll = get_record(session, entity("fabric-roll"), roll_id)
        if roll["status"] not in {"inspected", "reserved"}:
            raise refused(
                "roll_not_inspected",
                f"fabric-roll {roll['code']} is {roll['status']}; inspect it before reserving",
            )
        metres = v.decimal_range(raw.get("metres"), "metres", "0", "100000")
        position = roll_position(session, roll_id)
        free = row_decimal(position, "free_m")
        if metres > free:
            raise refused(
                "insufficient_fabric",
                f"requested {metres} m but only {free} m inspected and free",
                free_m=str(free),
            )
        raw = {**raw, "created_by": actor}
        reservation = create_record(session, entity("reservation"), raw, actor=actor, internal=True)
        if roll["status"] == "inspected":
            session.update(
                "fabric_rolls",
                roll_id,
                {"status": "reserved"},
                actor=actor,
                action="fabric-roll.reserve",
                expect={"status": "inspected"},
            )
        reservation["position"] = roll_position(session, roll_id)
        return reservation


def _sync_roll_status(session: Session, roll_id: int, *, actor: str, action: str) -> None:
    """Derive roll status from held/issued/free metres, one home for the rule."""
    position = roll_position(session, roll_id)
    roll = get_record(session, entity("fabric-roll"), roll_id)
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
        session.update(
            "fabric_rolls",
            roll_id,
            {"status": new_status},
            actor=actor,
            action=action,
            expect={"status": row_text(roll, "status")},
        )


def issue_reservation(session: Session, key: object, *, actor: str) -> dict[str, object]:
    """Issue a held reservation to cutting and update the roll status."""
    with session.transaction():
        reservation = get_record(session, entity("reservation"), key)
        if reservation["status"] != "held":
            raise refused(
                "bad_transition", f"reservation is {reservation['status']}, only held can issue"
            )
        session.update(
            "reservations",
            row_int(reservation, "id"),
            {"status": "issued"},
            actor=actor,
            action="reservation.issue",
            expect={"status": "held"},
        )
        roll_id = row_int(reservation, "roll_id")
        _sync_roll_status(session, roll_id, actor=actor, action="fabric-roll.issue")
        result = get_record(session, entity("reservation"), row_int(reservation, "id"))
        result["position"] = roll_position(session, roll_id)
        return result


def release_reservation(session: Session, key: object, *, actor: str) -> dict[str, object]:
    with session.transaction():
        reservation = get_record(session, entity("reservation"), key)
        if reservation["status"] != "held":
            raise refused(
                "bad_transition", f"reservation is {reservation['status']}, only held can release"
            )
        session.update(
            "reservations",
            row_int(reservation, "id"),
            {"status": "released"},
            actor=actor,
            action="reservation.release",
            expect={"status": "held"},
        )
        roll_id = row_int(reservation, "roll_id")
        _sync_roll_status(session, roll_id, actor=actor, action="fabric-roll.release")
        result = get_record(session, entity("reservation"), row_int(reservation, "id"))
        result["position"] = roll_position(session, roll_id)
        return result


def expire_reservation(session: Session, key: object, *, actor: str) -> dict[str, object]:
    """Expire a held reservation and return the roll to inspected atomically."""
    with session.transaction():
        reservation = get_record(session, entity("reservation"), key)
        if reservation["status"] != "held":
            raise refused(
                "bad_transition", f"reservation is {reservation['status']}, only held can expire"
            )
        session.update(
            "reservations",
            row_int(reservation, "id"),
            {"status": "expired"},
            actor=actor,
            action="reservation.expire",
            expect={"status": "held"},
        )
        roll_id = row_int(reservation, "roll_id")
        _sync_roll_status(session, roll_id, actor=actor, action="fabric-roll.expire")
        result = get_record(session, entity("reservation"), row_int(reservation, "id"))
        result["position"] = roll_position(session, roll_id)
        return result
