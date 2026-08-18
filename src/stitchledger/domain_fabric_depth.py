"""Fabric depth: shade-continuous allocation and remnant valuation.

Two exact-Decimal simulations over one fabric and colour, writing
nothing; reserving and remnant return stay with their own commands.

Shade continuity: held reservations are the orders. Each order's
held demand is reassigned whole to a single shade lot (never split),
preferring the lot its issued metres locked it to. Order-to-lot
assignment is optimised exactly by branch and bound -- covered
metres, then fewest continuity breaks, then least remnant waste on
partially used rolls, then fewest rolls opened -- with rolls inside
a lot filled smallest-first so large rolls stay whole. The optimum
is over assignments under that stated fill rule, not every cutting
pattern; past a node cap a labelled greedy fallback runs instead.
An order no single lot covers is uncovered with exact unmet metres,
never silently split.

Remnant valuation: available pieces are indivisible for planning.
Per lot the subset covering held demand maximises recovered metres,
then minimises stranded metres, valued at the fabric's BOM unit
cost in cents per metre (lowest stated, range reported, so valuation stays
conservative). A largest-first greedy baseline makes the gain a
measured difference. Without a BOM price values are null; no price
is invented.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from stitchledger.render import Payload
from stitchledger.store import Session, row_decimal

# Exact search budgets; past them the greedy fallback is labelled.
_NODE_CAP = 100_000
_PIECE_CAP = 28
_PLANNABLE = frozenset({"inspected", "reserved"})


def fmt(value: Decimal) -> str:
    """Exact Decimal as a plain string, no exponent, no rounding."""
    return format(value.normalize(), "f") if value else "0"


@dataclass(frozen=True)
class RollSupply:
    code: str
    shade_lot: str
    supply_m: Decimal  # inspected minus issued; held returns to pool


@dataclass(frozen=True)
class OrderDemand:
    order: str
    demand_m: Decimal  # held metres, to be reassigned whole
    current_lots: tuple[tuple[str, Decimal], ...] = ()
    locked_lots: tuple[str, ...] = ()  # lots already issued to it


@dataclass(frozen=True)
class ContinuityResult:
    method: str
    assignment: tuple[tuple[str, str | None], ...]  # order -> lot
    covered_m: Decimal
    unmet_m: Decimal
    waste_m: Decimal
    rolls_opened: int
    breaks: int
    plan: tuple[tuple[str, str, str, Decimal, Decimal], ...]


def _lot_fill(
    rolls: list[RollSupply], demand: Decimal
) -> tuple[Decimal, int, list[tuple[RollSupply, Decimal]]]:
    """Smallest-first fill of one lot: (waste, opened, [(roll, take)]).

    Waste is the leftover stranded on the one partially used roll;
    rolls consumed whole strand nothing and larger rolls stay intact.
    """
    takes: list[tuple[RollSupply, Decimal]] = []
    remaining = demand
    waste = Decimal(0)
    for roll in sorted(rolls, key=lambda r: (r.supply_m, r.code)):
        if remaining <= 0:
            break
        take = min(remaining, roll.supply_m)
        takes.append((roll, take))
        remaining -= take
        if take < roll.supply_m:
            waste = roll.supply_m - take
    return waste, len(takes), takes


_Objective = tuple[Decimal, int, Decimal, int, tuple[str, ...]]
_Evaluated = tuple[_Objective, Decimal, Decimal, int, int]


def _evaluate(
    rolls: list[RollSupply], orders: list[OrderDemand], assignment: dict[str, str | None]
) -> _Evaluated | None:
    """Objective key and metrics, or None when a lot is over-supplied."""
    by_lot: dict[str, list[RollSupply]] = {}
    for roll in rolls:
        by_lot.setdefault(roll.shade_lot, []).append(roll)
    lot_demand: dict[str, Decimal] = {}
    covered = Decimal(0)
    breaks = 0
    for order in orders:
        lot = assignment[order.order]
        if lot is None:
            continue
        lot_demand[lot] = lot_demand.get(lot, Decimal(0)) + order.demand_m
        covered += order.demand_m
        if order.locked_lots and (len(order.locked_lots) > 1 or lot not in order.locked_lots):
            breaks += 1
    waste = Decimal(0)
    opened = 0
    for lot, demand in lot_demand.items():
        supply = sum((r.supply_m for r in by_lot.get(lot, [])), Decimal(0))
        if demand > supply:
            return None
        lot_waste, lot_opened, _ = _lot_fill(by_lot[lot], demand)
        waste += lot_waste
        opened += lot_opened
    lex = tuple(assignment[o.order] or "" for o in sorted(orders, key=lambda o: o.order))
    key = (-covered, breaks, waste, opened, lex)
    return key, covered, waste, opened, breaks


def _greedy_assignment(rolls: list[RollSupply], orders: list[OrderDemand]) -> dict[str, str | None]:
    """Largest order first into its least-waste feasible lot."""
    lots = sorted({r.shade_lot for r in rolls})
    assignment: dict[str, str | None] = {o.order: None for o in orders}
    for order in sorted(orders, key=lambda o: (-o.demand_m, o.order)):
        best: tuple[tuple[int, Decimal, int, str], str] | None = None
        for lot in lots:
            trial = {**assignment, order.order: lot}
            # Unassigned orders are uncovered in the trial, so the key
            # compares this order's placement on equal footing.
            evaluated = _evaluate(rolls, orders, trial)
            if evaluated is None:
                continue
            key = (evaluated[4], evaluated[2], evaluated[3], lot)
            if best is None or key < best[0]:
                best = (key, lot)
        if best is not None:
            assignment[order.order] = best[1]
    return assignment


def optimise_continuity(rolls: list[RollSupply], orders: list[OrderDemand]) -> ContinuityResult:
    """Exact order-to-lot assignment under the stated fill rule."""
    orders = sorted(orders, key=lambda o: o.order)
    lots = sorted({r.shade_lot for r in rolls})
    greedy = _greedy_assignment(rolls, orders)
    best_assignment = greedy
    evaluated_greedy = _evaluate(rolls, orders, greedy)
    assert evaluated_greedy is not None  # greedy only places feasible lots
    best: _Evaluated = evaluated_greedy
    method = "exact_branch_and_bound"
    # Search largest demands first for pruning; ties still resolve on
    # the code-ordered assignment tuple inside the objective key.
    search = sorted(orders, key=lambda o: (-o.demand_m, o.order))
    suffix = [Decimal(0)] * (len(search) + 1)
    for index in range(len(search) - 1, -1, -1):
        suffix[index] = suffix[index + 1] + search[index].demand_m
    nodes = 0
    assignment: dict[str, str | None] = {}

    def walk(index: int, covered: Decimal) -> bool:
        nonlocal nodes, best, best_assignment
        nodes += 1
        if nodes > _NODE_CAP:
            return False
        if covered + suffix[index] < -best[0][0]:
            return True  # cannot beat the incumbent's covered metres
        if index == len(search):
            evaluated = _evaluate(rolls, orders, assignment)
            if evaluated is not None and evaluated[0] < best[0]:
                best, best_assignment = evaluated, dict(assignment)
            return True
        order = search[index]
        # Locked lot first, then the rest, then uncovered: good
        # incumbents early make the covered-metres bound bite.
        options: list[str | None] = (
            [lot for lot in order.locked_lots if lot in lots]
            + [lot for lot in lots if lot not in order.locked_lots]
            + [None]
        )
        for lot in options:
            assignment[order.order] = lot
            placed = order.demand_m if lot is not None else Decimal(0)
            if not walk(index + 1, covered + placed):
                return False
        del assignment[order.order]
        return True

    if not walk(0, Decimal(0)):
        method = "greedy_node_cap"
        best_assignment = greedy
        best = evaluated_greedy
    _key, covered, waste, opened, breaks = best
    total = sum((o.demand_m for o in orders), Decimal(0))
    # Per-order plan rows: orders in code order draw from their lot's
    # smallest-first roll sequence, so rows sum to the lot fill.
    by_lot: dict[str, list[RollSupply]] = {}
    for roll in rolls:
        by_lot.setdefault(roll.shade_lot, []).append(roll)
    remaining_supply = {r.code: r.supply_m for r in rolls}
    plan: list[tuple[str, str, str, Decimal, Decimal]] = []
    for order in orders:
        lot = best_assignment[order.order]
        if lot is None:
            continue
        need = order.demand_m
        for roll in sorted(by_lot[lot], key=lambda r: (r.supply_m, r.code)):
            if need <= 0:
                break
            take = min(need, remaining_supply[roll.code])
            if take <= 0:
                continue
            remaining_supply[roll.code] -= take
            need -= take
            plan.append((order.order, roll.code, lot, take, remaining_supply[roll.code]))
    return ContinuityResult(
        method=method,
        covered_m=covered,
        unmet_m=total - covered,
        assignment=tuple((o.order, best_assignment[o.order]) for o in orders),
        waste_m=waste,
        rolls_opened=opened,
        breaks=breaks,
        plan=tuple(plan),
    )


@dataclass(frozen=True)
class RemnantPiece:
    code: str
    shade_lot: str
    metres: Decimal


@dataclass
class _Subset:
    codes: tuple[str, ...] = ()
    metres: Decimal = Decimal(0)


def _subset_key(subset: _Subset, demand: Decimal) -> tuple[Decimal, Decimal, int, tuple[str, ...]]:
    recovered = min(subset.metres, demand)
    stranded = subset.metres - recovered
    return (-recovered, stranded, len(subset.codes), subset.codes)


def _choose_pieces(pieces: list[RemnantPiece], demand: Decimal) -> tuple[_Subset, str]:
    """Subset of pieces best covering one lot's demand, exactly."""
    if demand <= 0 or not pieces:
        return _Subset(), "exact_branch_and_bound"
    if len(pieces) > _PIECE_CAP:
        chosen = _Subset()
        for piece in sorted(pieces, key=lambda p: (-p.metres, p.code)):
            if chosen.metres >= demand:
                break
            chosen = _Subset((*chosen.codes, piece.code), chosen.metres + piece.metres)
        return chosen, "greedy_piece_cap"
    ordered = sorted(pieces, key=lambda p: p.code)
    best = _Subset()
    # Branch and bound over subsets; recovered metres cannot exceed
    # the demand, so once a subset covers it only stranded matters.
    suffix = [Decimal(0)] * (len(ordered) + 1)
    for index in range(len(ordered) - 1, -1, -1):
        suffix[index] = suffix[index + 1] + ordered[index].metres

    def walk(index: int, current: _Subset) -> None:
        nonlocal best
        if _subset_key(current, demand) < _subset_key(best, demand):
            best = current
        if index == len(ordered):
            return
        reachable = min(current.metres + suffix[index], demand)
        if reachable < min(best.metres, demand):
            return
        piece = ordered[index]
        walk(index + 1, _Subset((*current.codes, piece.code), current.metres + piece.metres))
        walk(index + 1, current)

    walk(0, _Subset())
    return best, "exact_branch_and_bound"


