"""Logistics planning arithmetic: critical path, cartons, containers and TNA buffers."""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_freight import FREIGHT_CALCS
from stitchledger.calc_warehouse import WAREHOUSE_CALCS
from stitchledger.engine import Calc, Values, floor, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("planning")


@C("fabric_days:i trim_days:i cutting_days:i sewing_days:i finishing_days:i buffer_days:i=0")
def critical_path(values: Values) -> dict[str, object]:
    """Longest chain through fabric, cutting, sewing and finishing days."""
    fabric = values.integer("fabric_days")
    trims = values.integer("trim_days")
    cutting = values.integer("cutting_days")
    sewing = values.integer("sewing_days")
    finishing = values.integer("finishing_days")
    buffer_days = values.integer("buffer_days")
    material = max(fabric, trims)
    critical_path_total = material + cutting + sewing + finishing + buffer_days
    return {
        "material_days": material,
        "critical_material": "fabric" if fabric >= trims else "trims",
        "production_days": cutting + sewing + finishing,
        "total_lead_days": critical_path_total,
        "buffer_pct": pct(Decimal(buffer_days), Decimal(critical_path_total))
        if critical_path_total
        else Decimal(0),
    }


@C("pieces:i garment_weight_kg packaging_weight_kg limit_kg")
def carton_weight(values: Values) -> dict[str, object]:
    """Gross carton weight against a buyer limit, pieces to remove if over."""
    carton_weight_pieces = values.integer("pieces")
    garment_kg = values.positive("garment_weight_kg")
    packaging_kg = values.decimal("packaging_weight_kg")
    limit_kg = values.positive("limit_kg")
    gross = garment_kg * carton_weight_pieces + packaging_kg
    excess = gross - limit_kg
    remove = math.ceil(excess / garment_kg) if excess > 0 else 0
    return verdict_payload(
        "pass" if excess <= 0 else "overweight",
        gross_weight_kg=v.quantize(gross, "0.001"),
        limit_kg=v.quantize(limit_kg, "0.001"),
        excess_kg=v.quantize(max(excess, Decimal(0)), "0.001"),
        pieces_to_remove=remove,
        max_pieces=carton_weight_pieces - remove,
    )


@C("start_daily_pieces:i target_daily_pieces:i ramp_days:i")
def ramp_up_output(values: Values) -> dict[str, object]:
    """Total output while a line ramps linearly to target daily rate.

    New styles do not start at full pitch: output climbs in equal
    daily steps from the first-day rate to target, so the ramp total
    is the trapezoid under that line and the shortfall against
    target-from-day-one is what the ship date must absorb.
    """
    start = values.integer("start_daily_pieces")
    target = values.integer("target_daily_pieces")
    ramp_up_days = values.integer("ramp_days")
    if ramp_up_days <= 0 or target <= 0:
        raise unusable("out_of_range", "ramp_days and target_daily_pieces must be positive")
    if start > target:
        raise unusable(
            "out_of_range",
            "start_daily_pieces cannot exceed target_daily_pieces",
            field="start_daily_pieces",
        )
    ramp_up_total = Decimal(ramp_up_days) * (Decimal(start) + Decimal(target)) / 2
    full = Decimal(ramp_up_days * target)
    return {
        "ramp_total_pieces": v.quantize(ramp_up_total, "0.01"),
        "average_daily_pieces": v.quantize(ramp_up_total / ramp_up_days, "0.01"),
        "full_rate_total_pieces": int(full),
        "shortfall_pieces": v.quantize(full - ramp_up_total, "0.01"),
        "daily_step_pieces": v.quantize(Decimal(target - start) / Decimal(ramp_up_days - 1), "0.01")
        if ramp_up_days > 1
        else Decimal(0),
    }


