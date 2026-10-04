"""Recovery allocation and disruption simulation for reservation cover.

Whole pieces -- available remnants and free metres on surviving rolls
of the same fabric, colour and shade lot -- are promised to orders
whose held cover a disruption removed, in ship-date priority:
recovered metres are maximised lexicographically in that order, so an
earlier order never gives up cover for a later one, and only then is
total stranded leftover minimised jointly across orders, which a
per-order choice cannot see. A sweep replays losing each held
supplier alone, pricing concentration in exact metres before failure.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import NamedTuple

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.errors import fail
from stitchledger.render import Payload
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Row, Session, row_decimal, row_text

EXACT_ROLL_LIMIT = 24
JOINT_PIECE_LIMIT = 18
JOINT_DEMAND_LIMIT = 6
JOINT_NODE_LIMIT = 120_000
# A recovery group is one fabric/colour/shade-lot identity: recovery
# never mixes shade lots. A residual may still be coverable by mixing
# lots or re-dyeing; the scenario does not search those, and says so.
_Group = tuple[str, str, str]
_AllocationKey = tuple[tuple[Decimal, ...], Decimal, int, tuple[tuple[str, ...], ...]]


def choose_rolls(
    candidates: list[tuple[str, Decimal]], required: Decimal
) -> tuple[list[tuple[str, Decimal]], str]:
    """Subset of rolls covering ``required`` with least leftover metres.

    Exact branch-and-bound up to ``EXACT_ROLL_LIMIT`` rolls
    beyond
    that, largest-first greedy, stated either way so a greedy answer
    is never dressed as an optimum. Ties break to fewer rolls, then
    code order. An uncoverable requirement returns every candidate.
    """
    ordered = sorted(candidates, key=lambda item: (-item[1], item[0]))
    if sum((metres for _, metres in ordered), Decimal(0)) < required:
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


class _Piece(NamedTuple):
    """One whole recovery piece: a remnant or a roll's free balance."""

    kind: str
    code: str
    metres: Decimal

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.code}"


class _Roll(NamedTuple):
    code: str
    group: _Group
    supplier: str
    received_date: str
    status: str
    free_m: Decimal


class _Remnant(NamedTuple):
    source_roll: str
    group: _Group
    piece: _Piece


class _Held(NamedTuple):
    po: str
    ship_date: str
    roll: str
    group: _Group
    metres: Decimal


class _Snapshot(NamedTuple):
    rolls: dict[str, _Roll]
    remnants: list[_Remnant]
    held: list[_Held]


class _Demand(NamedTuple):
    po: str
    needed: Decimal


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


def _sequential(
    pieces: dict[str, _Piece], demands: list[_Demand]
) -> list[tuple[list[_Piece], str]]:
    """Serve demands in priority order, each least-leftover on its own."""
    pool = dict(pieces)
    allocated: list[tuple[list[_Piece], str]] = []
    for demand in demands:
        candidates = [(key, piece.metres) for key, piece in pool.items()]
        chosen, method = choose_rolls(candidates, demand.needed)
        allocated.append(([pool.pop(key) for key, _ in chosen], method))
    return allocated


class _JointBudgetExceeded(Exception):
    """Joint search exceeded its node budget; sequential stands."""


