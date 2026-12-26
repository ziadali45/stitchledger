"""Reservation expiry board: held fabric ageing against ship dates.

Reservation continuity proves held metres cover orders; expiry
risk names held metres whose order ships soon or whose hold is
old enough to be fiction. Fabric held for a shipped or distant
order is fabric another order cannot cut.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from stitchledger import domain_analysis_common as analysis
from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.render import Payload, board_payload
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, row_text

reservation_expiry_board = board_row(
    "reservation_expiry_board",
    declared_sql(
        "SELECT po.code AS po, po.ship_date, COUNT(*) AS reservations,"
        " dec_round(dec_sum(r.metres), 1) AS held_m,"
        " MAX(CAST(julianday(?) - julianday(date(r.created_at)) AS INTEGER)) AS oldest_hold_days,"
        " CAST(julianday(po.ship_date) - julianday(?) AS INTEGER) AS days_to_ship"
        " FROM reservations r JOIN purchase_orders po ON po.id = r.po_id",
        rt.HELD_RESERVATION_WHERE,
        " GROUP BY po.code, po.ship_date ORDER BY days_to_ship, po",
    ),
    "po=po;ship_date=ship_date;reservations=reservations;"
    "held_m=q(dec(held_m), '0.001');oldest_hold_days=oldest_hold_days;"
    "days_to_ship=days_to_ship;"
    "state='at_risk' if oldest_hold_days > 30 or days_to_ship <= 7 else 'held'",
    "'holds_at_risk' if n_state('at_risk') else 'holds_current'",
    "orders=len(entries);at_risk_orders=n_state('at_risk');held_m=q(total('held_m'), '0.001')",
    doc="""Held reservations by order with hold age and days to ship.

    Only held reservations tie fabric up; issued metres are gone
    and released metres are free. A hold older than thirty days
    or shipping within a week is named at risk.
    """,
)


_RELEASE_DEFAULTS: dict[str, object] = {
    "target_free_m": "0",
    "min_hold_days": 30,
    "protect_ship_within_days": 7,
    "value_cents_per_metre": 0,
}


@dataclass(slots=True, kw_only=True)
class _ReleaseHold:
    """One held reservation judged for release, exact metres."""

    reservation: str
    order_label: str
    ship_day: date
    roll_code: str
    fabric_code: str
    colour: str
    shade: str
    held_metres: Decimal
    hold_age_days: int
    days_to_ship: int
    status: str = "candidate"
    release_rank: int | None = None


def _release_status_order(hold: _ReleaseHold) -> int:
    """Selected holds first, then the reasons the rest stay held."""
    return {"selected": 0, "not_needed": 1, "too_young": 2, "protected": 3}[hold.status]


def reservation_release_plan(
    session: Session,
    *,
    as_of: date,
    target_free_m: str = "0",
    min_hold_days: int = 30,
    protect_ship_within_days: int = 7,
    value_cents_per_metre: int = 0,
) -> Payload:
    """Which held reservations to release to free a stated metreage.

    The expiry board names holds at risk by order; release-plan
    mode names the individual holds whose release frees fabric
    with the least shipment risk. A hold is ``protected`` when its
    order ships within the stated protection window (an overdue
    ship date is protected too: that order needs its fabric most,
    or a decision this board cannot make). A hold younger than the
    stated minimum age is ``too_young`` -- a fresh hold is a plan,
    not yet fiction. Every other held reservation is a candidate,
    ranked oldest first, then furthest from shipping, then most
    metres, then code, so the ranking is exact and repeatable.

    With a stated ``target_free_m`` the greedy selection takes
    candidates in rank order until the target is met; the hold
    that crosses the target is taken whole, because a reservation
    releases whole or not at all, and the overshoot is stated.
    Candidates past the target are ``not_needed``. With no target
    stated, every candidate is selected: the question is then
    simply what is releasable. Freed value is exact metres at the
    stated cents per metre, rounded half-up once. A hold dated
    after ``as_of`` refuses: its age would be negative fiction.
    The plan proposes only; no reservation changes status and
    nothing is written.
    """
    release_target = v.decimal_range(
        target_free_m, "target_free_m", "0", "1000000000", allow_zero=True
    )
    release_min_age = v.int_range(min_hold_days, "min_hold_days", 0, 3650)
    release_protect = v.int_range(protect_ship_within_days, "protect_ship_within_days", 0, 365)
    release_value_rate = v.int_range(value_cents_per_metre, "value_cents_per_metre", 0, 10_000_000)
    release_rows = session.fetchall(
        "SELECT r.code AS release_reservation, r.metres AS release_metres,"
        " r.created_at AS release_created, po.code AS release_po,"
        " po.ship_date AS release_ship_date, po.status AS release_po_status,"
        " f.code AS release_roll, f.fabric_code AS release_fabric,"
        " f.colour AS release_colour, f.shade_lot AS release_shade,"
        " f.length_m AS release_roll_length"
        " FROM reservations r JOIN purchase_orders po ON po.id = r.po_id"
        " JOIN fabric_rolls f ON f.id = r.roll_id WHERE r.status = 'held'"
        " ORDER BY po.ship_date, r.code"
    )
    release_holds: list[_ReleaseHold] = []
    for release_row in release_rows:
        release_created_day = v.parse_date(
            row_text(release_row, "release_created")[:10], "created_at"
        )
        release_age = (as_of - release_created_day).days
        if release_age < 0:
            analysis.refuse_bad_requirement(
                f"reservation"
                f" {row_text(release_row, 'release_reservation')!r} is dated after as_of",
                reservation=row_text(release_row, "release_reservation"),
            )
        release_ship_day = v.parse_date(row_text(release_row, "release_ship_date"), "ship_date")
        release_holds.append(
            _ReleaseHold(
                reservation=row_text(release_row, "release_reservation"),
                order_label=row_text(release_row, "release_po"),
                ship_day=release_ship_day,
                roll_code=row_text(release_row, "release_roll"),
                fabric_code=row_text(release_row, "release_fabric"),
                colour=row_text(release_row, "release_colour"),
                shade=row_text(release_row, "release_shade"),
                held_metres=v.parse_decimal(row_text(release_row, "release_metres"), "metres"),
                hold_age_days=release_age,
                days_to_ship=(release_ship_day - as_of).days,
            )
        )
    for judged_hold in release_holds:
        if judged_hold.days_to_ship <= release_protect:
            judged_hold.status = "protected"
        elif judged_hold.hold_age_days < release_min_age:
            judged_hold.status = "too_young"
    release_candidates = [
        candidate_hold for candidate_hold in release_holds if candidate_hold.status == "candidate"
    ]
    release_candidates.sort(
        key=lambda candidate_hold: (
            -candidate_hold.hold_age_days,
            -candidate_hold.days_to_ship,
            -candidate_hold.held_metres,
            candidate_hold.reservation,
        )
    )
    release_freed = Decimal(0)
    for candidate_rank, ranked_hold in enumerate(release_candidates, start=1):
        ranked_hold.release_rank = candidate_rank
        if release_target and release_freed >= release_target:
            ranked_hold.status = "not_needed"
        else:
            ranked_hold.status = "selected"
            release_freed += ranked_hold.held_metres
    release_entries: list[Payload] = []
    for emitted_hold in sorted(
        release_holds,
        key=lambda emitted: (
            _release_status_order(emitted),
            emitted.release_rank or 0,
            emitted.ship_day,
            emitted.reservation,
        ),
    ):
        release_entries.append(
            {
                "reservation": emitted_hold.reservation,
                "po": emitted_hold.order_label,
                "ship_date": emitted_hold.ship_day.isoformat(),
                "roll": emitted_hold.roll_code,
                "fabric_code": emitted_hold.fabric_code,
                "colour": emitted_hold.colour,
                "shade_lot": emitted_hold.shade,
                "metres": analysis.decimal_text(emitted_hold.held_metres, "0.001"),
                "hold_age_days": emitted_hold.hold_age_days,
                "days_to_ship": emitted_hold.days_to_ship,
                "release_rank": emitted_hold.release_rank,
                "status": emitted_hold.status,
            }
        )
    release_by_fabric: list[Payload] = []
    for fabric_label, fabric_holds in sorted(
        analysis.grouped(release_holds, lambda grouped: grouped.fabric_code).items()
    ):
        release_by_fabric.append(
            {
                "fabric_code": fabric_label,
                "reservations": len(fabric_holds),
                "held_m": analysis.decimal_text(
                    sum((fabric_hold.held_metres for fabric_hold in fabric_holds), Decimal(0)),
                    "0.001",
                ),
                "selected_m": analysis.decimal_text(
                    sum(
                        (
                            fabric_hold.held_metres
                            for fabric_hold in fabric_holds
                            if fabric_hold.status == "selected"
                        ),
                        Decimal(0),
                    ),
                    "0.001",
                ),
                "selected_reservations": sum(
                    1 for fabric_hold in fabric_holds if fabric_hold.status == "selected"
                ),
            }
        )

    def release_metres_where(status_name: str) -> Decimal:
        return sum(
            (
                status_hold.held_metres
                for status_hold in release_holds
                if status_hold.status == status_name
            ),
            Decimal(0),
        )

    release_held_total = sum(
        (held_total_hold.held_metres for held_total_hold in release_holds), Decimal(0)
    )
    release_candidate_total = release_freed + release_metres_where("not_needed")
    release_shortfall = max(release_target - release_freed, Decimal(0))
    release_overshoot = (
        max(release_freed - release_target, Decimal(0)) if release_target else Decimal(0)
    )
    release_verdict = analysis.verdict_of(
        (not release_holds, "release_nothing_held"),
        (bool(release_target) and release_freed >= release_target, "release_target_met"),
        (bool(release_target), "release_shortfall"),
        (release_freed > 0, "release_candidates_found"),
        default="release_no_candidates",
    )
    return board_payload(
        as_of,
        release_entries,
        release_verdict,
        mode="release_plan",
        target_free_m=analysis.decimal_text(release_target, "0.001"),
        min_hold_days=release_min_age,
        protect_ship_within_days=release_protect,
        value_cents_per_metre=release_value_rate,
        reservations=len(release_entries),
        held_m=analysis.decimal_text(release_held_total, "0.001"),
        candidate_m=analysis.decimal_text(release_candidate_total, "0.001"),
        freed_m=analysis.decimal_text(release_freed, "0.001"),
        remaining_held_m=analysis.decimal_text(release_held_total - release_freed, "0.001"),
        shortfall_m=analysis.decimal_text(release_shortfall, "0.001"),
        overshoot_m=analysis.decimal_text(release_overshoot, "0.001"),
        protected_m=analysis.decimal_text(release_metres_where("protected"), "0.001"),
        too_young_m=analysis.decimal_text(release_metres_where("too_young"), "0.001"),
        selected_reservations=[
            selected_hold.reservation
            for selected_hold in release_candidates
            if selected_hold.status == "selected"
        ],
        value_freed_cents=analysis.cents(release_freed * release_value_rate),
        by_fabric=release_by_fabric,
    )


def reservation_expiry_or_release(
    session: Session,
    *,
    as_of: date,
    mode: str = "expiry",
    value_cents_per_metre: int = 0,
    target_free_m: str = "0",
    min_hold_days: int = 30,
    protect_ship_within_days: int = 7,
) -> Payload:
    """Reservation expiry by order, or release plan in release_plan mode.

    The default mode is the expiry board unchanged; stating a
    release-only parameter there refuses rather than silently
    ignoring it. Release-plan mode proposes only and writes
    nothing, so no audit row is owed beyond the leaf's own read.
    """
    release_stated: dict[str, object] = {
        "target_free_m": target_free_m,
        "min_hold_days": min_hold_days,
        "protect_ship_within_days": protect_ship_within_days,
        "value_cents_per_metre": value_cents_per_metre,
    }
    return analysis.mode_result(
        mode,
        default="expiry",
        other="release_plan",
        stated=release_stated,
        defaults=_RELEASE_DEFAULTS,
        run_default=lambda: reservation_expiry_board(session, as_of=as_of),
        run_other=lambda: reservation_release_plan(session, as_of=as_of, **release_stated),
    )  # type: ignore[arg-type]


__all__ = ["reservation_expiry_board", "reservation_expiry_or_release", "reservation_release_plan"]