@C("bottleneck_cycle_minutes next_cycle_minutes shift_minutes=480")
def bottleneck_relief(values: Values) -> dict[str, object]:
    """Output gained when the bottleneck cycle drops to the next station.

    Line output is set by the slowest station cycle; relieving it
    only helps until the second-slowest station binds, so the gain
    is capped at that next cycle rather than promised in full.
    """
    bottleneck = values.positive("bottleneck_cycle_minutes")
    next_cycle = values.positive("next_cycle_minutes")
    shift = values.positive("shift_minutes")
    if next_cycle > bottleneck:
        raise unusable(
            "out_of_range",
            "next_cycle_minutes cannot exceed the bottleneck cycle",
            field="next_cycle_minutes",
        )
    current = shift / bottleneck
    relieved = shift / next_cycle
    return {
        "current_pieces_per_shift": v.quantize(current, "0.01"),
        "relieved_pieces_per_shift": v.quantize(relieved, "0.01"),
        "gain_pieces": v.quantize(relieved - current, "0.01"),
        "gain_pct": pct(relieved - current, current),
        "new_bottleneck_cycle_minutes": v.quantize(next_cycle, "0.0001"),
    }


@C("orders:i cartons_per_order:i cartons_per_container:i handling_cents_per_shipment:m")
def shipment_consolidation(values: Values) -> dict[str, object]:
    """Handling saving from consolidating orders into full containers.

    Shipping each order separately pays the per-shipment handling
    charge every time; pooling cartons into containers pays it per
    container. The saving is exact only if cartons truly pool, so
    container count rounds up on the pooled total.
    """
    orders = values.integer("orders")
    cartons_each = values.integer("cartons_per_order")
    per_container = values.integer("cartons_per_container")
    handling = Decimal(values.integer("handling_cents_per_shipment"))
    if orders <= 0 or cartons_each <= 0 or per_container <= 0:
        raise unusable(
            "out_of_range", "orders, cartons_per_order and cartons_per_container must be positive"
        )
    total_cartons = orders * cartons_each
    containers = -(-total_cartons // per_container)
    separate_cost = Decimal(orders) * handling
    consolidated_cost = Decimal(containers) * handling
    return {
        "total_cartons": total_cartons,
        "separate_shipments": orders,
        "consolidated_containers": containers,
        "separate_handling_cents": int(separate_cost),
        "consolidated_handling_cents": int(consolidated_cost),
        "saving_cents": int(separate_cost - consolidated_cost),
        "last_container_fill_pct": pct(
            Decimal(total_cartons - (containers - 1) * per_container), Decimal(per_container)
        ),
    }


@C("carton_cbm container_cbm=67.7 utilisation_bp:bp=8500")
def container_cartons(values: Values) -> dict[str, object]:
    """Whole cartons that fit a container at a usable-volume share."""
    carton = values.positive("carton_cbm")
    container = values.positive("container_cbm")
    utilisation = values.bp_frac("utilisation_bp")
    if not 0 < utilisation <= 1:
        raise unusable(
            "out_of_range", "utilisation_bp must be within 1..10000", field="utilisation_bp"
        )
    usable = container * utilisation
    cartons = floor(usable / carton)
    used = Decimal(cartons) * carton
    return verdict_payload(
        "fits" if cartons else "carton_too_large",
        usable_cbm=v.quantize(usable, "0.0001"),
        cartons_fit=cartons,
        used_cbm=v.quantize(used, "0.0001"),
        fill_pct=pct(used, container),
    )


@C("remaining_task_days:i available_days:i buffer_bp:bp=1000")
def tna_buffer(values: Values) -> dict[str, object]:
    """Buffered TNA duration against the days actually available."""
    remaining = Decimal(values.positive_int("remaining_task_days"))
    available = Decimal(values.integer("available_days"))
    buffer_bp = values.bp_frac("buffer_bp")
    if available < 0 or buffer_bp < 0:
        raise unusable("out_of_range", "available days and buffer cannot be negative")
    buffered = remaining * (1 + buffer_bp)
    slack = available - buffered
    return verdict_payload(
        "on_track" if slack >= 0 else "late",
        buffered_days=v.quantize(buffered),
        slack_days=v.quantize(slack),
        buffer_days=v.quantize(buffered - remaining),
    )


LOGISTICS_CALCS: tuple[Calc, ...] = C.calcs + FREIGHT_CALCS + WAREHOUSE_CALCS
