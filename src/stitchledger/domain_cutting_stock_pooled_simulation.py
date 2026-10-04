"""Pooled cutting simulation: pooled plan beside per-order plan.

The pooled plan is exact by dynamic programming over rolls and
remaining lays per order while the assignment bound stays within
POOLED_EXACT_BOUND and the roll count within EXACT_ROLL_LIMIT;
beyond either it is sequential shared-remnant planning (each
order solved in turn over the metres earlier orders left) and
says so, with the bound that was exceeded left in the payload.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from stitchledger.domain_cutting_stock import (
    EXACT_ROLL_LIMIT,
    max_lays,
    solve_cutting_stock,
    usable_rolls,
    validate_cutting_inputs,
)
from stitchledger.domain_cutting_stock_pooled import (
    MultiOrderPlan,
    OrderDemand,
    PooledCut,
    multi_order_plan,
)
from stitchledger.errors import out_of_range
from stitchledger.render import Payload

POOLED_EXACT_BOUND = 200_000


def _sequential_plan(
    usable: list[tuple[str, str, Decimal]],
    orders: tuple[OrderDemand, ...],
    end_loss_m: Decimal,
    *,
    shared_remnants: bool,
) -> MultiOrderPlan:
    """Plan orders in stated order over the rolls still available.

    Siloed (the per-order baseline) an opened roll leaves the pool
    wholly; shared (the pooled fallback) its remnant stays in the
    pool for later orders. Either way each order is solved by the
    single-order solver over what remains, so the only difference
    between the two is whether remnants cross order boundaries.
    """
    remaining = list(usable)
    opened: dict[str, PooledCut] = {}
    order_of: list[str] = []
    methods: set[str] = set()
    for order in orders:
        effective = order.effective_lay_m(end_loss_m)
        plan = solve_cutting_stock(
            usable_rolls(remaining, effective), effective, order.lays_required
        )
        methods.add(plan.method)
        spent: dict[str, Decimal] = {}
        for cut in plan.cuts:
            spent[cut.code] = cut.used_m
            if cut.code in opened:
                prior = opened[cut.code]
                opened[cut.code] = PooledCut(
                    code=prior.code,
                    shade_lot=prior.shade_lot,
                    free_m=prior.free_m,
                    lays_by_order=(*prior.lays_by_order, (order.code, cut.lays)),
                    used_m=prior.used_m + cut.used_m,
                )
            else:
                opened[cut.code] = PooledCut(
                    code=cut.code,
                    shade_lot=cut.shade_lot,
                    free_m=cut.free_m,
                    lays_by_order=((order.code, cut.lays),),
                    used_m=cut.used_m,
                )
                order_of.append(cut.code)
        if shared_remnants:
            remaining = [
                (code, shade, free - spent.get(code, Decimal(0))) for code, shade, free in remaining
            ]
        else:
            remaining = [row for row in remaining if row[0] not in spent]
    solver = "exact_search" if methods == {"exact_search"} else "best_fit_greedy"
    method = f"shared_remnant_sequential_{solver}" if shared_remnants else f"per_order_{solver}"
    return multi_order_plan([opened[code] for code in order_of], orders, end_loss_m, method)


def _exact_pooled_plan(
    usable: list[tuple[str, str, Decimal]], orders: tuple[OrderDemand, ...], end_loss_m: Decimal
) -> MultiOrderPlan:
    """Exact pooled assignment by DP over rolls and remaining lays.

    Every objective leg is additive over rolls, so the best suffix
    from a (roll, remaining-lays) state is independent of how it
    was reached. Distributions of a roll's lays across orders are
    tried with earlier orders taking more first, and ties keep the
    first plan found, so the result is deterministic.
    """
    effectives = [order.effective_lay_m(end_loss_m) for order in orders]
    boundary = min(effectives)
    Objective = tuple[int, Decimal, int, Decimal, Decimal]
    memo: dict[tuple[int, tuple[int, ...]], tuple[Objective, tuple[PooledCut, ...]]] = {}

    def distributions(free_m: Decimal, remaining: tuple[int, ...]) -> list[tuple[int, ...]]:
        rows: list[tuple[int, ...]] = []

        def build(position: int, left_m: Decimal, taken: list[int]) -> None:
            if position == len(orders):
                rows.append(tuple(taken))
                return
            most = min(remaining[position], max_lays(left_m, effectives[position]))
            for lays in range(most, -1, -1):
                taken.append(lays)
                build(position + 1, left_m - effectives[position] * lays, taken)
                taken.pop()

        build(0, free_m, [])
        return rows

    def search(index: int, remaining: tuple[int, ...]) -> tuple[Objective, tuple[PooledCut, ...]]:
        if index == len(usable) or not any(remaining):
            return (0, Decimal(0), 0, Decimal(0), Decimal(0)), ()
        key = (index, remaining)
        if key in memo:
            return memo[key]
        code, shade_lot, free_m = usable[index]
        best: tuple[Objective, tuple[PooledCut, ...]] | None = None
        for taken in distributions(free_m, remaining):
            lays = sum(taken)
            used = sum(
                (effectives[position] * count for position, count in enumerate(taken)), Decimal(0)
            )
            remnant = free_m - used
            suffix, suffix_cuts = search(
                index + 1,
                tuple(remaining[position] - taken[position] for position in range(len(orders))),
            )
            stranded = remnant if lays and Decimal(0) < remnant < boundary else Decimal(0)
            reusable = remnant if lays and remnant >= boundary else Decimal(0)
            objective = (
                suffix[0] - lays,
                suffix[1] + stranded + end_loss_m * lays,
                suffix[2] + (1 if lays else 0),
                suffix[3] - reusable,
                suffix[4] + (free_m if lays else Decimal(0)),
            )
            if best is None or objective < best[0]:
                cut = (
                    (
                        PooledCut(
                            code=code,
                            shade_lot=shade_lot,
                            free_m=free_m,
                            lays_by_order=tuple(
                                (orders[position].code, count)
                                for position, count in enumerate(taken)
                                if count
                            ),
                            used_m=used,
                        ),
                    )
                    if lays
                    else ()
                )
                best = (objective, cut + suffix_cuts)
        assert best is not None  # the all-zero distribution always exists
        memo[key] = best
        return best

    _objective, cuts = search(0, tuple(order.lays_required for order in orders))
    return multi_order_plan(list(cuts), orders, end_loss_m, "exact_search")


@dataclass(frozen=True)
class PooledSimulation:
    """Pooled plan beside the siloed per-order plan, priced."""

    orders: tuple[OrderDemand, ...]
    end_loss_m: Decimal
    remnant_value_per_m: Decimal
    per_order: MultiOrderPlan
    pooled: MultiOrderPlan
    assignment_bound: int
    exact_available: bool

    def payload(self) -> Payload:
        base, pooled, rate = self.per_order, self.pooled, self.remnant_value_per_m
        verdict = (
            "pooled_better"
            if pooled.objective() < base.objective()
            else "per_order_better"
            if base.objective() < pooled.objective()
            else "equal"
        )
        return {
            "orders": [
                {
                    "order": order.code,
                    "lay_length_m": str(order.lay_length_m),
                    "effective_lay_m": str(order.effective_lay_m(self.end_loss_m)),
                    "lays_required": order.lays_required,
                }
                for order in self.orders
            ],
            "end_loss_m": str(self.end_loss_m),
            "remnant_boundary_m": str(pooled.boundary_m),
            "objective_order": "shortfall_lays,waste_m,rolls_opened,-reusable_m,opened_m",
            "exact_roll_limit": EXACT_ROLL_LIMIT,
            "exact_assignment_bound_limit": POOLED_EXACT_BOUND,
            "assignment_bound": self.assignment_bound,
            "exact_available": self.exact_available,
            "optimality": "certified_exact" if self.exact_available else "sequential_uncertified",
            "verdict": verdict,
            "per_order": base.payload(rate),
            "pooled": pooled.payload(rate),
            "pooled_minus_per_order": {
                "shortfall_lays": pooled.shortfall_lays - base.shortfall_lays,
                "waste_m": str(pooled.waste_m - base.waste_m),
                "waste_saved_m": str(base.waste_m - pooled.waste_m),
                "rolls_opened": len(pooled.cuts) - len(base.cuts),
                "opened_m": str(pooled.opened_m - base.opened_m),
                "reusable_m": str(pooled.reusable_m - base.reusable_m),
                "reusable_remnant_value": str((pooled.reusable_m - base.reusable_m) * rate),
                "net_fabric_value": str(
                    ((pooled.opened_m - pooled.reusable_m) - (base.opened_m - base.reusable_m))
                    * rate
                ),
            },
        }


def pooled_cutting_simulation(
    candidates: list[tuple[str, str, Decimal]],
    orders: tuple[OrderDemand, ...],
    end_loss_m: Decimal = Decimal(0),
    remnant_value_per_m: Decimal = Decimal(0),
) -> PooledSimulation:
    """Compare pooled against per-order cutting; pure, no writes.

    ``candidates`` is (roll code, shade lot, free metres) for the
    one fabric and colour every order shares. Rolls too short for
    the smallest effective lay serve no order and never appear.
    """
    if len(orders) < 2:
        raise out_of_range("pooled simulation needs at least two orders", field="pooled_orders")
    if len({order.code for order in orders}) != len(orders):
        raise out_of_range("pooled order codes must be unique", field="pooled_orders")
    for order in orders:
        validate_cutting_inputs(order.lay_length_m, order.lays_required, end_loss_m)
    if not remnant_value_per_m.is_finite() or remnant_value_per_m < 0:
        raise out_of_range(
            "remnant_value_per_m must be finite and not negative", field="remnant_value_per_m"
        )
    boundary = min(order.effective_lay_m(end_loss_m) for order in orders)
    usable = usable_rolls(candidates, boundary)
    # States are (roll, remaining lays per order) and each state
    # tries at most one distribution per remaining-lays combination,
    # so rolls x combinations^2 bounds the exact search's work.
    combinations = 1
    for order in orders:
        combinations *= order.lays_required + 1
    assignment_bound = max(len(usable), 1) * combinations * combinations
    exact_available = len(usable) <= EXACT_ROLL_LIMIT and assignment_bound <= POOLED_EXACT_BOUND
    pooled = (
        _exact_pooled_plan(usable, orders, end_loss_m)
        if exact_available
        else _sequential_plan(usable, orders, end_loss_m, shared_remnants=True)
    )
    return PooledSimulation(
        orders=orders,
        end_loss_m=end_loss_m,
        remnant_value_per_m=remnant_value_per_m,
        per_order=_sequential_plan(usable, orders, end_loss_m, shared_remnants=False),
        pooled=pooled,
        assignment_bound=assignment_bound,
        exact_available=exact_available,
    )
