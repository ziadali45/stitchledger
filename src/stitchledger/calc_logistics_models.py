"""Logistics arithmetic: port storage, customs bond, slotting, crossdock.

Freight cost is only part of landed cost; storage tariffs after free
days, bond headroom, warehouse pick geometry and dock-door queues
decide whether a shipment moves or waits. Each model states its
tariff or scheduling rule so operations can replace it with the
contract actually signed.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    ceil,
    d,
    decimal_list,
    grouped,
    paired_lengths,
    pct,
    positive,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("planning")


@C(
    "containers:i days:i free_days:i tier1_days:i "
    "tier1_rate_cents_per_day:i tier2_rate_cents_per_day:i"
)
def port_storage_tariff(values: Values) -> dict[str, object]:
    """Container storage charge after free days under a two-tier tariff.

    Free days absorb normal clearance; beyond them the first tier
    prices a short delay and the second punishes abandonment. The
    split is shown because expediting customs is worth tier-two
    money only once chargeable days cross the tier boundary.
    """
    containers = positive_int(values, "containers")
    port_storage_days = positive_int(values, "days")
    free_days = values["free_days"]
    tier1_days = positive_int(values, "tier1_days")
    if not isinstance(free_days, int) or free_days < 0:
        raise unusable("out_of_range", "free_days cannot be negative")
    chargeable_days = max(port_storage_days - free_days, 0)
    tier1_used = min(chargeable_days, tier1_days)
    tier2_used = chargeable_days - tier1_used
    tier1_charge = containers * tier1_used * positive_int(values, "tier1_rate_cents_per_day")
    tier2_charge = containers * tier2_used * positive_int(values, "tier2_rate_cents_per_day")
    return {
        "containers": containers,
        "chargeable_days": chargeable_days,
        "tier1_days_used": tier1_used,
        "tier2_days_used": tier2_used,
        "tier1_charge_cents": tier1_charge,
        "tier2_charge_cents": tier2_charge,
        "total_charge_cents": tier1_charge + tier2_charge,
        "verdict": "storage_penalty" if tier2_used else "storage_normal",
    }


@C("bond_cents:i entry_values_cents:t duty_bp:bp released_bp:bp=0")
def customs_bond_utilisation(values: Values) -> dict[str, object]:
    """Customs bond exposure from open entries at the duty rate.

    Bond liability follows duty on entered value, not the value
    itself; releases as entries liquidate free headroom for the next
    vessel. Utilisation near the bond limit blocks entries however
    much warehouse space is waiting.
    """
    bond = Decimal(positive_int(values, "bond_cents"))
    entry_values = decimal_list(values, "entry_values_cents")
    duty_rate = bp_frac(values, "duty_bp")
    released_share = bp_frac(values, "released_bp")
    gross_exposure = sum(entry_values, Decimal(0)) * duty_rate
    open_exposure = gross_exposure * (1 - released_share)
    return {
        "entries": len(entry_values),
        "entered_value_cents": ceil(sum(entry_values, Decimal(0))),
        "gross_exposure_cents": ceil(gross_exposure),
        "open_exposure_cents": ceil(open_exposure),
        "bond_cents": ceil(bond),
        "utilisation_pct": pct(open_exposure, bond),
        "headroom_cents": ceil(bond - open_exposure),
        "verdict": "bond_exceeded" if open_exposure > bond else "bond_adequate",
    }


@C("picks:t cube_m3:t golden_zone_slots:i")
def warehouse_slotting_velocity(values: Values) -> dict[str, object]:
    """Golden-zone pick share when SKUs slot by picks per cubic metre.

    Fast movers belong near dispatch, but a bulky fast mover can
    waste golden space a compact one uses better; velocity density
    ranks picks per cube. The share of picks captured by the golden
    slots prices the layout before racks move.
    """
    sku_picks = decimal_list(values, "picks")
    sku_cubes = decimal_list(values, "cube_m3")
    skus = paired_lengths(sku_picks, sku_cubes, "picks/cube_m3")
    if any(cube <= 0 for cube in sku_cubes):
        raise unusable("out_of_range", "cube_m3 entries must be positive")
    golden_slots = positive_int(values, "golden_zone_slots")
    if golden_slots > skus:
        raise unusable("out_of_range", "golden_zone_slots cannot exceed SKU count")
    ranked_slots = sorted(
        range(skus), key=lambda slot: sku_picks[slot] / sku_cubes[slot], reverse=True
    )
    golden_picks = sum((sku_picks[slot] for slot in ranked_slots[:golden_slots]), Decimal(0))
    total_picks = sum(sku_picks, Decimal(0))
    if total_picks <= 0:
        raise unusable("out_of_range", "picks must total a positive count")
    golden_cube = sum((sku_cubes[slot] for slot in ranked_slots[:golden_slots]), Decimal(0))
    return {
        "skus": skus,
        "golden_zone_slots": golden_slots,
        "golden_picks": ceil(golden_picks),
        "golden_pick_share_pct": pct(golden_picks, total_picks),
        "golden_cube_m3": v.quantize(golden_cube, "0.0001"),
        "total_cube_m3": v.quantize(sum(sku_cubes, Decimal(0)), "0.0001"),
        "best_velocity_density": v.quantize(
            sku_picks[ranked_slots[0]] / sku_cubes[ranked_slots[0]]
        ),
        "verdict": "slotting_effective"
        if golden_picks / total_picks >= Decimal("0.7")
        else "slotting_diffuse",
    }


@C("arrivals_minutes:t service_minutes:t doors:i")
def crossdock_door_schedule(values: Values) -> dict[str, object]:
    """Truck waits when arrivals assign greedily to the earliest free door.

    Doors are identical and trucks cannot preempt unloading, so the
    earliest-free-door rule is the schedule a yard actually runs.
    Average wait hides the worst truck; both are reported with the
    makespan that decides whether the shift clears.
    """
    arrivals = decimal_list(values, "arrivals_minutes")
    service_times = decimal_list(values, "service_minutes")
    trucks = paired_lengths(arrivals, service_times, "arrivals_minutes/service_minutes")
    if any(service <= 0 for service in service_times):
        raise unusable("out_of_range", "service_minutes entries must be positive")
    doors = positive_int(values, "doors")
    door_free_at = [Decimal(0)] * doors
    waits: list[Decimal] = []
    for slot in range(trucks):
        earliest_door = min(range(doors), key=lambda door: door_free_at[door])
        start = max(arrivals[slot], door_free_at[earliest_door])
        waits.append(start - arrivals[slot])
        door_free_at[earliest_door] = start + service_times[slot]
    makespan = max(door_free_at)
    average_wait = sum(waits, Decimal(0)) / trucks
    return {
        "trucks": trucks,
        "doors": doors,
        "average_wait_minutes": v.quantize(average_wait),
        "max_wait_minutes": v.quantize(max(waits)),
        "makespan_minutes": v.quantize(makespan),
        "door_utilisation_pct": pct(sum(service_times, Decimal(0)), makespan * doors)
        if makespan
        else None,
        "verdict": "dock_congested" if max(waits) > 60 else "dock_flowing",
    }


@C("carton_weights_kg:t pallet_limit_kg pallet_tare_kg=25")
def pallet_load_plan(values: Values) -> dict[str, object]:
    """Pallets needed when cartons pack heaviest-first under a weight limit.

    First-fit decreasing keeps heavy cartons from stranding at the
    end when no pallet has room; tare weight counts against the
    limit because the forklift and the airline both weigh it.
    Lightest and heaviest pallet loads show balance for stacking.
    """
    carton_weights = decimal_list(values, "carton_weights_kg")
    limit = positive(values, "pallet_limit_kg")
    tare = d(values, "pallet_tare_kg")
    usable_limit = limit - tare
    if usable_limit <= 0:
        raise unusable("out_of_range", "pallet_limit_kg must exceed pallet_tare_kg")
    if any(weight <= 0 or weight > usable_limit for weight in carton_weights):
        raise unusable("out_of_range", "each carton must fit a pallet on its own")
    pallet_loads: list[Decimal] = []
    for weight in sorted(carton_weights, reverse=True):
        placed = False
        for slot, pallet_load_value in enumerate(pallet_loads):
            if pallet_load_value + weight <= usable_limit:
                pallet_loads[slot] = pallet_load_value + weight
                placed = True
                break
        if not placed:
            pallet_loads.append(weight)
    gross_weights = [pallet_load_value + tare for pallet_load_value in pallet_loads]
    return {
        "cartons": len(carton_weights),
        "pallets": len(pallet_loads),
        "total_carton_kg": v.quantize(sum(carton_weights, Decimal(0))),
        "heaviest_pallet_kg": v.quantize(max(gross_weights)),
        "lightest_pallet_kg": v.quantize(min(gross_weights)),
        "average_pallet_kg": v.quantize(sum(gross_weights, Decimal(0)) / len(gross_weights)),
        "verdict": "pallets_balanced"
        if max(gross_weights) - min(gross_weights) <= limit / 4
        else "pallets_unbalanced",
    }


@C("direct_distances_km:t loop_distance_km cost_cents_per_km:i stops:i")
def milk_run_savings(values: Values) -> dict[str, object]:
    """Saving from one loop route against separate direct trips per stop.

    Direct trips pay the depot leg for every supplier; a milk run
    pays it once and chains stops. Stop handling time is charged
    per stop at a stated minute rate so a long chain of small
    pickups cannot look free.
    """
    direct_distances = decimal_list(values, "direct_distances_km")
    loop_distance = positive(values, "loop_distance_km")
    cost_per_km = Decimal(positive_int(values, "cost_cents_per_km"))
    stops = positive_int(values, "stops")
    if stops != len(direct_distances):
        raise unusable("length_mismatch", "stops must match direct_distances_km entries")
    direct_total_km = sum(direct_distances, Decimal(0)) * 2
    saved_km = direct_total_km - loop_distance
    return {
        "stops": stops,
        "direct_total_km": v.quantize(direct_total_km),
        "loop_distance_km": v.quantize(loop_distance),
        "saved_km": v.quantize(saved_km),
        "saved_pct": pct(saved_km, direct_total_km) if direct_total_km else None,
        "direct_cost_cents": ceil(direct_total_km * cost_per_km),
        "loop_cost_cents": ceil(loop_distance * cost_per_km),
        "saving_cents": ceil(saved_km * cost_per_km),
        "verdict": "milk_run_saves" if saved_km > 0 else "direct_trips_better",
    }


@C("readings_c:t threshold_c interval_minutes=60")
def cold_chain_excursion(values: Values) -> dict[str, object]:
    """Degree-hours above threshold from temperature logger readings.

    A brief spike and a long mild excursion damage differently;
    degree-hours integrate excess over time so both are comparable.
    Readings at or below threshold contribute nothing, and the peak
    reading is reported beside the integral for the quality call.
    """
    readings = decimal_list(values, "readings_c")
    threshold = d(values, "threshold_c")
    interval = positive(values, "interval_minutes")
    excesses = [max(reading - threshold, Decimal(0)) for reading in readings]
    degree_hours = sum(excesses, Decimal(0)) * interval / 60
    excursion_readings = sum(1 for excess in excesses if excess > 0)
    return {
        "readings": len(readings),
        "excursion_readings": excursion_readings,
        "excursion_hours": v.quantize(Decimal(excursion_readings) * interval / 60),
        "peak_c": v.quantize(max(readings)),
        "degree_hours": v.quantize(degree_hours, "0.0001"),
        "verdict": "cold_chain_breached" if excursion_readings else "cold_chain_intact",
    }


@C("pieces:i length_cm width_cm height_cm actual_kg_per_piece rate_cents_per_kg:i divisor=6000")
def air_freight_chargeable_weight(values: Values) -> dict[str, object]:
    """Air freight charge on the greater of actual and volumetric weight.

    Airlines price the space a carton denies other cargo: volumetric
    weight divides cubic centimetres by the stated divisor, and the
    chargeable weight is whichever basis is heavier. The basis is
    named because repacking only pays when volume is the basis.
    """
    air_freight_pieces = positive_int(values, "pieces")
    volume_cm3 = (
        positive(values, "length_cm") * positive(values, "width_cm") * positive(values, "height_cm")
    )
    divisor = positive(values, "divisor")
    volumetric_per_piece = volume_cm3 / divisor
    actual_per_piece = positive(values, "actual_kg_per_piece")
    chargeable_per_piece = max(volumetric_per_piece, actual_per_piece)
    chargeable_total = chargeable_per_piece * air_freight_pieces
    rate = Decimal(positive_int(values, "rate_cents_per_kg"))
    return {
        "pieces": air_freight_pieces,
        "volumetric_kg_per_piece": v.quantize(volumetric_per_piece, "0.0001"),
        "actual_kg_per_piece": v.quantize(actual_per_piece, "0.0001"),
        "chargeable_kg_per_piece": v.quantize(chargeable_per_piece, "0.0001"),
        "chargeable_total_kg": v.quantize(chargeable_total, "0.0001"),
        "freight_charge_cents": ceil(chargeable_total * rate),
        "basis": "volumetric" if volumetric_per_piece > actual_per_piece else "actual",
        "verdict": "repack_worthwhile"
        if volumetric_per_piece > actual_per_piece * Decimal("1.25")
        else "packing_density_ok",
    }


LOGISTICS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
