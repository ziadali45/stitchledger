"""Optimisation arithmetic: assignment, sequencing and packing decisions.

Each calculator takes the stated list behind the decision (task
minutes, carton weights, machine times) and runs the named heuristic
or exact method over it, so the answer can be checked against the
inputs instead of trusting an average. Heuristics say so in their
verdict; the knapsack is exact dynamic programming over grams.
"""

from __future__ import annotations

import math
from decimal import Decimal
from statistics import NormalDist

from stitchledger import validate as v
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
    operators = positive_int(values, "operators")
    if any(task <= 0 for task in tasks):
        raise unusable("out_of_range", "task_minutes entries must be positive")
    loads = [Decimal(0)] * operators
    dealt = [0] * operators
    for task in tasks:
        lightest = min(range(operators), key=lambda slot: loads[slot])
        loads[lightest] += task
        dealt[lightest] += 1
    makespan = max(loads)
    total = sum(tasks, Decimal(0))
    idle = makespan * operators - total
    return {
        "operators": operators,
        "tasks": len(tasks),
        "loads_minutes": ",".join(str(v.quantize(load)) for load in loads),
        "tasks_per_operator": ",".join(str(count) for count in dealt),
        "makespan_minutes": v.quantize(makespan),
        "idle_minutes": v.quantize(idle),
        "balance_efficiency_pct": pct(total, makespan * operators),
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
    capacity = positive(values, "capacity_kg")
    if any(carton <= 0 for carton in cartons):
        raise unusable("out_of_range", "carton_kg entries must be positive")
    overweight = [carton for carton in cartons if carton > capacity]
    if overweight:
        raise unusable(
            "carton_over_capacity", f"{len(overweight)} carton(s) exceed the {capacity} kg capacity"
        )
    pallets: list[Decimal] = []
    counts: list[int] = []
    for carton in cartons:
        for slot, load in enumerate(pallets):
            if load + carton <= capacity:
                pallets[slot] = load + carton
                counts[slot] += 1
                break
        else:
            pallets.append(carton)
            counts.append(1)
    shipped = sum(cartons, Decimal(0))
    return {
        "cartons": len(cartons),
        "pallets": len(pallets),
        "pallet_loads_kg": ",".join(str(v.quantize(load)) for load in pallets),
        "cartons_per_pallet": ",".join(str(count) for count in counts),
        "fill_pct": pct(shipped, capacity * len(pallets)),
        "lightest_pallet_kg": v.quantize(min(pallets)),
        "verdict": "tight" if shipped >= capacity * len(pallets) * Decimal("0.85") else "loose",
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
    capacity = positive_int(values, "capacity_g")
    if capacity > 200_000:
        raise unusable("out_of_range", "capacity_g above 200000 is not planned exactly")
    if any(weight <= 0 for weight in weights):
        raise unusable("out_of_range", "weights_g entries must be positive")
    if items * (capacity + 1) > 2_000_000:
        raise unusable("out_of_range", "exact knapsack table would exceed two million cells")
    table: list[list[int]] = [[0] * (capacity + 1)]
    for item in range(items):
        previous = table[-1]
        row = list(previous)
        for room in range(weights[item], capacity + 1):
            candidate = previous[room - weights[item]] + worth[item]
            if candidate > row[room]:
                row[room] = candidate
        table.append(row)
    chosen: list[int] = []
    room = capacity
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
        "spare_g": capacity - packed_weight,
        "total_value_cents": best[capacity],
        "fill_pct": pct(Decimal(packed_weight), Decimal(capacity)),
        "verdict": "full_value" if len(chosen) == items else "subset_chosen",
    }


@C("demand_mean demand_std margin_cents:i markdown_loss_cents:i")
def newsvendor_quantity(values: Values) -> dict[str, object]:
    """Order quantity for a one-shot style under uncertain demand.

    The critical fractile balances margin on a sold garment against
    markdown loss on an unsold one; the normal quantile at that
    fractile sets the buffer over mean demand. Over-ordering a
    fashion style is priced here before fabric is committed.
    """
    mean = positive(values, "demand_mean")
    std = positive(values, "demand_std")
    margin = Decimal(positive_int(values, "margin_cents"))
    loss = Decimal(positive_int(values, "markdown_loss_cents"))
    fractile = margin / (margin + loss)
    z_score = Decimal(str(NormalDist().inv_cdf(float(fractile))))
    quantity = mean + z_score * std
    if quantity < 0:
        raise unusable("out_of_range", "critical fractile implies a negative order quantity")
    return {
        "critical_fractile": v.quantize(fractile, "0.0001"),
        "service_level_pct": pct(margin, margin + loss),
        "z_score": v.quantize(z_score, "0.0001"),
        "buffer_pieces": v.quantize(z_score * std),
        "order_quantity": v.quantize(quantity),
        "verdict": "order_above_mean" if z_score > 0 else "order_below_mean",
    }


@C("arrivals_per_hour service_minutes inspectors:i")
def erlang_c_wait(values: Values) -> dict[str, object]:
    """Erlang-C waiting risk for final-inspection stations.

    Lots arrive for inspection and queue when every inspector is busy;
    the Erlang-C probability that an arrival waits, and its expected
    wait, decide whether one more inspector pays during peak weeks.
    Utilisation at or above one refuses: the queue never clears.
    """
    arrivals = positive(values, "arrivals_per_hour")
    service = positive(values, "service_minutes")
    inspectors = positive_int(values, "inspectors")
    offered = arrivals * service / Decimal(60)
    utilisation = offered / inspectors
    if utilisation >= 1:
        raise unusable(
            "queue_unstable", f"{inspectors} inspector(s) cannot clear {arrivals} arrivals/hour"
        )
    load = float(offered)
    terms = sum(load**k / math.factorial(k) for k in range(inspectors))
    tail = load**inspectors / math.factorial(inspectors) / (1 - float(utilisation))
    wait_probability = Decimal(str(tail / (terms + tail)))
    expected_wait = wait_probability * service / (inspectors - offered)
    return {
        "offered_load_erlangs": v.quantize(offered, "0.0001"),
        "utilisation_pct": pct(offered, Decimal(inspectors)),
        "wait_probability": v.quantize(wait_probability, "0.0001"),
        "expected_wait_minutes": v.quantize(expected_wait),
        "verdict": "add_inspector" if wait_probability > Decimal("0.5") else "staffing_ok",
    }


@C("shade_delta_e:t")
def shade_sequence(values: Values) -> dict[str, object]:
    """Shade-lot sewing order minimising visible shade jumps.

    Lots are chained nearest-neighbour by delta-E from the first lot,
    so consecutive bundles differ as little as the available lots
    allow. The total jump of the stated order is reported beside the
    chained order, making the saving from resequencing explicit.
    """
    deltas = decimal_list(values, "shade_delta_e")
    if len(deltas) < 2:
        raise unusable("out_of_range", "shade_delta_e needs at least two lots")
    stated_jump = sum(
        (abs(deltas[lot + 1] - deltas[lot]) for lot in range(len(deltas) - 1)), Decimal(0)
    )
    remaining = set(range(1, len(deltas)))
    chained = [0]
    chained_jump = Decimal(0)
    while remaining:
        current = deltas[chained[-1]]
        nearest = min(remaining, key=lambda lot: (abs(deltas[lot] - current), lot))
        chained_jump += abs(deltas[nearest] - current)
        chained.append(nearest)
        remaining.remove(nearest)
    return {
        "lots": len(deltas),
        "stated_order_jump": v.quantize(stated_jump),
        "chained_order": ",".join(str(lot + 1) for lot in chained),
        "chained_jump": v.quantize(chained_jump),
        "jump_saved": v.quantize(stated_jump - chained_jump),
        "verdict": "resequence" if chained_jump < stated_jump else "order_ok",
    }


@C("size_ratios:t total_pieces:i")
def size_curve_allocation(values: Values) -> dict[str, object]:
    """Largest-remainder split of an order quantity across sizes.

    Exact shares rarely land on whole garments; flooring every size
    then dealing the leftover pieces to the largest fractional parts
    keeps the total exact and each size within one piece of its
    ratio share, which is what the cutting lay is built from.
    """
    ratios = decimal_list(values, "size_ratios")
    total_pieces = positive_int(values, "total_pieces")
    ratio_sum = sum(ratios, Decimal(0))
    if ratio_sum <= 0 or any(ratio < 0 for ratio in ratios):
        raise unusable("out_of_range", "size_ratios must be non-negative with a positive sum")
    exact = [ratio * total_pieces / ratio_sum for ratio in ratios]
    allocated = [int(share) for share in exact]
    leftover = total_pieces - sum(allocated)
    by_remainder = sorted(
        range(len(ratios)), key=lambda slot: exact[slot] - allocated[slot], reverse=True
    )
    for slot in by_remainder[:leftover]:
        allocated[slot] += 1
    drift = max(
        (abs(Decimal(allocated[slot]) - exact[slot]) for slot in range(len(ratios))),
        default=Decimal(0),
    )
    return {
        "sizes": len(ratios),
        "allocated_pieces": ",".join(str(pieces) for pieces in allocated),
        "total_pieces": sum(allocated),
        "max_drift_pieces": v.quantize(drift, "0.0001"),
        "verdict": "exact_total" if sum(allocated) == total_pieces else "drift",
    }


OPTIMISATION_CALCS: tuple[Calc, ...] = C.calcs