def _greedy_pieces(pieces: list[RemnantPiece], demand: Decimal) -> _Subset:
    chosen = _Subset()
    for piece in sorted(pieces, key=lambda p: (-p.metres, p.code)):
        if chosen.metres >= demand:
            break
        chosen = _Subset((*chosen.codes, piece.code), chosen.metres + piece.metres)
    return chosen


@dataclass
class RemnantValuation:
    method: str
    chosen: tuple[str, ...] = ()
    recovered_m: Decimal = Decimal(0)
    stranded_m: Decimal = Decimal(0)
    greedy_recovered_m: Decimal = Decimal(0)
    greedy_stranded_m: Decimal = Decimal(0)
    per_lot: list[Payload] = field(default_factory=list)


def optimise_remnants(
    pieces: list[RemnantPiece], demand_by_lot: dict[str, Decimal]
) -> RemnantValuation:
    """Per-lot optimal remnant subsets against held demand."""
    result = RemnantValuation(method="exact_branch_and_bound")
    lots = sorted({p.shade_lot for p in pieces} | set(demand_by_lot))
    for lot in lots:
        lot_pieces = [p for p in pieces if p.shade_lot == lot]
        demand = demand_by_lot.get(lot, Decimal(0))
        chosen, method = _choose_pieces(lot_pieces, demand)
        greedy = _greedy_pieces(lot_pieces, demand)
        if method != "exact_branch_and_bound":
            result.method = method
        recovered = min(chosen.metres, demand)
        greedy_recovered = min(greedy.metres, demand)
        result.chosen += chosen.codes
        result.recovered_m += recovered
        result.stranded_m += chosen.metres - recovered
        result.greedy_recovered_m += greedy_recovered
        result.greedy_stranded_m += greedy.metres - greedy_recovered
        result.per_lot.append(
            {
                "shade_lot": lot,
                "demand_m": fmt(demand),
                "available_m": fmt(sum((p.metres for p in lot_pieces), Decimal(0))),
                "chosen": list(chosen.codes),
                "recovered_m": fmt(recovered),
                "stranded_m": fmt(chosen.metres - recovered),
            }
        )
    result.chosen = tuple(sorted(result.chosen))
    return result