def _joint(pieces: dict[str, _Piece], demands: list[_Demand]) -> list[list[_Piece]]:
    """Exact joint assignment across demands of one group.

    Objective: recovered metres lexicographically maximal in demand
    (ship-date) order, then least stranded leftover, fewest pieces,
    piece keys. Sequential is the incumbent, so joint is never worse,
    and a node budget falls back to it rather than running unbounded.
    """

    def key_of(assignment: list[list[_Piece]]) -> _AllocationKey:
        recovered, leftover = [], Decimal(0)
        for demand, assigned in zip(demands, assignment, strict=True):
            selected = sum((piece.metres for piece in assigned), Decimal(0))
            recovered.append(-min(selected, demand.needed))
            leftover += max(Decimal(0), selected - demand.needed)
        signature = tuple(tuple(sorted(piece.key for piece in a)) for a in assignment)
        return (tuple(recovered), leftover, sum(len(a) for a in assignment), signature)

    best = [list(assigned) for assigned, _ in _sequential(pieces, demands)]
    best_key = key_of(best)
    ordered = sorted(pieces.values(), key=lambda piece: (-piece.metres, piece.kind, piece.code))
    suffix = [Decimal(0)] * (len(ordered) + 1)
    for index in range(len(ordered) - 1, -1, -1):
        suffix[index] = suffix[index + 1] + ordered[index].metres
    selected = [Decimal(0)] * len(demands)
    assignment: list[list[_Piece]] = [[] for _ in demands]
    nodes = 0

    def search(index: int) -> None:
        nonlocal best, best_key, nodes
        nodes += 1
        if nodes > JOINT_NODE_LIMIT:
            raise _JointBudgetExceeded
        best_recovered = tuple(-value for value in best_key[0])
        optimistic = tuple(
            min(demand.needed, selected[i] + suffix[index]) for i, demand in enumerate(demands)
        )
        if optimistic < best_recovered:
            return
        if optimistic == best_recovered:
            leftover_lb = sum(
                (max(Decimal(0), selected[i] - d.needed) for i, d in enumerate(demands)), Decimal(0)
            )
            if leftover_lb > best_key[1] or (
                leftover_lb == best_key[1] and sum(len(a) for a in assignment) > best_key[2]
            ):
                return
        if index >= len(ordered):
            if key_of(assignment) < best_key:
                best, best_key = [list(a) for a in assignment], key_of(assignment)
            return
        piece = ordered[index]
        for i, demand in enumerate(demands):
            # Assigning past a met demand only strands metres.
            if selected[i] < demand.needed:
                assignment[i].append(piece)
                selected[i] += piece.metres
                search(index + 1)
                selected[i] -= piece.metres
                assignment[i].pop()
        search(index + 1)

    search(0)
    return best


def _allocate(pieces: dict[str, _Piece], demands: list[_Demand]) -> list[tuple[list[_Piece], str]]:
    if len(demands) > 1 and len(pieces) <= JOINT_PIECE_LIMIT and len(demands) <= JOINT_DEMAND_LIMIT:
        try:
            return [(assigned, "joint_exact_subset") for assigned in _joint(pieces, demands)]
        except _JointBudgetExceeded:
            pass  # stated per demand by the sequential methods below
    return _sequential(pieces, demands)


@dataclass
class _Evaluation:
    rows: list[Payload] = field(default_factory=list)
    orders_checked: int = 0
    orders_losing: int = 0
    fully_recovered: int = 0
    partially_recovered: int = 0
    unrecovered: int = 0
    lost: Decimal = Decimal(0)
    recovered: Decimal = Decimal(0)
    residual: Decimal = Decimal(0)
    selected: Decimal = Decimal(0)
    leftover: Decimal = Decimal(0)
    earliest_residual_ship_date: str | None = None


