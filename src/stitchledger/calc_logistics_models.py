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
    decimal_list,
    grouped,
    paired_lengths,
    pct,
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
    days = positive_int(values, "days")
    free_days = values["free_days"]
    tier1_days = positive_int(values, "tier1_days")
    if not isinstance(free_days, int) or free_days < 0:
        raise unusable("out_of_range", "free_days cannot be negative")
    chargeable_days = max(days - free_days, 0)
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


LOGISTICS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
