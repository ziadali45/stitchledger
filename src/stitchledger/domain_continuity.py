"""Fabric continuity: roll-end optimisation, reservation shade spread,
and relaxation readiness.

Shade allocation answers "which lot can cover this lay". This module
answers the sharper questions cutting actually asks next: which exact
rolls in that lot leave the smallest remnant when the lay is taken
whole-roll (an exact subset search, compared against the largest-first
greedy a storekeeper would do by eye); whether held reservations for
one order already straddle shade lots, which is where panel shade
variation is born; and which received rolls are still relaxing, since
knit fabric cut before it settles grows back on the table.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from stitchledger import domain_dispatch as dd
from stitchledger import validate as v
from stitchledger.boards import board
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_decimal

EXACT_ROLL_LIMIT = 24


@dataclass
class _OrderLots:
    po: str
    lots: list[Payload] = field(default_factory=list)
    held_m: Decimal = Decimal(0)
    rolls: int = 0


def choose_rolls(
    candidates: list[tuple[str, Decimal]], required: Decimal
) -> tuple[list[tuple[str, Decimal]], str]:
    """Subset of rolls covering ``required`` with least leftover metres.

    Exact branch-and-bound up to ``EXACT_ROLL_LIMIT`` rolls; beyond
    that, largest-first greedy, and the method is stated either way so
    a greedy answer is never dressed as an optimum. Ties break to
    fewer rolls, then roll code order, so plans are reproducible.
    Returns the chosen rolls and the method; an uncoverable
    requirement returns every candidate.
    """
    ordered = sorted(candidates, key=lambda item: (-item[1], item[0]))
    choose_rolls_total = sum((metres for _, metres in ordered), Decimal(0))
    if choose_rolls_total < required:
        return ordered, "all_available"
    if len(ordered) > EXACT_ROLL_LIMIT:
        chosen: list[tuple[str, Decimal]] = []
        covered = Decimal(0)
        for roll in ordered:
            if covered >= required:
                break
            chosen.append(roll)
            covered += roll[1]
        return chosen, "greedy_largest_first"

    suffix = [Decimal(0)] * (len(ordered) + 1)
    for index in range(len(ordered) - 1, -1, -1):
        suffix[index] = suffix[index + 1] + ordered[index][1]

    best: list[tuple[str, Decimal]] = []
    best_key: tuple[Decimal, int, tuple[str, ...]] | None = None

    def search(index: int, chosen: list[tuple[str, Decimal]], covered: Decimal) -> None:
        nonlocal best, best_key
        if covered >= required:
            key = (covered - required, len(chosen), tuple(code for code, _ in chosen))
            if best_key is None or key < best_key:
                best, best_key = list(chosen), key
            return
        if index >= len(ordered) or covered + suffix[index] < required:
            return
        if best_key is not None and covered - required >= best_key[0]:
            return
        chosen.append(ordered[index])
        search(index + 1, chosen, covered + ordered[index][1])
        chosen.pop()
        search(index + 1, chosen, covered)

    search(0, [], Decimal(0))
    return best, "exact_subset"


def _greedy_leftover(candidates: list[tuple[str, Decimal]], required: Decimal) -> Decimal:
    covered = Decimal(0)
    for _, metres in sorted(candidates, key=lambda item: (-item[1], item[0])):
        if covered >= required:
            break
        covered += metres
    return covered - required


def roll_end_plan(
    session: Session, *, fabric_code: str, colour: str, shade_lot: str, required_m: str
) -> BoardResult:
    """Whole rolls from one shade lot covering a lay, least remnant left."""
    # decimal_range with a zero floor refuses zero itself (exit 2):
    # a lay of no metres is unusable input, not a shortfall answer.
    required = v.decimal_range(required_m, "required_m", "0", "1000000")
    roll_end_rows = session.fetchall(
        "SELECT fr.code,"
        " dec_sub(fr.inspected_m, COALESCE(dec_sum(CASE WHEN r.status IN ('held','issued')"
        "   THEN r.metres ELSE '0' END), '0')) AS free_m"
        " FROM fabric_rolls fr LEFT JOIN reservations r ON r.roll_id = fr.id"
        " WHERE fr.fabric_code = ? AND fr.colour = ? AND fr.shade_lot = ?"
        "   AND fr.status IN ('inspected', 'reserved')"
        " GROUP BY fr.id ORDER BY fr.code",
        (fabric_code, colour, shade_lot),
    )
    candidates = [
        (str(row["code"]), row_decimal(row, "free_m"))
        for row in roll_end_rows
        if row_decimal(row, "free_m") > 0
    ]
    chosen, method = choose_rolls(candidates, required)
    selected = sum((metres for _, metres in chosen), Decimal(0))
    leftover = selected - required
    greedy = _greedy_leftover(candidates, required) if candidates else Decimal(0)
    covered = selected >= required
    return ("covered" if covered else "shortfall"), {
        "fabric_code": fabric_code,
        "colour": colour,
        "shade_lot": shade_lot,
        "required_m": str(required),
        "candidate_rolls": len(candidates),
        "free_m": str(sum((m for _, m in candidates), Decimal(0))),
        "method": method,
        "rolls": [{"roll": code, "free_m": str(metres)} for code, metres in chosen],
        "selected_m": str(selected),
        "leftover_m": str(leftover) if covered else "0",
        "shortfall_m": str(required - selected) if not covered else "0",
        "greedy_leftover_m": str(greedy) if covered else "0",
        "saving_vs_greedy_m": str(greedy - leftover) if covered else "0",
    }


def reservation_continuity_board(session: Session, *, min_dominant_bp: int = 9000) -> BoardResult:
    """Held reservations per order: does one shade lot dominate?

    Panels cut from two lots of the same colour read as two garments
    under shop light. An order whose largest lot is under the stated
    share (90% by default) is flagged before cutting, while the
    reservation can still be moved.
    """
    threshold = v.bp_range(min_dominant_bp, "min_dominant_bp")
    reservation_continuity_rows = session.fetchall(
        "SELECT po.code AS po, fr.shade_lot,"  # noqa: S608
        " dec_sum(r.metres) AS metres, COUNT(DISTINCT fr.id) AS rolls"
        " FROM reservations r"
        " JOIN purchase_orders po ON po.id = r.po_id"
        " JOIN fabric_rolls fr ON fr.id = r.roll_id" + dd.HELD_RESERVATION_WHERE +
        " GROUP BY po.id, fr.shade_lot ORDER BY po.code, metres DESC",
        (),
    )
    reservation_continuity_orders: dict[str, _OrderLots] = {}
    for row in reservation_continuity_rows:
        order = reservation_continuity_orders.setdefault(str(row["po"]), _OrderLots(str(row["po"])))
        metres = row_decimal(row, "metres")
        order.lots.append(
            {"shade_lot": row["shade_lot"], "metres": str(metres), "rolls": row["rolls"]}
        )
        order.held_m += metres
        order.rolls += int(str(row["rolls"]))
    reservation_continuity_entries: list[Payload] = []
    multi_lot = 0
    for order in reservation_continuity_orders.values():
        reservation_continuity_lots = order.lots
        held = order.held_m
        dominant = (
            Decimal(str(reservation_continuity_lots[0]["metres"]))
            if reservation_continuity_lots
            else Decimal(0)
        )
        dominant_pct = v.quantize(dominant * 100 / held) if held else Decimal(0)
        flagged = dominant_pct * 100 < threshold
        multi_lot += 1 if flagged else 0
        reservation_continuity_entries.append(
            {
                "po": order.po,
                "shade_lots": len(reservation_continuity_lots),
                "rolls": order.rolls,
                "held_m": str(held),
                "dominant_lot": reservation_continuity_lots[0]["shade_lot"]
                if reservation_continuity_lots
                else None,
                "dominant_share_pct": str(dominant_pct),
                "multi_lot": flagged,
                "lots": reservation_continuity_lots,
            }
        )
    reservation_continuity_entries.sort(
        key=lambda item: (Decimal(str(item["dominant_share_pct"])), str(item["po"]))
    )
    if multi_lot:
        reservation_continuity_verdict = "multi_lot_present"
    elif reservation_continuity_entries:
        reservation_continuity_verdict = "single_lot_dominant"
    else:
        reservation_continuity_verdict = "no_reservations"
    return reservation_continuity_verdict, {
        "min_dominant_bp": threshold,
        "orders": len(reservation_continuity_entries),
        "multi_lot_orders": multi_lot,
        "rows": reservation_continuity_entries,
    }


@board(
    "SELECT code, fabric_code, colour, shade_lot, length_m,"
    " received_date, status FROM fabric_rolls"
    " WHERE status IN ('received', 'inspected', 'reserved')"
    " ORDER BY received_date, code",
    "code; fabric_code; colour; shade_lot; length_m; received_date; status;"
    " age_days=days_since(received_date) if received_date else None;"
    " _state='undated' if age_days is None"
    "   else 'ready' if age_days >= window else 'relaxing'",
    "'relaxing_present'"
    " if sum(1 for item in intermediates if item['_state'] == 'relaxing')"
    " else 'ready'"
    "   if sum(1 for item in intermediates if item['_state'] == 'ready')"
    " else 'no_stock'",
    "relaxation_days=window;"
    " ready_rolls=int(sum(1 for item in intermediates"
    "   if item['_state'] == 'ready'));"
    " ready_m=str(dec(sum(dec(entry['length_m'])"
    "   for entry, item in zip(entries, intermediates)"
    "   if item['_state'] == 'ready')));"
    " relaxing_rolls=int(sum(1 for item in intermediates"
    "   if item['_state'] == 'relaxing'));"
    " relaxing_m=str(dec(sum(dec(entry['length_m'])"
    "   for entry, item in zip(entries, intermediates)"
    "   if item['_state'] == 'relaxing')));"
    " undated_rolls=int(sum(1 for item in intermediates"
    "   if item['_state'] == 'undated'))",
    keep="age_days is None or age_days < window",
    sort_by="(age_days is None, received_date, code)",
)
def relaxation_board(
    session: Session, *, as_of: date, relaxation_days: int = 2
) -> dict[str, int]:
    """Received rolls still inside their relaxation window before cutting.

    Knit rolls are unrolled and left to settle; cutting inside the
    window bakes growth into the panel. Rolls with no received date
    are counted separately -- unknown age is not ready age.
    """
    return {"window": v.require_range(relaxation_days, "relaxation_days", 0, 30)}