def _evaluate(snapshot: _Snapshot, unavailable: dict[str, list[str]]) -> _Evaluation:
    pool: dict[_Group, dict[str, _Piece]] = {}
    for roll in snapshot.rolls.values():
        if (
            roll.code not in unavailable
            and roll.status in ("inspected", "reserved")
            and roll.free_m > 0
        ):
            piece = _Piece("substitute_roll", roll.code, roll.free_m)
            pool.setdefault(roll.group, {})[piece.key] = piece
    for remnant in snapshot.remnants:
        # A remnant cut from an unavailable roll is lost with it.
        if remnant.source_roll not in unavailable and remnant.piece.metres > 0:
            pool.setdefault(remnant.group, {})[remnant.piece.key] = remnant.piece
    orders: dict[str, _OrderShort] = {}
    for held in snapshot.held:
        order = orders.setdefault(held.po, _OrderShort(held.ship_date))
        order.held_m += held.metres
        if held.roll in unavailable:
            order.short[held.group] = order.short.get(held.group, Decimal(0)) + held.metres
    by_priority = sorted(orders, key=lambda po: (orders[po].ship_date, po))
    priority = {po: rank + 1 for rank, po in enumerate(by_priority)}
    losing = [(po, orders[po]) for po in by_priority if orders[po].short]
    # Allocate each group jointly across its short orders, in ship-date
    # order; groups hold disjoint pieces, never another group's cloth.
    allocated: dict[tuple[str, _Group], tuple[list[_Piece], str]] = {}
    demands_by_group: dict[_Group, list[_Demand]] = {}
    for po, order in losing:
        for group, needed in order.short.items():
            demands_by_group.setdefault(group, []).append(_Demand(po, needed))
    for group, demands in demands_by_group.items():
        results = _allocate(pool.get(group, {}), demands)
        for demand, result in zip(demands, results, strict=True):
            allocated[(demand.po, group)] = result

    evaluation = _Evaluation(orders_checked=len(orders), orders_losing=len(losing))
    for po, order in losing:
        groups: list[Payload] = []
        order_lost = order_recovered = order_residual = Decimal(0)
        for group in sorted(order.short):
            needed = order.short[group]
            chosen, method = allocated[(po, group)]
            # Applied metres are attributed largest piece first.
            chosen = sorted(chosen, key=lambda piece: (-piece.metres, piece.kind, piece.code))
            selected = sum((piece.metres for piece in chosen), Decimal(0))
            recovered, residual = min(selected, needed), needed - min(selected, needed)
            remaining, piece_rows = needed, []
            for piece in chosen:
                applied = min(piece.metres, remaining)
                remaining -= applied
                piece_rows.append(
                    {
                        "kind": piece.kind,
                        "code": piece.code,
                        "metres": _metres_text(piece.metres),
                        "applied_m": _metres_text(applied),
                        "stranded_m": _metres_text(piece.metres - applied),
                    }
                )
            groups.append(
                {
                    "fabric_code": group[0],
                    "colour": group[1],
                    "shade_lot": group[2],
                    "short_m": _metres_text(needed),
                    "recovery_method": method,
                    "recovery_pieces": piece_rows,
                    "selected_m": _metres_text(selected),
                    "recovered_m": _metres_text(recovered),
                    "leftover_m": _metres_text(selected - needed) if residual == 0 else "0",
                    "residual_short_m": _metres_text(residual),
                }
            )
            order_lost += needed
            order_recovered += recovered
            order_residual += residual
            evaluation.selected += selected
            evaluation.leftover += selected - needed if residual == 0 else Decimal(0)
        surviving = order.held_m - order_lost
        cover_after = surviving + order_recovered
        if order_residual == 0:
            evaluation.fully_recovered += 1
        elif order_recovered > 0:
            evaluation.partially_recovered += 1
        else:
            evaluation.unrecovered += 1
        if order_residual > 0 and (
            evaluation.earliest_residual_ship_date is None
            or order.ship_date < evaluation.earliest_residual_ship_date
        ):
            evaluation.earliest_residual_ship_date = order.ship_date
        evaluation.lost += order_lost
        evaluation.recovered += order_recovered
        evaluation.residual += order_residual
        evaluation.rows.append(
            {
                "po": po,
                "ship_date": order.ship_date,
                "priority": priority[po],
                "baseline_held_m": _metres_text(order.held_m),
                "surviving_m": _metres_text(surviving),
                "lost_m": _metres_text(order_lost),
                "recovered_m": _metres_text(order_recovered),
                "cover_after_m": _metres_text(cover_after),
                "cover_after_pct": str(v.quantize(cover_after * 100 / order.held_m))
                if order.held_m
                else "0.00",
                "fully_recovered": order_residual == 0,
                "residual_short_m": _metres_text(order_residual),
                "groups": groups,
            }
        )
    return evaluation


