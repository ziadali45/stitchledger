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

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.errors import fail
from stitchledger.render import BoardResult, Payload
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Row, Session, row_decimal, row_text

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
    candidates = [ (str(row["code"]), row_decimal(row, "free_m"))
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


@dataclass(frozen=True)
class _Piece:
    """One whole recovery piece: a remnant or a roll's free balance."""

    kind: str
    code: str
    metres: Decimal


# A recovery group is one fabric/colour/shade-lot identity: recovery
# never mixes shade lots, because shade continuity is the point of
# this board. A residual shortfall may still be coverable by mixing
# lots or re-dyeing; the scenario does not search those, and says so.
_Group = tuple[str, str, str]


@dataclass
class _OrderShort:
    ship_date: str
    held_m: Decimal = Decimal(0)
    short: dict[_Group, Decimal] = field(default_factory=dict)


def _group(row: Row) -> _Group:
    return (row_text(row, "fabric_code"), row_text(row, "colour"), row_text(row, "shade_lot"))


def _metres_text(metres: Decimal) -> str:
    """Exact metres without scale noise: 90.250 -> '90.25', 0.00 -> '0'."""
    return "0" if metres == 0 else format(metres.normalize(), "f")


def _disruption_scenario(
    session: Session,
    *,
    baseline_verdict: str,
    lose_roll: str,
    lose_supplier: str,
    delay_days: int,
    as_of: date,
) -> tuple[Payload, Decimal]:
    """Recompute held cover with some rolls unavailable; writes nothing.

    Open demand is the board's own basis -- held reservations -- so
    baseline and scenario describe the same orders. A roll is
    unavailable when it is the named ``lose_roll``, belongs to
    ``lose_supplier``, or was received fewer than ``delay_days``
    before ``as_of`` (still settling, or an inbound slip; undated
    rolls carry no receipt to slip and are not delayed). Held metres
    on unavailable rolls are the shortfall, grouped by fabric,
    colour and shade lot. Recovery pieces -- available remnants and
    free metres on surviving inspected/reserved rolls of the same
    group -- are taken whole, as in roll-end planning, and chosen by
    the same subset search: least leftover metres is the cost,
    because no roll or remnant price is stored to price it in money.
    Orders are served in ship-date order and each piece is consumed
    once, so two orders are never promised the same cloth. Three
    batched queries cover every order; nothing is written or audited.
    """
    roll_rows = session.fetchall(
        "SELECT fr.code, fr.fabric_code, fr.colour, fr.shade_lot, fr.supplier,"
        " fr.received_date, fr.status,"
        " dec_sub(fr.inspected_m, COALESCE(dec_sum(CASE WHEN r.status IN ('held','issued')"
        "   THEN r.metres ELSE '0' END), '0')) AS free_m"
        " FROM fabric_rolls fr LEFT JOIN reservations r ON r.roll_id = fr.id"
        " GROUP BY fr.id ORDER BY fr.code",
        (),
    )
    if lose_roll and lose_roll not in {row_text(row, "code") for row in roll_rows}:
        fail("unknown_roll", f"lose_roll {lose_roll!r} is not a fabric roll", roll=lose_roll)
    if lose_supplier and lose_supplier not in {row_text(row, "supplier") for row in roll_rows}:
        fail(
            "unknown_supplier",
            f"lose_supplier {lose_supplier!r} supplies no fabric roll",
            supplier=lose_supplier,
        )
    unavailable: dict[str, list[str]] = {}
    pool: dict[_Group, dict[str, _Piece]] = {}
    for row in roll_rows:
        code = row_text(row, "code")
        reasons = []
        if code == lose_roll:
            reasons.append("lost_roll")
        if lose_supplier and row_text(row, "supplier") == lose_supplier:
            reasons.append("lost_supplier")
        received = row_text(row, "received_date")
        if delay_days and received:
            age_days = (as_of - v.parse_date(received, "received_date")).days
            if age_days < delay_days:
                reasons.append("delayed")
        if reasons:
            unavailable[code] = reasons
            continue
        free_m = row_decimal(row, "free_m")
        if row_text(row, "status") in ("inspected", "reserved") and free_m > 0:
            piece = _Piece("substitute_roll", code, free_m)
            group = _group(row)
            pool.setdefault(group, {})[f"{piece.kind}:{piece.code}"] = piece
    remnant_rows = session.fetchall(
        "SELECT rem.code, rem.metres, fr.fabric_code, fr.code AS source_roll,"
        " COALESCE(NULLIF(rem.colour, ''), fr.colour) AS colour,"
        " COALESCE(NULLIF(rem.shade_lot, ''), fr.shade_lot) AS shade_lot"
        " FROM remnants rem JOIN fabric_rolls fr ON fr.id = rem.roll_id"
        " WHERE rem.status = 'available' ORDER BY rem.code",
        (),
    )
    for row in remnant_rows:
        # A remnant cut from an unavailable roll is lost with it.
        if row_text(row, "source_roll") in unavailable:
            continue
        metres = row_decimal(row, "metres")
        if metres > 0:
            piece = _Piece("remnant", row_text(row, "code"), metres)
            group = _group(row)
            pool.setdefault(group, {})[f"{piece.kind}:{piece.code}"] = piece
    held_rows = session.fetchall(
        declared_sql(
            "SELECT po.code AS po, po.ship_date, fr.code AS roll, fr.fabric_code,"
            " fr.colour, fr.shade_lot, r.metres FROM reservations r",
            rt.RESERVATION_ORDER_JOIN,
            " JOIN fabric_rolls fr ON fr.id = r.roll_id",
            rt.HELD_RESERVATION_WHERE,
            " ORDER BY po.ship_date, po.code, fr.code",
        ),
        (),
    )
    orders: dict[str, _OrderShort] = {}
    for row in held_rows:
        order = orders.setdefault(row_text(row, "po"), _OrderShort(row_text(row, "ship_date")))
        metres = row_decimal(row, "metres")
        order.held_m += metres
        if row_text(row, "roll") in unavailable:
            group = _group(row)
            order.short[group] = order.short.get(group, Decimal(0)) + metres
    rows: list[Payload] = []
    lost_total = recovered_total = residual_total = Decimal(0)
    fully_recovered = 0
    losing = sorted(
        ((po, order) for po, order in orders.items() if order.short),
        key=lambda item: (item[1].ship_date, item[0]),
    )
    for po, order in losing:
        groups: list[Payload] = []
        order_lost = order_recovered = order_residual = Decimal(0)
        for group in sorted(order.short):
            needed = order.short[group]
            pieces = pool.get(group, {})
            chosen, method = choose_rolls(
                [(key, piece.metres) for key, piece in pieces.items()], needed
            )
            selected = sum((metres for _, metres in chosen), Decimal(0))
            recovered = min(selected, needed)
            residual = needed - recovered
            chosen_pieces = [pieces.pop(key) for key, _ in chosen]
            groups.append(
                {
                    "fabric_code": group[0],
                    "colour": group[1],
                    "shade_lot": group[2],
                    "short_m": _metres_text(needed),
                    "recovery_method": method,
                    "recovery_pieces": [
                        {
                            "kind": piece.kind,
                            "code": piece.code,
                            "metres": _metres_text(piece.metres),
                        }
                        for piece in chosen_pieces
                    ],
                    "recovered_m": _metres_text(recovered),
                    "leftover_m": _metres_text(selected - needed) if residual == 0 else "0",
                    "residual_short_m": _metres_text(residual),
                }
            )
            order_lost += needed
            order_recovered += recovered
            order_residual += residual
        fully_recovered += 1 if order_residual == 0 else 0
        lost_total += order_lost
        recovered_total += order_recovered
        residual_total += order_residual
        rows.append(
            {
                "po": po,
                "ship_date": order.ship_date,
                "baseline_held_m": _metres_text(order.held_m),
                "lost_m": _metres_text(order_lost),
                "recovered_m": _metres_text(order_recovered),
                "residual_short_m": _metres_text(order_residual),
                "groups": groups,
            }
        )
    if residual_total > 0:
        scenario_verdict = "cover_lost"
    elif lost_total > 0:
        scenario_verdict = "cover_recovered"
    else:
        scenario_verdict = "cover_intact"
    payload: Payload = {
        "lose_roll": lose_roll or None,
        "lose_supplier": lose_supplier or None,
        "delay_days": delay_days,
        "as_of": as_of.isoformat(),
        "baseline_verdict": baseline_verdict,
        "scenario_verdict": scenario_verdict,
        # Only an unrecovered shortfall overrides the board verdict;
        # a recovered or intact scenario keeps the baseline answer.
        "verdict_changed": residual_total > 0 and baseline_verdict != "cover_lost",
        "disrupted_rolls": [
            {"roll": code, "reasons": unavailable[code]} for code in sorted(unavailable)
        ],
        "orders_checked": len(orders),
        "orders_losing_cover": len(rows),
        "fully_recovered_orders": fully_recovered,
        "lost_m": _metres_text(lost_total),
        "recovered_m": _metres_text(recovered_total),
        "residual_short_m": _metres_text(residual_total),
        "rows": rows,
        "assumptions": (
            "Held reservations are the open demand. Unavailable rolls are the named"
            " roll, the named supplier's rolls, and rolls received fewer than"
            " delay_days before as_of (undated rolls are not delayed). Recovery"
            " pieces are taken whole from available remnants and free metres on"
            " surviving rolls of the same fabric, colour and shade lot only --"
            " never mixed lots -- chosen for least leftover metres, the cost"
            " proxy because no piece price is stored. Orders are served in"
            " ship-date order and each piece is promised once. Simulation only:"
            " nothing is written or audited."
        ),
    }
    return payload, residual_total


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
    delay = v.require_range(v.parse_int(delay_days, "delay_days"), "delay_days", 0, 365)
    reservation_continuity_rows = session.fetchall(
        declared_sql("SELECT po.code AS po, fr.shade_lot,"
        " dec_sum(r.metres) AS metres, COUNT(DISTINCT fr.id) AS rolls"
        " FROM reservations r", rt.RESERVATION_ORDER_JOIN,
        " JOIN fabric_rolls fr ON fr.id = r.roll_id", rt.HELD_RESERVATION_WHERE,
        " GROUP BY po.id, fr.shade_lot ORDER BY po.code, metres DESC"),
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
