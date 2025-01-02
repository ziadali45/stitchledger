"""Optimisation arithmetic: assignment, sequencing and packing decisions.

Each calculator takes the stated list behind the decision (task
minutes, carton weights, machine times) and runs the named heuristic
or exact method over it, so the answer can be checked against the
inputs instead of trusting an average. Heuristics say so in their
verdict; the knapsack is exact dynamic programming over grams.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_service_models import SERVICE_MODEL_CALCS
from stitchledger.engine import (
    Calc,
    Values,
    decimal_list,
    grouped,
    int_list,
    paired_lengths,
    pct,
    positive,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("planning")


@C("task_minutes:t operators:i")
def lpt_balance(values: Values) -> dict[str, object]:
    """Longest-processing-time assignment of operations to operators.

    Operations are dealt largest first onto the currently lightest
    operator, the classic LPT rule whose makespan is within 4/3 of
    optimal. The load spread is the balance loss the line will feel
    as waiting at the bottleneck station.
    """
    tasks = sorted(decimal_list(values, "task_minutes"), reverse=True)
    lpt_balance_operators = positive_int(values, "operators")
    if any(task <= 0 for task in tasks):
        raise unusable("out_of_range", "task_minutes entries must be positive")
    loads = [Decimal(0)] * lpt_balance_operators
    dealt = [0] * lpt_balance_operators
    for task in tasks:
        lightest = min(range(lpt_balance_operators), key=lambda slot: loads[slot])
        loads[lightest] += task
        dealt[lightest] += 1
    makespan = max(loads)
    lpt_balance_total = sum(tasks, Decimal(0))
    idle = makespan * lpt_balance_operators - lpt_balance_total
    return {
        "operators": lpt_balance_operators,
        "tasks": len(tasks),
        "loads_minutes": ",".join(str(v.quantize(lpt_balance_load)) for lpt_balance_load in loads),
        "tasks_per_operator": ",".join(str(count) for count in dealt),
        "makespan_minutes": v.quantize(makespan),
        "idle_minutes": v.quantize(idle),
        "balance_efficiency_pct": pct(lpt_balance_total, makespan * lpt_balance_operators),
        "verdict": "balanced" if idle <= makespan / 10 else "rebalance",
    }


@C("cutting_minutes:t sewing_minutes:t")
def johnson_sequence(values: Values) -> dict[str, object]:
    """Johnson-rule order for lots through cutting then sewing.

    Lots whose cutting time is the shorter go first in cutting order,
    the rest follow in reverse sewing order; that sequence minimises
    the two-machine flow-shop makespan. The makespan is simulated
    exactly so a planner can price the idle sewing time it leaves.
    """
    cutting = decimal_list(values, "cutting_minutes")
    sewing = decimal_list(values, "sewing_minutes")
    lots = paired_lengths(cutting, sewing, "cutting_minutes/sewing_minutes")
    if any(minutes <= 0 for minutes in cutting + sewing):
        raise unusable("out_of_range", "machine minutes must be positive")
    front = sorted(
        (lot for lot in range(lots) if cutting[lot] <= sewing[lot]), key=lambda lot: cutting[lot]
    )
    back = sorted(
        (lot for lot in range(lots) if cutting[lot] > sewing[lot]),
        key=lambda lot: sewing[lot],
        reverse=True,
    )
    order = front + back
    cutter_free = Decimal(0)
    sewer_free = Decimal(0)
    sewing_idle = Decimal(0)
    for lot in order:
        cutter_free += cutting[lot]
        if sewer_free < cutter_free:
            sewing_idle += cutter_free - sewer_free
            sewer_free = cutter_free
        sewer_free += sewing[lot]
    return {
        "lots": lots,
        "sequence": ",".join(str(lot + 1) for lot in order),
        "makespan_minutes": v.quantize(sewer_free),
        "sewing_idle_minutes": v.quantize(sewing_idle),
        "cutting_total_minutes": v.quantize(sum(cutting, Decimal(0))),
        "sewing_total_minutes": v.quantize(sum(sewing, Decimal(0))),
        "verdict": "sewing_starved" if sewing_idle > sewer_free / 5 else "flow_ok",
    }


@C("carton_kg:t capacity_kg")
def first_fit_decreasing(values: Values) -> dict[str, object]:
    """First-fit-decreasing pallet or container loading by weight.

    Cartons are placed heaviest first into the first pallet with room,
    which bounds the pallet count near optimal for weight-only loads.
    A carton heavier than capacity refuses instead of being silently
    split across pallets it cannot physically join.
    """
    cartons = sorted(decimal_list(values, "carton_kg"), reverse=True)
    first_fit_capacity = positive(values, "capacity_kg")
    if any(carton <= 0 for carton in cartons):
        raise unusable("out_of_range", "carton_kg entries must be positive")
    overweight = [carton for carton in cartons if carton > first_fit_capacity]
    if overweight:
        raise unusable(
            "carton_over_capacity",
            f"{len(overweight)} carton(s) exceed the {first_fit_capacity} kg capacity",
        )
    pallets: list[Decimal] = []
    counts: list[int] = []
    for carton in cartons:
        for slot, first_fit_load in enumerate(pallets):
            if first_fit_load + carton <= first_fit_capacity:
                pallets[slot] = first_fit_load + carton
                counts[slot] += 1
                break
        else:
            pallets.append(carton)
            counts.append(1)
    shipped = sum(cartons, Decimal(0))
    return {
        "cartons": len(cartons),
        "pallets": len(pallets),
        "pallet_loads_kg": ",".join(str(v.quantize(first_fit_load)) for first_fit_load in pallets),
        "cartons_per_pallet": ",".join(str(count) for count in counts),
        "fill_pct": pct(shipped, first_fit_capacity * len(pallets)),
        "lightest_pallet_kg": v.quantize(min(pallets)),
        "verdict": "tight"
        if shipped >= first_fit_capacity * len(pallets) * Decimal("0.85")
        else "loose",
    }


@C("weights_g:t values_cents:t capacity_g:i")
def knapsack_carton(values: Values) -> dict[str, object]:
    """Exact best-value carton fill under a gram capacity.

    Dynamic programming over whole grams picks the subset of candidate
    pieces with the highest total value that fits, for sample cartons
    and courier parcels where one more piece must earn its weight.
    The chosen positions are named so the packer can follow the plan.
    """
    weights = int_list(values, "weights_g")
    worth = int_list(values, "values_cents")
    items = paired_lengths(weights, worth, "weights_g/values_cents")
    knapsack_carton_capacity = positive_int(values, "capacity_g")
    if knapsack_carton_capacity > 200_000:
        raise unusable("out_of_range", "capacity_g above 200000 is not planned exactly")
    if any(weight <= 0 for weight in weights):
        raise unusable("out_of_range", "weights_g entries must be positive")
    if items * (knapsack_carton_capacity + 1) > 2_000_000:
        raise unusable("out_of_range", "exact knapsack table would exceed two million cells")
    table: list[list[int]] = [[0] * (knapsack_carton_capacity + 1)]
    for item in range(items):
        previous = table[-1]
        knapsack_carton_row = list(previous)
        for room in range(weights[item], knapsack_carton_capacity + 1):
            candidate = previous[room - weights[item]] + worth[item]
            if candidate > knapsack_carton_row[room]:
                knapsack_carton_row[room] = candidate
        table.append(knapsack_carton_row)
    chosen: list[int] = []
    room = knapsack_carton_capacity
    for item in range(items, 0, -1):
        if table[item][room] != table[item - 1][room]:
            chosen.append(item)
            room -= weights[item - 1]
    chosen.reverse()
    best = table[-1]
    packed_weight = sum(weights[item - 1] for item in chosen)
    return {
        "items": items,
        "chosen": ",".join(str(item) for item in chosen),
        "packed_items": len(chosen),
        "packed_weight_g": packed_weight,
        "spare_g": knapsack_carton_capacity - packed_weight,
        "total_value_cents": best[knapsack_carton_capacity],
        "fill_pct": pct(Decimal(packed_weight), Decimal(knapsack_carton_capacity)),
        "verdict": "full_value" if len(chosen) == items else "subset_chosen",
    }


OPTIMISATION_CALCS: tuple[Calc, ...] = C.calcs + SERVICE_MODEL_CALCS