def _supplier_failures(snapshot: _Snapshot) -> tuple[list[Payload], str | None]:
    """Replay losing each supplier with held cover, alone, ranked worst first."""
    held_by_supplier: dict[str, Decimal] = {}
    total_held = Decimal(0)
    for held in snapshot.held:
        total_held += held.metres
        supplier = snapshot.rolls[held.roll].supplier
        if supplier:
            held_by_supplier[supplier] = held_by_supplier.get(supplier, Decimal(0)) + held.metres
    ranked: list[tuple[Decimal, Decimal, str, Payload]] = []
    for supplier, held_m in held_by_supplier.items():
        unavailable = {
            roll.code: ["lost_supplier"]
            for roll in snapshot.rolls.values()
            if roll.supplier == supplier
        }
        result = _evaluate(snapshot, unavailable)
        verdict = (
            "cover_lost"
            if result.residual > 0
            else "cover_recovered"
            if result.lost > 0
            else "cover_intact"
        )
        ranked.append(
            (
                result.residual,
                result.lost,
                supplier,
                {
                    "supplier": supplier,
                    "held_m": _metres_text(held_m),
                    "held_share_pct": str(v.quantize(held_m * 100 / total_held))
                    if total_held
                    else "0.00",
                    "rolls_disrupted": len(unavailable),
                    "orders_losing_cover": result.orders_losing,
                    "fully_recovered_orders": result.fully_recovered,
                    "lost_m": _metres_text(result.lost),
                    "recovered_m": _metres_text(result.recovered),
                    "residual_short_m": _metres_text(result.residual),
                    "scenario_verdict": verdict,
                },
            )
        )
    ranked.sort(key=lambda item: (-item[0], -item[1], item[2]))
    return [entry for _, _, _, entry in ranked], (ranked[0][2] if ranked else None)


def _snapshot(session: Session) -> _Snapshot:
    roll_rows = session.fetchall(
        "SELECT fr.code, fr.fabric_code, fr.colour, fr.shade_lot, fr.supplier,"
        " fr.received_date, fr.status,"
        " dec_sub(fr.inspected_m, COALESCE(dec_sum(CASE WHEN r.status IN ('held','issued')"
        "   THEN r.metres ELSE '0' END), '0')) AS free_m"
        " FROM fabric_rolls fr LEFT JOIN reservations r ON r.roll_id = fr.id"
        " GROUP BY fr.id ORDER BY fr.code",
        (),
    )
    rolls = {
        row_text(row, "code"): _Roll(
            code=row_text(row, "code"),
            group=_group(row),
            supplier=row_text(row, "supplier"),
            received_date=row_text(row, "received_date"),
            status=row_text(row, "status"),
            free_m=row_decimal(row, "free_m"),
        )
        for row in roll_rows
    }
    remnant_rows = session.fetchall(
        "SELECT rem.code, rem.metres, fr.fabric_code, fr.code AS source_roll,"
        " COALESCE(NULLIF(rem.colour, ''), fr.colour) AS colour,"
        " COALESCE(NULLIF(rem.shade_lot, ''), fr.shade_lot) AS shade_lot"
        " FROM remnants rem JOIN fabric_rolls fr ON fr.id = rem.roll_id"
        " WHERE rem.status = 'available' ORDER BY rem.code",
        (),
    )
    remnants = [
        _Remnant(
            source_roll=row_text(row, "source_roll"),
            group=_group(row),
            piece=_Piece("remnant", row_text(row, "code"), row_decimal(row, "metres")),
        )
        for row in remnant_rows
    ]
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
    held = [
        _Held(
            po=row_text(row, "po"),
            ship_date=row_text(row, "ship_date"),
            roll=row_text(row, "roll"),
            group=_group(row),
            metres=row_decimal(row, "metres"),
        )
        for row in held_rows
    ]
    return _Snapshot(rolls=rolls, remnants=remnants, held=held)


