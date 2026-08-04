"""Packing plans over live orders: mixed cartons, weights, containers.

The mixed-carton plan runs the exact ratio-plus-solid solver per
colour over the order's size matrix, because cartons do not mix
colours. Without a stated ratio it derives one from the matrix
proportions reduced by their greatest common divisor, which is the
ratio the buyer effectively ordered. Weight audit compares declared
carton gross weights with the estimate from garment weight and tare,
so a mis-declared carton shows before the forwarder weighs it.
Container load judges packed cartons against volume and payload,
whichever binds first.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_packing import pack_sizes, ratio_contents, stowage_fields
from stitchledger.domain_grading import parse_ratio_spec
from stitchledger.errors import refuse
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_decimal, row_int


def _derived_ratio(sizes: dict[str, int]) -> dict[str, int]:
    """Matrix proportions reduced by gcd: the ratio actually ordered."""
    divisor = 0
    for qty in sizes.values():
        divisor = math.gcd(divisor, qty)
    if divisor <= 1:
        return dict(sizes)
    return {size: qty // divisor for size, qty in sizes.items()}


def mixed_carton_plan(
    session: Session, po_id: int, *, pieces_per_carton: int = 24, ratio_spec: str = ""
) -> BoardResult:
    """Fewest ratio-plus-solid cartons per colour for one order."""
    per_carton = v.positive_int(pieces_per_carton, "pieces_per_carton")
    mixed_carton_order = fetch_record(session, "purchase-order", po_id)
    matrix = session.fetchall( "SELECT colour, size, SUM(quantity) AS qty FROM po_lines"
        " WHERE po_id = :po_id GROUP BY colour, size ORDER BY colour, size",
        {"po_id": po_id},
    )
    if not matrix:
        refuse("no_matrix", f"purchase order {mixed_carton_order['code']} has no size matrix")
    stated_ratio = dict(parse_ratio_spec(ratio_spec)) if ratio_spec.strip() else None
    by_colour: dict[str, dict[str, int]] = {}
    for line in matrix:
        by_colour.setdefault(str(line["colour"]), {})[str(line["size"])] = row_int(line, "qty")
    mixed_carton_rows: list[Payload] = []
    total_cartons = solid_only = total_pieces = part_cartons = 0
    for colour in sorted(by_colour):
        sizes = by_colour[colour]
        ratio = stated_ratio if stated_ratio is not None else _derived_ratio(sizes)
        unknown = sorted(set(ratio) - set(sizes))
        if unknown:
            refuse("ratio_size_unknown",
                f"ratio names sizes {unknown} absent from colour {colour}",
                colour=colour,
                sizes=unknown,
            )
        plan = pack_sizes(sizes, ratio, per_carton)
        total_cartons += plan.total_cartons
        solid_only += plan.solid_only_cartons
        total_pieces += plan.pieces
        part_cartons += plan.part_cartons
        mixed_carton_rows.append(
            {
                "colour": colour,
                "sizes": sizes,
                "ratio": ratio,
                "ratio_carton_contents": ratio_contents(ratio, per_carton),
                **plan.payload(),
            }
        )
    fill = (
        Decimal(total_pieces * 100) / Decimal(total_cartons * per_carton)
        if total_cartons
        else Decimal(0)
    )
    return ("saving" if total_cartons < solid_only else "solid_only_optimal"), {
        "po": mixed_carton_order["code"],
        "pieces_per_carton": per_carton,
        "ratio_source": "stated" if stated_ratio is not None else "derived_from_matrix",
        "colours": len(mixed_carton_rows),
        "pieces": total_pieces,
        "total_cartons": total_cartons,
        "solid_only_cartons": solid_only,
        "cartons_saved": solid_only - total_cartons,
        "part_cartons": part_cartons,
        "fill_pct": str(v.quantize(fill)),
        "rows": mixed_carton_rows,
    }


def carton_weight_plan(session: Session, po_id: int, *,
    garment_weight_kg: str,
    carton_tare_kg: str = "0.5",
    max_carton_kg: str = "25",
    variance_tolerance_pct: str = "5") -> BoardResult:
    """Declared carton weights audited against garment-weight estimates."""
    garment = v.decimal_range(garment_weight_kg, "garment_weight_kg", "0.001", "10")
    tare = v.decimal_range(carton_tare_kg, "carton_tare_kg", "0", "10", allow_zero=True)
    carton_weight_limit = v.decimal_range(max_carton_kg, "max_carton_kg", "0.1", "1000")
    tolerance = v.decimal_range(
        variance_tolerance_pct, "variance_tolerance_pct", "0", "100", allow_zero=True
    )
    carton_weight_order = fetch_record(session, "purchase-order", po_id)
    carton_weight_cartons = session.fetchall(
        "SELECT code, colour, quantity, gross_weight_kg, status FROM cartons"
        " WHERE po_id = :po_id AND status != 'held' ORDER BY code",
        {"po_id": po_id},
    )
    if not carton_weight_cartons:
        refuse("no_cartons", f"purchase order {carton_weight_order['code']} has no packed cartons")
    carton_weight_rows: list[Payload] = []
    overweight: list[str] = []
    variance_flags: list[str] = []
    undeclared: list[str] = []
    total_pieces = 0
    total_declared = Decimal(0)
    for carton in carton_weight_cartons:
        carton_weight_pieces = row_int(carton, "quantity")
        total_pieces += carton_weight_pieces
        estimate = Decimal(carton_weight_pieces) * garment + tare
        declared = carton["gross_weight_kg"]
        # A packed carton cannot weigh nothing: 0 means undeclared,
        # whether the column stored NULL or its numeric default.
        if declared is None or row_decimal(carton, "gross_weight_kg") == 0:
            undeclared.append(str(carton["code"]))
            declared_text = None
            variance_pct = None
            carton_weight_state = "undeclared"
        else:
            declared_kg = row_decimal(carton, "gross_weight_kg")
            total_declared += declared_kg
            declared_text = str(v.quantize(declared_kg, "0.001"))
            variance_pct = str(v.quantize(abs(declared_kg - estimate) * 100 / estimate))
            if declared_kg > carton_weight_limit:
                overweight.append(str(carton["code"]))
                carton_weight_state = "overweight"
            elif abs(declared_kg - estimate) * 100 / estimate > tolerance:
                variance_flags.append(str(carton["code"]))
                carton_weight_state = "variance"
            else:
                carton_weight_state = "ok"
        carton_weight_rows.append(
            {
                "carton": carton["code"],
                "colour": carton["colour"],
                "pieces": carton_weight_pieces,
                "estimated_kg": str(v.quantize(estimate, "0.001")),
                "declared_kg": declared_text,
                "variance_pct": variance_pct,
                "state": carton_weight_state,
            }
        )
    if overweight:
        carton_weight_verdict = "overweight_present"
    elif variance_flags or undeclared:
        carton_weight_verdict = "variance_present"
    else:
        carton_weight_verdict = "weights_ok"
    return carton_weight_verdict, {
        "po": carton_weight_order["code"],
        "cartons": len(carton_weight_cartons),
        "pieces": total_pieces,
        "max_carton_kg": str(v.quantize(carton_weight_limit, "0.001")),
        "total_declared_kg": str(v.quantize(total_declared, "0.001")),
        "overweight_cartons": overweight,
        "variance_cartons": variance_flags,
        "undeclared_cartons": undeclared,
        "rows": carton_weight_rows,
    }


@dataclass(frozen=True)
class _StowCarton:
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
class _StowCaps:
    """Container/pallet capacities every placement must respect."""

    carton_cbm: Decimal
    container_cbm: Decimal
    payload_kg: Decimal
    slot_cap: int  # cartons per container/pallet; 0 means no slot cap

    def fits(self, load: list[_StowCarton], carton: _StowCarton) -> bool:
        if self.slot_cap and len(load) >= self.slot_cap:
            return False
        if Decimal(len(load) + 1) * self.carton_cbm > self.container_cbm:
            return False
        return sum(item.weight_kg for item in load) + carton.weight_kg <= self.payload_kg


def _bin_weight(load: list[_StowCarton]) -> Decimal:
    return sum((item.weight_kg for item in load), Decimal(0))


def _first_fit_decreasing(
    cartons: list[_StowCarton], caps: _StowCaps, container_cap: int
) -> tuple[list[list[_StowCarton]], list[_StowCarton]]:
    """First-fit decreasing on dominant utilisation.

    Cartons sort by whichever of payload or volume share is larger
    (volume is uniform here, so heavy cartons lead) and each takes
    the earliest container it fits, opening a new one only while the
    container cap allows. The heuristic is not optimal in general;
    the caller reports the gap to the capacity lower bound.
    """
    volume_share = caps.carton_cbm / caps.container_cbm
    ordered = sorted(
        cartons,
        key=lambda item: (-max(item.weight_kg / caps.payload_kg, volume_share), item.code),
    )
    bins: list[list[_StowCarton]] = []
    unplaced: list[_StowCarton] = []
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
    bins: list[list[_StowCarton]], target: int, caps: _StowCaps, budget: int = 4000
) -> list[list[_StowCarton]] | None:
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
            return [[by_code[code] for code in load] for index, load in enumerate(state)
                    if index != target]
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


def _balance_bins(bins: list[list[_StowCarton]], caps: _StowCaps) -> None:
    """Move/swap between heaviest and lightest while spread shrinks.

    Container count never changes and every candidate respects the
    capacities; a step is taken only on a strictly smaller weight
    spread, so the pass terminates and never unbalances the plan.
    Ties break on carton codes, keeping the result deterministic.
    """
    for _ in range(4 * sum(len(load) for load in bins) + 10):
        if len(bins) < 2:
            return
        weights = [_bin_weight(load) for load in bins]
        heavy = max(range(len(bins)), key=lambda index: (weights[index], -index))
        light = min(range(len(bins)), key=lambda index: (weights[index], index))
        spread = weights[heavy] - weights[light]
        if spread == 0:
            return
        best: tuple[Decimal, str, str, _StowCarton, _StowCarton | None] | None = None
        for carton in bins[heavy]:
            candidates: list[tuple[_StowCarton, _StowCarton | None]] = [(carton, None)]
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
                others = [weight for index, weight in enumerate(weights)
                          if index not in (heavy, light)]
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


def _stowage_plan(
    cartons: list[_StowCarton], caps: _StowCaps, container_cap: int
) -> dict[str, object]:
    """Loading plan: first-fit decreasing, local search, balancing."""
    placeable = [item for item in cartons if item.weight_kg <= caps.payload_kg]
    unplaced: list[Payload] = [
        {"carton": item.code, "reason": "exceeds_payload",
         "gross_kg": str(v.quantize(item.weight_kg, "0.001"))}
        for item in cartons if item.weight_kg > caps.payload_kg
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
                key=lambda index: (len(bins[index]), _bin_weight(bins[index]), index),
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
        still_out: list[_StowCarton] = []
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
        {"carton": item.code, "reason": "container_cap_reached",
         "gross_kg": str(v.quantize(item.weight_kg, "0.001"))}
        for item in sorted(overflow, key=lambda item: item.code)
    ]
    _balance_bins(bins, caps)
    placed = [item for load in bins for item in load]
    weights = [_bin_weight(load) for load in bins]
    lower_bound = 0
    if placed:
        bounds = [
            math.ceil(_bin_weight(placed) / caps.payload_kg),
            math.ceil(Decimal(len(placed)) * caps.carton_cbm / caps.container_cbm),
        ]
        if caps.slot_cap:
            bounds.append(math.ceil(len(placed) / caps.slot_cap))
        lower_bound = max(bounds)
    rows: list[Payload] = []
    for index, load in enumerate(bins, start=1):
        weight = _bin_weight(load)
        volume = Decimal(len(load)) * caps.carton_cbm
        rows.append({
            "container": index,
            "cartons": sorted(item.code for item in load),
            "carton_count": len(load),
            "pieces": sum(item.pieces for item in load),
            "gross_kg": str(v.quantize(weight, "0.001")),
            "weight_utilisation_pct": str(v.quantize(weight * 100 / caps.payload_kg)),
            "volume_cbm": str(v.quantize(volume, "0.001")),
            "volume_utilisation_pct": str(v.quantize(volume * 100 / caps.container_cbm)),
        })
    mean_weight = _bin_weight(placed) / len(bins) if bins else Decimal(0)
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
            if mean_weight else "0.00",
        },
        "mean_weight_utilisation_pct": str(v.quantize(
            _bin_weight(placed) * 100 / (caps.payload_kg * len(bins)))) if bins else "0.00",
        "mean_volume_utilisation_pct": str(v.quantize(
            Decimal(len(placed)) * caps.carton_cbm * 100 / (caps.container_cbm * len(bins))
        )) if bins else "0.00",
        "stowage_rows": rows,
    }


def container_load_plan(session: Session, po_id: int, *,
    carton_cbm: str,
    container_cbm: str = "67",
    max_payload_kg: str = "28000",
    max_containers: int = 0,
    max_cartons_per_container: int = 0) -> BoardResult:
    """Containers for an order's packed cartons, with a stowage plan.

    The aggregate fields judge volume against payload on the average
    carton, whichever binds first. The stowage plan then places each
    carton by its declared weight under the same capacities, plus
    optional container and per-container carton caps (0 = uncapped),
    minimising containers by first-fit decreasing with a bounded
    relocate/swap local search, then balancing weight across
    containers. It writes nothing; unplaced and unweighed cartons
    are named rather than silently dropped or assumed weighed.
    """
    carton_volume = v.decimal_range(carton_cbm, "carton_cbm", "0.001", "10")
    container_volume = v.decimal_range(container_cbm, "container_cbm", "1", "200")
    payload = v.decimal_range(max_payload_kg, "max_payload_kg", "10", "100000")
    container_cap = v.nonnegative_int(max_containers, "max_containers", high=100000)
    slot_cap = v.nonnegative_int(
        max_cartons_per_container, "max_cartons_per_container", high=100000
    )
    container_load_order = fetch_record(session, "purchase-order", po_id)
    carton_rows = session.fetchall(
        "SELECT code, quantity, gross_weight_kg FROM cartons"
        " WHERE po_id = :po_id AND status != 'held' ORDER BY code",
        {"po_id": po_id},
    )
    if not carton_rows:
        refuse("no_cartons", f"purchase order {container_load_order['code']} has no packed cartons")
    cartons = []
    for row in carton_rows:
        declared = row["gross_weight_kg"]
        weighed = declared is not None and row_decimal(row, "gross_weight_kg") != 0
        cartons.append(_StowCarton(
            code=str(row["code"]),
            pieces=row_int(row, "quantity"),
            weight_kg=row_decimal(row, "gross_weight_kg") if weighed else Decimal(0),
            weighed=weighed,
        ))
    gross_kg = _bin_weight(cartons)
    unweighed = sum(1 for item in cartons if not item.weighed)
    by_volume = int(container_volume / carton_volume)
    average_kg = gross_kg / len(cartons) if gross_kg else Decimal(0)
    by_weight = int(payload / average_kg) if average_kg else by_volume
    fields = stowage_fields(len(cartons), by_volume, by_weight)
    if fields is None:
        refuse("carton_exceeds_container", "one carton exceeds the container volume or payload")
    fields["last_container_fill_pct"] = str(fields["last_container_fill_pct"])
    plan = _stowage_plan(
        cartons,
        _StowCaps(carton_volume, container_volume, payload, slot_cap),
        container_cap,
    )
    if plan["unplaced_cartons"]:
        verdict = "unplaced_present"
    elif unweighed:
        verdict = "unweighed_present"
    else:
        verdict = "planned"
    return verdict, {
        "po": container_load_order["code"],
        "cartons": len(cartons),
        "pieces": sum(item.pieces for item in cartons),
        "gross_kg": str(v.quantize(gross_kg, "0.001")),
        "unweighed_cartons": unweighed,
        **fields,
        "total_cbm": str(v.quantize(Decimal(len(cartons)) * carton_volume, "0.001")),
        "stowage": plan,
    }
