"""Logistics planning arithmetic: critical path, cartons, containers and TNA buffers."""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    d,
    floor,
    grouped,
    i,
    pct,
    positive,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("planning")


def critical_path(values: Values) -> dict[str, object]:
    """Longest chain through fabric, cutting, sewing and finishing days."""
    fabric = i(values, "fabric_days")
    trims = i(values, "trim_days")
    cutting = i(values, "cutting_days")
    sewing = i(values, "sewing_days")
    finishing = i(values, "finishing_days")
    buffer_days = i(values, "buffer_days")
    material = max(fabric, trims)
    total = material + cutting + sewing + finishing + buffer_days
    return {
        "material_days": material,
        "critical_material": "fabric" if fabric >= trims else "trims",
        "production_days": cutting + sewing + finishing,
        "total_lead_days": total,
        "buffer_pct": pct(Decimal(buffer_days), Decimal(total)) if total else Decimal(0),
    }


def carton_weight(values: Values) -> dict[str, object]:
    """Gross carton weight against a buyer limit, pieces to remove if over."""
    pieces = i(values, "pieces")
    garment_kg = positive(values, "garment_weight_kg")
    packaging_kg = d(values, "packaging_weight_kg")
    limit_kg = positive(values, "limit_kg")
    gross = garment_kg * pieces + packaging_kg
    excess = gross - limit_kg
    remove = math.ceil(excess / garment_kg) if excess > 0 else 0
    return {
        "gross_weight_kg": v.quantize(gross, "0.001"),
        "limit_kg": v.quantize(limit_kg, "0.001"),
        "excess_kg": v.quantize(max(excess, Decimal(0)), "0.001"),
        "pieces_to_remove": remove,
        "max_pieces": pieces - remove,
        "verdict": "pass" if excess <= 0 else "overweight",
    }


def ramp_up_output(values: Values) -> dict[str, object]:
    """Total output while a line ramps linearly to target daily rate.

    New styles do not start at full pitch: output climbs in equal
    daily steps from the first-day rate to target, so the ramp total
    is the trapezoid under that line and the shortfall against
    target-from-day-one is what the ship date must absorb.
    """
    start = i(values, "start_daily_pieces")
    target = i(values, "target_daily_pieces")
    days = i(values, "ramp_days")
    if days <= 0 or target <= 0:
        raise unusable("out_of_range", "ramp_days and target_daily_pieces must be positive")
    if start > target:
        raise unusable(
            "out_of_range",
            "start_daily_pieces cannot exceed target_daily_pieces",
            field="start_daily_pieces",
        )
    total = Decimal(days) * (Decimal(start) + Decimal(target)) / 2
    full = Decimal(days * target)
    return {
        "ramp_total_pieces": v.quantize(total, "0.01"),
        "average_daily_pieces": v.quantize(total / days, "0.01"),
        "full_rate_total_pieces": int(full),
        "shortfall_pieces": v.quantize(full - total, "0.01"),
        "daily_step_pieces": v.quantize(Decimal(target - start) / Decimal(days - 1), "0.01")
        if days > 1
        else Decimal(0),
    }


def bottleneck_relief(values: Values) -> dict[str, object]:
    """Output gained when the bottleneck cycle drops to the next station.

    Line output is set by the slowest station cycle; relieving it
    only helps until the second-slowest station binds, so the gain
    is capped at that next cycle rather than promised in full.
    """
    bottleneck = positive(values, "bottleneck_cycle_minutes")
    next_cycle = positive(values, "next_cycle_minutes")
    shift = positive(values, "shift_minutes")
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


def shipment_consolidation(values: Values) -> dict[str, object]:
    """Handling saving from consolidating orders into full containers.

    Shipping each order separately pays the per-shipment handling
    charge every time; pooling cartons into containers pays it per
    container. The saving is exact only if cartons truly pool, so
    container count rounds up on the pooled total.
    """
    orders = i(values, "orders")
    cartons_each = i(values, "cartons_per_order")
    per_container = i(values, "cartons_per_container")
    handling = Decimal(i(values, "handling_cents_per_shipment"))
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


def container_cartons(values: Values) -> dict[str, object]:
    """Whole cartons that fit a container at a usable-volume share."""
    carton = positive(values, "carton_cbm")
    container = positive(values, "container_cbm")
    utilisation = bp_frac(values, "utilisation_bp")
    if not 0 < utilisation <= 1:
        raise unusable(
            "out_of_range", "utilisation_bp must be within 1..10000", field="utilisation_bp"
        )
    usable = container * utilisation
    cartons = floor(usable / carton)
    used = Decimal(cartons) * carton
    return {
        "usable_cbm": v.quantize(usable, "0.0001"),
        "cartons_fit": cartons,
        "used_cbm": v.quantize(used, "0.0001"),
        "fill_pct": pct(used, container),
        "verdict": "fits" if cartons else "carton_too_large",
    }


def tna_buffer(values: Values) -> dict[str, object]:
    """Buffered TNA duration against the days actually available."""
    remaining = Decimal(positive_int(values, "remaining_task_days"))
    available = Decimal(i(values, "available_days"))
    buffer_bp = bp_frac(values, "buffer_bp")
    if available < 0 or buffer_bp < 0:
        raise unusable("out_of_range", "available days and buffer cannot be negative")
    buffered = remaining * (1 + buffer_bp)
    slack = available - buffered
    return {
        "buffered_days": v.quantize(buffered),
        "slack_days": v.quantize(slack),
        "buffer_days": v.quantize(buffered - remaining),
        "verdict": "on_track" if slack >= 0 else "late",
    }


LOGISTICS_CALCS: tuple[Calc, ...] = (
    C(
        "critical-path",
        (
            ("fabric_days", "int"),
            ("trim_days", "int"),
            ("cutting_days", "int"),
            ("sewing_days", "int"),
            ("finishing_days", "int"),
            ("buffer_days", "int", "0"),
        ),
        critical_path,
    ),
    C(
        "carton-weight",
        (("pieces", "int"), "garment_weight_kg", "packaging_weight_kg", "limit_kg"),
        carton_weight,
    ),
    C(
        "ramp-up-output",
        (("start_daily_pieces", "int"), ("target_daily_pieces", "int"), ("ramp_days", "int")),
        ramp_up_output,
    ),
    C(
        "bottleneck-relief",
        ("bottleneck_cycle_minutes", "next_cycle_minutes", ("shift_minutes", "decimal", "480")),
        bottleneck_relief,
    ),
    C(
        "shipment-consolidation",
        (
            ("orders", "int"),
            ("cartons_per_order", "int"),
            ("cartons_per_container", "int"),
            ("handling_cents_per_shipment", "money"),
        ),
        shipment_consolidation,
    ),
    C(
        "container-cartons",
        ("carton_cbm", ("container_cbm", "decimal", "67.7"), ("utilisation_bp", "bp", "8500")),
        container_cartons,
    ),
    C(
        "tna-buffer",
        (("remaining_task_days", "int"), ("available_days", "int"), ("buffer_bp", "bp", "1000")),
        tna_buffer,
    ),
)