def disruption_scenario(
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
    ``lose_supplier``, or was received fewer than ``delay_days`` before
    ``as_of`` (undated rolls carry no receipt to slip, not delayed).
    Held metres on unavailable rolls are the shortfall, grouped by
    fabric, colour and shade lot, allocated by ship-date priority as
    at module level
    the sweep replays each held supplier alone.
    Three batched queries cover all of it
    nothing is written.
    """
    snapshot = _snapshot(session)
    if lose_roll and lose_roll not in snapshot.rolls:
        fail("unknown_roll", f"lose_roll {lose_roll!r} is not a fabric roll", roll=lose_roll)
    if lose_supplier and lose_supplier not in {r.supplier for r in snapshot.rolls.values()}:
        fail(
            "unknown_supplier",
            f"lose_supplier {lose_supplier!r} supplies no fabric roll",
            supplier=lose_supplier,
        )
    unavailable: dict[str, list[str]] = {}
    for roll in snapshot.rolls.values():
        reasons = []
        if roll.code == lose_roll:
            reasons.append("lost_roll")
        if lose_supplier and roll.supplier == lose_supplier:
            reasons.append("lost_supplier")
        if delay_days and roll.received_date:
            age_days = (as_of - v.parse_date(roll.received_date, "received_date")).days
            if age_days < delay_days:
                reasons.append("delayed")
        if reasons:
            unavailable[roll.code] = reasons
    result = _evaluate(snapshot, unavailable)
    supplier_failures, worst_supplier = _supplier_failures(snapshot)
    held_by_roll: dict[str, Decimal] = {}
    for held in snapshot.held:
        held_by_roll[held.roll] = held_by_roll.get(held.roll, Decimal(0)) + held.metres
    scenario_verdict = (
        "cover_lost"
        if result.residual > 0
        else "cover_recovered"
        if result.lost > 0
        else "cover_intact"
    )
    payload: Payload = {
        "lose_roll": lose_roll or None,
        "lose_supplier": lose_supplier or None,
        "delay_days": delay_days,
        "as_of": as_of.isoformat(),
        "baseline_verdict": baseline_verdict,
        "scenario_verdict": scenario_verdict,
        # Only an unrecovered shortfall overrides the board verdict.
        "verdict_changed": result.residual > 0 and baseline_verdict != "cover_lost",
        "disrupted_rolls": [
            {
                "roll": code,
                "reasons": unavailable[code],
                "supplier": snapshot.rolls[code].supplier or None,
                "held_m": _metres_text(held_by_roll.get(code, Decimal(0))),
                "free_m": _metres_text(snapshot.rolls[code].free_m),
            }
            for code in sorted(unavailable)
        ],
        "disrupted_free_m": _metres_text(
            sum((snapshot.rolls[code].free_m for code in unavailable), Decimal(0))
        ),
        "orders_checked": result.orders_checked,
        "orders_losing_cover": result.orders_losing,
        "fully_recovered_orders": result.fully_recovered,
        "partially_recovered_orders": result.partially_recovered,
        "unrecovered_orders": result.unrecovered,
        "rows": result.rows,
        "lost_m": _metres_text(result.lost),
        "selected_m": _metres_text(result.selected),
        "recovered_m": _metres_text(result.recovered),
        "leftover_m": _metres_text(result.leftover),
        "residual_short_m": _metres_text(result.residual),
        "earliest_residual_ship_date": result.earliest_residual_ship_date,
        "supplier_failures": supplier_failures,
        "worst_supplier": worst_supplier,
        "assumptions": (
            "Held reservations are the open demand. Unavailable rolls are the"
            " named roll, the named supplier's rolls, and rolls received fewer"
            " than delay_days before as_of (undated rolls are not delayed); a"
            " roll hit by several reasons is lost once. Recovery pieces are"
            " taken whole from available remnants and free metres on surviving"
            " rolls of the same fabric, colour and shade lot only -- never"
            " mixed lots. Orders are served in ship-date priority: recovered"
            " metres are maximised for earlier orders first, then total"
            " stranded leftover is minimised jointly across orders"
            " (joint_exact_subset within the exact piece/demand limits;"
            " otherwise each order's stated sequential method), each piece"
            " promised once, applied largest first. Supplier failures replay"
            " each named supplier with held cover failing alone, ranked by"
            " residual then lost metres; rolls with no supplier are not a"
            " sweep entry. Simulation only: nothing is written or audited."
        ),
    }
    return payload, result.residual
