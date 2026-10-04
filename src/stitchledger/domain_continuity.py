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
Disruption simulation and recovery allocation live in
``domain_continuity_recovery``; this module is the board surface.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.domain_continuity_recovery import EXACT_ROLL_LIMIT, choose_rolls
from stitchledger.domain_continuity_recovery import disruption_scenario as _disruption_scenario
from stitchledger.render import BoardResult, Payload
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, row_decimal

__all__ = [
    "EXACT_ROLL_LIMIT",
    "choose_rolls",
    "relaxation_board",
    "reservation_continuity_board",
    "roll_end_plan",
]


@dataclass
class _OrderLots:
    po: str
    lots: list[Payload] = field(default_factory=list)
    held_m: Decimal = Decimal(0)
    rolls: int = 0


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


def reservation_continuity_board(
    session: Session,
    *,
    min_dominant_bp: int = 9000,
    lose_roll: str = "",
    lose_supplier: str = "",
    delay_days: int = 0,
    as_of: date | None = None,
) -> BoardResult:
    """Held reservations per order: does one shade lot dominate?

    Panels cut from two lots of the same colour read as two garments
    under shop light. An order whose largest lot is under the stated
    share (90% by default) is flagged before cutting, while the
    reservation can still be moved. The disruption arguments
    (``lose_roll`` / ``lose_supplier`` / ``delay_days`` at ``as_of``)
    add a ``scenario`` block recomputing cover without those rolls
    and stating the cheapest recovery; with none stated the answer
    is exactly the baseline board. An unrecovered scenario shortfall
    answers ``cover_lost`` instead of the baseline verdict.
    """
    threshold = v.bp_range(min_dominant_bp, "min_dominant_bp")
    # Validate the scenario arguments before any query, so a refused
    # simulation is never mistaken for a computed answer.
    lost_roll = v.require_code(lose_roll, "lose_roll") if lose_roll else ""
    lost_supplier = v.optional_text(lose_supplier, "lose_supplier")
    delay = v.int_range(delay_days, "delay_days", 0, 365)
    reservation_continuity_rows = session.fetchall(
        declared_sql(
            "SELECT po.code AS po, fr.shade_lot,"
            " dec_sum(r.metres) AS metres, COUNT(DISTINCT fr.id) AS rolls"
            " FROM reservations r",
            rt.RESERVATION_ORDER_JOIN,
            " JOIN fabric_rolls fr ON fr.id = r.roll_id",
            rt.HELD_RESERVATION_WHERE,
            " GROUP BY po.id, fr.shade_lot ORDER BY po.code, metres DESC",
        ),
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
    payload: Payload = {
        "min_dominant_bp": threshold,
        "orders": len(reservation_continuity_entries),
        "multi_lot_orders": multi_lot,
        "rows": reservation_continuity_entries,
    }
    if lost_roll or lost_supplier or delay:
        scenario, residual = _disruption_scenario(
            session,
            baseline_verdict=reservation_continuity_verdict,
            lose_roll=lost_roll,
            lose_supplier=lost_supplier,
            delay_days=delay,
            as_of=as_of or date.today(),
        )
        payload["scenario"] = scenario
        if residual > 0:
            reservation_continuity_verdict = "cover_lost"
    return reservation_continuity_verdict, payload


relaxation_board = board_row(
    "relaxation_board",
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
    board_params="relaxation_days:int=2:0..30",
    derive="window=relaxation_days",
    doc="""Received rolls still inside their relaxation window before cutting.

    Knit rolls are unrolled and left to settle; cutting inside the
    window bakes growth into the panel. Rolls with no received date
    are counted separately -- unknown age is not ready age.
    """,
)