def fabric_depth(session: Session, fabric_code: str, colour: str) -> Payload:
    """Continuity and remnant-valuation simulations for one fabric.

    Empty orders/pieces state themselves as zeroes rather than
    vanishing. Reads only; writes nothing.
    """
    roll_rows = session.fetchall(
        "SELECT fr.code, fr.shade_lot, fr.status, fr.inspected_m,"
        " COALESCE(dec_sum(CASE WHEN r.status = 'issued'"
        "   THEN r.metres ELSE '0' END), '0') AS issued_m"
        " FROM fabric_rolls fr LEFT JOIN reservations r ON r.roll_id = fr.id"
        " WHERE fr.fabric_code = ? AND fr.colour = ?"
        " GROUP BY fr.id ORDER BY fr.shade_lot, fr.code",
        (fabric_code, colour),
    )
    order_rows = session.fetchall(
        "SELECT po.code AS po_code, fr.shade_lot, r.status, r.metres"
        " FROM reservations r"
        " JOIN fabric_rolls fr ON fr.id = r.roll_id"
        " JOIN purchase_orders po ON po.id = r.po_id"
        " WHERE fr.fabric_code = ? AND fr.colour = ?"
        " AND r.status IN ('held', 'issued') ORDER BY po.code, fr.shade_lot",
        (fabric_code, colour),
    )
    remnant_rows = session.fetchall(
        "SELECT rem.code, rem.shade_lot, rem.metres FROM remnants rem"
        " JOIN fabric_rolls fr ON fr.id = rem.roll_id"
        " WHERE fr.fabric_code = ? AND fr.colour = ?"
        " AND rem.status = 'available' ORDER BY rem.code",
        (fabric_code, colour),
    )
    held: dict[str, dict[str, Decimal]] = {}
    locked: dict[str, set[str]] = {}
    demand_by_lot: dict[str, Decimal] = {}
    for row in order_rows:
        po, lot = str(row["po_code"]), str(row["shade_lot"])
        if row["status"] == "held":
            metres = row_decimal(row, "metres")
            lots = held.setdefault(po, {})
            lots[lot] = lots.get(lot, Decimal(0)) + metres
            demand_by_lot[lot] = demand_by_lot.get(lot, Decimal(0)) + metres
        else:
            locked.setdefault(po, set()).add(lot)
    pieces = [
        RemnantPiece(str(r["code"]), str(r["shade_lot"]), row_decimal(r, "metres"))
        for r in remnant_rows
    ]
    rolls = [
        RollSupply(
            str(r["code"]),
            str(r["shade_lot"]),
            row_decimal(r, "inspected_m") - row_decimal(r, "issued_m"),
        )
        for r in roll_rows
        if r["status"] in _PLANNABLE
        and row_decimal(r, "inspected_m") - row_decimal(r, "issued_m") > 0
    ]
    orders = [
        OrderDemand(
            order=po,
            demand_m=sum(lots.values(), Decimal(0)),
            current_lots=tuple(sorted(lots.items())),
            locked_lots=tuple(sorted(locked.get(po, ()))),
        )
        for po, lots in sorted(held.items())
    ]
    continuity = optimise_continuity(rolls, orders)
    assigned = dict(continuity.assignment)
    order_payload: list[Payload] = []
    current_mixed = 0
    for order in orders:
        lots_now = {lot for lot, _m in order.current_lots} | set(order.locked_lots)
        mixed = len(lots_now) > 1
        current_mixed += mixed
        assigned_lot = assigned[order.order]
        order_payload.append(
            {
                "order": order.order,
                "demand_m": fmt(order.demand_m),
                "current_lots": [{"shade_lot": n, "metres": fmt(m)} for n, m in order.current_lots],
                "locked_lots": list(order.locked_lots),
                "mixed_shade": mixed,
                "assigned_lot": assigned_lot or "",
                "covered": assigned_lot is not None,
                "unmet_m": "0" if assigned_lot is not None else fmt(order.demand_m),
            }
        )
    valuation = optimise_remnants(pieces, demand_by_lot)
    price_rows = session.fetchall(
        "SELECT DISTINCT unit_cost_cents FROM bom_lines"
        " WHERE item_kind = 'fabric' AND item_code = ?",
        (fabric_code,),
    )
    prices = sorted(row_decimal(r, "unit_cost_cents") for r in price_rows)
    price = prices[0] if prices else None
    available_m = sum((p.metres for p in pieces), Decimal(0))
    gain_m = (valuation.recovered_m - valuation.greedy_recovered_m) + (
        valuation.greedy_stranded_m - valuation.stranded_m
    )

    def value(metres: Decimal) -> str | None:
        return fmt(metres * price) if price is not None else None

    return {
        "mode": "optimisation",
        "simulation_only": True,
        "fabric_code": fabric_code,
        "colour": colour,
        "continuity": {
            "method": continuity.method,
            "orders": order_payload,
            "covered_m": fmt(continuity.covered_m),
            "unmet_m": fmt(continuity.unmet_m),
            "current_mixed_orders": current_mixed,
            "planned_breaks": continuity.breaks,
            "waste_m": fmt(continuity.waste_m),
            "rolls_opened": continuity.rolls_opened,
            "plan": [
                {"order": o, "roll": r, "shade_lot": lot, "metres": fmt(m), "remaining_m": fmt(rem)}
                for o, r, lot, m, rem in continuity.plan
            ],
        },
        "remnant_valuation": {
            "method": valuation.method,
            "price_cents_per_m": fmt(price) if price is not None else None,
            "price_range_cents_per_m": [fmt(p) for p in prices],
            "pieces": len(pieces),
            "available_m": fmt(available_m),
            "demand_m": fmt(sum(demand_by_lot.values(), Decimal(0))),
            "chosen": list(valuation.chosen),
            "recovered_m": fmt(valuation.recovered_m),
            "stranded_m": fmt(valuation.stranded_m),
            "available_value_cents": value(available_m),
            "recovered_value_cents": value(valuation.recovered_m),
            "stranded_value_cents": value(valuation.stranded_m),
            "greedy_recovered_m": fmt(valuation.greedy_recovered_m),
            "greedy_stranded_m": fmt(valuation.greedy_stranded_m),
            "optimisation_gain_m": fmt(gain_m),
            "optimisation_gain_value_cents": value(gain_m),
            "lots": valuation.per_lot,
        },
    }


__all__ = [
    "OrderDemand",
    "RemnantPiece",
    "RollSupply",
    "fabric_depth",
    "fmt",
    "optimise_continuity",
    "optimise_remnants",
]
