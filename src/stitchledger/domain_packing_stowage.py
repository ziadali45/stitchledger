"""Container stowage heuristic: placing packed cartons into containers.

Cartons carry no dimensions, so each occupies the stated carton
volume; placement respects container volume, payload and an optional
per-container carton cap. First-fit decreasing on dominant
utilisation is improved by a bounded relocate/swap local search that
empties containers, then weight is balanced across containers. The
per-order packing boards that expose it live in domain_packing.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import Payload


@dataclass(frozen=True)
class StowCarton:
    """One packed carton as the stowage heuristic sees it.

    Cartons carry no dimensions, so every carton occupies the stated
    ``carton_cbm``; weight is the declared gross weight, with zero
    meaning unweighed (placed by volume and slots only, and named).
    """

    code: str
    pieces: int
    weight_kg: Decimal
    weighed: bool


@dataclass(frozen=True)
class StowCaps:
    """Container/pallet capacities every placement must respect."""

    carton_cbm: Decimal
    container_cbm: Decimal
    payload_kg: Decimal
    slot_cap: int  # cartons per container/pallet; 0 means no slot cap

    def fits(self, load: list[StowCarton], carton: StowCarton) -> bool:
        if self.slot_cap and len(load) >= self.slot_cap:
            return False
        if Decimal(len(load) + 1) * self.carton_cbm > self.container_cbm:
            return False
        return sum(item.weight_kg for item in load) + carton.weight_kg <= self.payload_kg


def bin_weight(load: list[StowCarton]) -> Decimal:
    return sum((item.weight_kg for item in load), Decimal(0))


def _first_fit_decreasing(
    cartons: list[StowCarton], caps: StowCaps, container_cap: int
) -> tuple[list[list[StowCarton]], list[StowCarton]]:
    """First-fit decreasing on dominant utilisation.

    Cartons sort by whichever of payload or volume share is larger
    (volume is uniform here, so heavy cartons lead) and each takes
    the earliest container it fits, opening a new one only while the
    container cap allows. The heuristic is not optimal in general;
    the caller reports the gap to the capacity lower bound.
    """
    volume_share = caps.carton_cbm / caps.container_cbm
    ordered = sorted(
        cartons, key=lambda item: (-max(item.weight_kg / caps.payload_kg, volume_share), item.code)
    )
    bins: list[list[StowCarton]] = []
    unplaced: list[StowCarton] = []
    for carton in ordered:
        for load in bins:
            if caps.fits(load, carton):
                load.append(carton)
                break
        else:
            if not container_cap or len(bins) < container_cap:
                bins.append([carton])
            else:
                unplaced.append(carton)
    return bins, unplaced


def _empty_container(
    bins: list[list[StowCarton]], target: int, caps: StowCaps, budget: int = 4000
) -> list[list[StowCarton]] | None:
    """Bounded relocate/swap search that empties one container.

    Plain relocation cannot empty the last container first-fit
    opened (its cartons fitted nowhere earlier, and earlier loads
    only grew), so the search also swaps target cartons with
    different-weight cartons elsewhere, unlocking later relocations.
    Depth and node budget bound the search; exhausting either leaves
    the plan unchanged rather than claiming an improvement.
    """
    by_code = {item.code: item for load in bins for item in load}
    start = tuple(tuple(sorted(item.code for item in load)) for load in bins)
    seen = {start}
    stack: list[tuple[tuple[tuple[str, ...], ...], int]] = [(start, 0)]
    expansions = 0
    while stack:
        state, depth = stack.pop()
        if not state[target]:
            return [
                [by_code[code] for code in load]
                for index, load in enumerate(state)
                if index != target
            ]
        if depth >= 12 or expansions >= budget:
            continue
        expansions += 1
        loads = [[by_code[code] for code in load] for load in state]
        for code in state[target]:
            carton = by_code[code]
            for index, load in enumerate(loads):
                if index == target:
                    continue
                moves: list[tuple[tuple[str, ...], ...]] = []
                if caps.fits(load, carton):
                    moved = [list(part) for part in state]
                    moved[target].remove(code)
                    moved[index] = sorted([*moved[index], code])
                    moves.append(tuple(tuple(part) for part in moved))
                for other in load:
                    # Equal-weight swaps change nothing the capacities
                    # can see; heavier-for-lighter swaps are the ones
                    # that can unlock a later relocation.
                    if other.weight_kg == carton.weight_kg:
                        continue
                    swapped_load = [item for item in load if item.code != other.code]
                    if not caps.fits(swapped_load, carton):
                        continue
                    moved = [list(part) for part in state]
                    moved[target] = sorted(
                        [item for item in moved[target] if item != code] + [other.code]
                    )
                    moved[index] = sorted(
                        [item for item in moved[index] if item != other.code] + [code]
                    )
                    moves.append(tuple(tuple(part) for part in moved))
                for move in moves:
                    if move not in seen:
                        seen.add(move)
                        stack.append((move, depth + 1))
    return None


def _balance_bins(bins: list[list[StowCarton]], caps: StowCaps) -> None:
    """Move/swap between heaviest and lightest while spread shrinks.

    Container count never changes and every candidate respects the
    capacities; a step is taken only on a strictly smaller weight
    spread, so the pass terminates and never unbalances the plan.
    Ties break on carton codes, keeping the result deterministic.
    """
    for _ in range(4 * sum(len(load) for load in bins) + 10):
        if len(bins) < 2:
            return
        weights = [bin_weight(load) for load in bins]
        heavy = max(range(len(bins)), key=lambda index: (weights[index], -index))
        light = min(range(len(bins)), key=lambda index: (weights[index], index))
        spread = weights[heavy] - weights[light]
        if spread == 0:
            return
        best: tuple[Decimal, str, str, StowCarton, StowCarton | None] | None = None
        for carton in bins[heavy]:
            candidates: list[tuple[StowCarton, StowCarton | None]] = [(carton, None)]
            candidates += [(carton, other) for other in bins[light]]
            for moving, swapped in candidates:
                if swapped is None and len(bins[heavy]) == 1:
                    continue
                heavy_after = weights[heavy] - moving.weight_kg
                light_after = weights[light] + moving.weight_kg
                if swapped is not None:
                    heavy_after += swapped.weight_kg
                    light_after -= swapped.weight_kg
                if heavy_after > caps.payload_kg or light_after > caps.payload_kg:
                    continue
                if swapped is None and not caps.fits(bins[light], moving):
                    continue
                # Other containers bound the new spread too.
                others = [
                    weight for index, weight in enumerate(weights) if index not in (heavy, light)
                ]
                new_spread = max([heavy_after, light_after, *others]) - min(
                    [heavy_after, light_after, *others]
                )
                key = (new_spread, moving.code, swapped.code if swapped else "")
                if new_spread < spread and (best is None or key < best[:3]):
                    best = (*key, moving, swapped)
        if best is None:
            return
        _, _, _, moving, swapped = best
        bins[heavy].remove(moving)
        bins[light].append(moving)
        if swapped is not None:
            bins[light].remove(swapped)
            bins[heavy].append(swapped)


def stowage_plan(
    cartons: list[StowCarton], caps: StowCaps, container_cap: int
) -> dict[str, object]:
    """Loading plan: first-fit decreasing, local search, balancing."""
    placeable = [item for item in cartons if item.weight_kg <= caps.payload_kg]
    unplaced: list[Payload] = [
        {
            "carton": item.code,
            "reason": "exceeds_payload",
            "gross_kg": str(v.quantize(item.weight_kg, "0.001")),
        }
        for item in cartons
        if item.weight_kg > caps.payload_kg
    ]
    bins, overflow = _first_fit_decreasing(placeable, caps, container_cap)
    ffd_containers = len(bins)
    # Emptying a container can free cap room for overflow cartons,
    # so improvement and placement alternate while either progresses.
    for _ in range(len(placeable) + 1):
        improved = False
        # The search copies whole states, so it runs only on modest
        # plans and tries the four least-full containers as targets;
        # larger plans keep the first-fit result, gap still reported.
        while len(bins) > 1 and len(placeable) <= 200:
            targets = sorted(
                range(len(bins)),
                key=lambda index: (len(bins[index]), bin_weight(bins[index]), index),
            )[:4]
            emptied = None
            for target in targets:
                emptied = _empty_container(bins, target, caps)
                if emptied is not None:
                    break
            if emptied is None:
                break
            bins = emptied
            improved = True
        if not overflow:
            break
        placed_retry = False
        still_out: list[StowCarton] = []
        for carton in overflow:
            for load in bins:
                if caps.fits(load, carton):
                    load.append(carton)
                    placed_retry = True
                    break
            else:
                if len(bins) < container_cap:
                    bins.append([carton])
                    placed_retry = True
                else:
                    still_out.append(carton)
        overflow = still_out
        if not placed_retry and not improved:
            break
    unplaced += [
        {
            "carton": item.code,
            "reason": "container_cap_reached",
            "gross_kg": str(v.quantize(item.weight_kg, "0.001")),
        }
        for item in sorted(overflow, key=lambda item: item.code)
    ]
    _balance_bins(bins, caps)
    placed = [item for load in bins for item in load]
    weights = [bin_weight(load) for load in bins]
    lower_bound = 0
    if placed:
        bounds = [
            math.ceil(bin_weight(placed) / caps.payload_kg),
            math.ceil(Decimal(len(placed)) * caps.carton_cbm / caps.container_cbm),
        ]
        if caps.slot_cap:
            bounds.append(math.ceil(len(placed) / caps.slot_cap))
        lower_bound = max(bounds)
    rows: list[Payload] = []
    for index, load in enumerate(bins, start=1):
        weight = bin_weight(load)
        volume = Decimal(len(load)) * caps.carton_cbm
        rows.append(
            {
                "container": index,
                "cartons": sorted(item.code for item in load),
                "carton_count": len(load),
                "pieces": sum(item.pieces for item in load),
                "gross_kg": str(v.quantize(weight, "0.001")),
                "weight_utilisation_pct": str(v.quantize(weight * 100 / caps.payload_kg)),
                "volume_cbm": str(v.quantize(volume, "0.001")),
                "volume_utilisation_pct": str(v.quantize(volume * 100 / caps.container_cbm)),
            }
        )
    mean_weight = bin_weight(placed) / len(bins) if bins else Decimal(0)
    spread = max(weights) - min(weights) if weights else Decimal(0)
    return {
        "heuristic": "first_fit_decreasing+relocate_swap_local_search+balance_moves",
        "container_cap": container_cap or None,
        "cartons_per_container_cap": caps.slot_cap or None,
        "ffd_containers": ffd_containers,
        "containers_used": len(bins),
        "lower_bound_containers": lower_bound,
        "optimality_gap_containers": len(bins) - lower_bound,
        "placed_cartons": len(placed),
        "unplaced_cartons": unplaced,
        "unweighed_cartons": sorted(item.code for item in cartons if not item.weighed),
        "weight_balance": {
            "heaviest_kg": str(v.quantize(max(weights), "0.001")) if weights else None,
            "lightest_kg": str(v.quantize(min(weights), "0.001")) if weights else None,
            "mean_kg": str(v.quantize(mean_weight, "0.001")) if bins else None,
            "spread_kg": str(v.quantize(spread, "0.001")),
            "spread_pct_of_mean": str(v.quantize(spread * 100 / mean_weight))
            if mean_weight
            else "0.00",
        },
        "mean_weight_utilisation_pct": str(
            v.quantize(bin_weight(placed) * 100 / (caps.payload_kg * len(bins)))
        )
        if bins
        else "0.00",
        "mean_volume_utilisation_pct": str(
            v.quantize(
                Decimal(len(placed)) * caps.carton_cbm * 100 / (caps.container_cbm * len(bins))
            )
        )
        if bins
        else "0.00",
        "stowage_rows": rows,
    }
