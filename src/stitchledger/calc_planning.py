"""Planning arithmetic: capacity load, packing, ratios and lead times."""

from __future__ import annotations

import math
from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, d, grouped, i, pct, positive, positive_int
from stitchledger.errors import unusable

C = grouped("planning")


def capacity_load(values: Values) -> dict[str, object]:
    """Booked standard minutes against available line minutes."""
    booked = d(values, "booked_minutes")
    available = positive(values, "available_minutes")
    load = pct(booked, available)
    return {
        "load_pct": load,
        "free_minutes": v.quantize(available - booked),
        "verdict": "overloaded" if load > 100 else "tight" if load > 90 else "available",
    }


def production_days(values: Values) -> dict[str, object]:
    """Working days to sew an order on one line at planned efficiency."""
    qty = Decimal(i(values, "quantity"))
    smv = positive(values, "smv_minutes")
    operators = Decimal(i(values, "operators"))
    minutes = positive(values, "shift_minutes")
    efficiency = Decimal(i(values, "efficiency_bp")) / 10_000
    if operators <= 0 or efficiency <= 0:
        raise unusable("out_of_range", "operators and efficiency must be positive")
    daily = operators * minutes * efficiency / smv
    days = qty / daily
    return {
        "daily_output": v.quantize(daily),
        "production_days": v.quantize(days),
        "whole_days": int(days.to_integral_value(rounding=ROUND_CEILING)),
    }


def lead_time(values: Values) -> dict[str, object]:
    """Total critical-path days with overlapping stages credited once."""
    stages = [
        i(values, name)
        for name in (
            "fabric_days",
            "trim_days",
            "production_days",
            "finishing_days",
            "transit_days",
        )
    ]
    overlap = i(values, "overlap_days")
    total = max(stages[0], stages[1]) + stages[2] + stages[3] + stages[4] - overlap
    if total < 0:
        raise unusable("out_of_range", "overlap exceeds the critical path")
    return {"critical_path_days": total, "material_days": max(stages[0], stages[1])}


def carton_count(values: Values) -> dict[str, object]:
    """Cartons and gross weight."""
    qty = i(values, "quantity")
    per_carton = positive_int(values, "pieces_per_carton")
    cartons = -(-qty // per_carton)
    return {
        "cartons": cartons,
        "last_carton_pieces": qty - (cartons - 1) * per_carton if cartons else 0,
        "gross_weight_kg": v.quantize(Decimal(cartons) * d(values, "carton_weight_kg")),
    }


def carton_volume(values: Values) -> dict[str, object]:
    """Cubic metres and volumetric weight for a carton consignment."""
    length = positive(values, "length_cm")
    width = positive(values, "width_cm")
    height = positive(values, "height_cm")
    cartons = Decimal(i(values, "cartons"))
    cbm_each = length * width * height / Decimal(1_000_000)
    divisor = positive(values, "volumetric_divisor")
    volumetric_kg = length * width * height / divisor * cartons
    actual_kg = d(values, "actual_weight_kg")
    return {
        "cbm_each": v.quantize(cbm_each, "0.0001"),
        "total_cbm": v.quantize(cbm_each * cartons, "0.0001"),
        "volumetric_weight_kg": v.quantize(volumetric_kg),
        "chargeable_weight_kg": v.quantize(max(volumetric_kg, actual_kg)),
    }


def container_fill(values: Values) -> dict[str, object]:
    """Containers and fill rate."""
    cbm = d(values, "total_cbm")
    capacity = positive(values, "container_cbm")
    containers = (cbm / capacity).to_integral_value(rounding=ROUND_CEILING)
    return {
        "containers": int(containers),
        "fill_pct": pct(cbm, capacity * containers) if containers else Decimal(0),
        "spare_cbm": v.quantize(capacity * containers - cbm),
    }


def ratio_allocation(values: Values) -> dict[str, object]:
    """Split a quantity by three ratio weights, largest remainder wins."""
    total = i(values, "total")
    weights = [d(values, name) for name in ("weight_a", "weight_b", "weight_c")]
    if sum(weights) <= 0:
        raise unusable("out_of_range", "ratio weights must sum above zero")
    exact = [Decimal(total) * weight / sum(weights) for weight in weights]
    floors = [int(item.to_integral_value(rounding="ROUND_FLOOR")) for item in exact]
    remainder = total - sum(floors)
    order = sorted(range(3), key=lambda idx: exact[idx] - floors[idx], reverse=True)
    for idx in order[:remainder]:
        floors[idx] += 1
    return {"a": floors[0], "b": floors[1], "c": floors[2], "total": sum(floors)}


def safety_stock(values: Values) -> dict[str, object]:
    """Safety stock from demand variability over lead time (z-score model)."""
    daily_sd = float(d(values, "daily_demand_sd"))
    lead_days = i(values, "lead_time_days")
    z = float(d(values, "z"))
    stock = z * daily_sd * math.sqrt(lead_days)
    return {"safety_stock_units": math.ceil(stock), "exact_units": v.quantize(Decimal(str(stock)))}


def reorder_point(values: Values) -> dict[str, object]:
    """When to reorder trims."""
    daily = d(values, "daily_usage")
    lead = Decimal(i(values, "lead_time_days"))
    safety = Decimal(i(values, "safety_stock"))
    return {
        "reorder_point": v.quantize(daily * lead + safety),
        "lead_time_demand": v.quantize(daily * lead),
    }


def eoq(values: Values) -> dict[str, object]:
    """Economic order quantity for trims and packaging."""
    annual = float(d(values, "annual_demand"))
    order_cost = float(i(values, "order_cost_cents"))
    holding = float(i(values, "holding_cost_cents_per_unit_year"))
    if annual <= 0 or holding <= 0:
        raise unusable("out_of_range", "annual demand and holding cost must be positive")
    qty = math.sqrt(2 * annual * order_cost / holding)
    return {"eoq_units": math.ceil(qty), "orders_per_year": v.quantize(Decimal(str(annual / qty)))}


def learning_curve(values: Values) -> dict[str, object]:
    """Unit time after cumulative output doubles at a learning rate."""
    first = positive(values, "first_unit_minutes")
    units = i(values, "cumulative_units")
    rate = float(d(values, "learning_rate_pct")) / 100
    if units <= 0 or not 0 < rate <= 1:
        raise unusable("out_of_range", "units positive and learning rate in (0,100]")
    exponent = math.log(rate) / math.log(2)
    unit_time = float(first) * units**exponent
    return {
        "unit_minutes": v.quantize(Decimal(str(unit_time)), "0.0001"),
        "improvement_pct": v.quantize(Decimal(str((1 - unit_time / float(first)) * 100))),
    }


def absenteeism_cover(values: Values) -> dict[str, object]:
    """Floaters needed so expected attendance still staffs the line."""
    required = Decimal(i(values, "operators_required"))
    absence_bp = Decimal(i(values, "absence_bp")) / 10_000
    if absence_bp >= 1:
        raise unusable("out_of_range", "absence rate must be below 100 percent")
    roster = required / (1 - absence_bp)
    return {
        "roster_operators": int(roster.to_integral_value(rounding=ROUND_CEILING)),
        "floaters": int(roster.to_integral_value(rounding=ROUND_CEILING)) - int(required),
    }


def forecast(values: Values) -> dict[str, object]:
    """Weighted moving-average forecast from three recent periods."""
    periods = [d(values, name) for name in ("period_1", "period_2", "period_3")]
    weights = [Decimal(1), Decimal(2), Decimal(3)]
    weighted = sum((p * w for p, w in zip(periods, weights, strict=True)), Decimal(0)) / sum(
        weights, Decimal(0)
    )
    simple = sum(periods, Decimal(0)) / 3
    trend = periods[2] - periods[0]
    return {
        "weighted_forecast": v.quantize(weighted),
        "simple_average": v.quantize(simple),
        "trend_units": v.quantize(trend),
    }


def seasonality(values: Values) -> dict[str, object]:
    """Seasonal demand index."""
    month = d(values, "month_demand")
    average = positive(values, "average_month_demand")
    index = month / average
    return {
        "seasonality_index": v.quantize(index, "0.0001"),
        "verdict": "peak"
        if index > Decimal("1.15")
        else "trough"
        if index < Decimal("0.85")
        else "normal",
    }


def slack(values: Values) -> dict[str, object]:
    """Schedule slack between earliest finish and the ship deadline."""
    remaining = i(values, "remaining_work_days")
    available = i(values, "available_days")
    slack_days = available - remaining
    return {
        "slack_days": slack_days,
        "verdict": "late" if slack_days < 0 else "at_risk" if slack_days <= 2 else "on_track",
        "buffer_pct": pct(Decimal(slack_days), Decimal(available)) if available else Decimal(0),
    }


def size_curve_check(values: Values) -> dict[str, object]:
    """Compare an ordered size mix against the planned curve shares."""
    total = Decimal(positive_int(values, "total_pieces"))
    rows = []
    for label in ("s", "m", "l"):
        ordered = Decimal(i(values, f"ordered_{label}"))
        planned_bp = Decimal(i(values, f"planned_{label}_bp")) / 10_000
        rows.append(
            {
                "size": label.upper(),
                "ordered": int(ordered),
                "ordered_pct": pct(ordered, total),
                "planned_pct": v.quantize(planned_bp * 100),
                "variance_pieces": int(ordered - total * planned_bp),
            }
        )
    return {"rows": rows, "total_pieces": int(total)}


def operators_for_date(values: Values) -> dict[str, object]:
    """Operators needed to finish a quantity in the working days left."""
    quantity = Decimal(i(values, "quantity"))
    smv = positive(values, "smv_minutes")
    days = i(values, "working_days")
    minutes = positive(values, "shift_minutes")
    efficiency = Decimal(i(values, "efficiency_bp")) / 10000
    if days <= 0 or efficiency <= 0:
        raise unusable("out_of_range", "working_days and efficiency must be positive")
    required_minutes = quantity * smv / efficiency
    per_operator = minutes * days
    operators = math.ceil(required_minutes / per_operator)
    return {
        "required_minutes": v.quantize(required_minutes, "0.01"),
        "minutes_per_operator": v.quantize(per_operator, "0.01"),
        "operators_required": operators,
        "utilisation_pct": pct(required_minutes, per_operator * operators),
    }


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
    utilisation = Decimal(i(values, "utilisation_bp")) / 10_000
    if not 0 < utilisation <= 1:
        raise unusable(
            "out_of_range", "utilisation_bp must be within 1..10000", field="utilisation_bp"
        )
    usable = container * utilisation
    cartons = int((usable / carton).to_integral_value(rounding="ROUND_FLOOR"))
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
    buffer_bp = Decimal(i(values, "buffer_bp")) / 10_000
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


PLANNING_CALCS: tuple[Calc, ...] = (
    C("capacity-load", ("booked_minutes", "available_minutes"), capacity_load),
    C(
        "production-days",
        (
            ("quantity", "int"),
            "smv_minutes",
            ("operators", "int"),
            "shift_minutes",
            ("efficiency_bp", "bp"),
        ),
        production_days,
    ),
    C(
        "lead-time",
        (
            ("fabric_days", "int"),
            ("trim_days", "int"),
            ("production_days", "int"),
            ("finishing_days", "int"),
            ("transit_days", "int"),
            ("overlap_days", "int", "0"),
        ),
        lead_time,
    ),
    C(
        "carton-count",
        (("quantity", "int"), ("pieces_per_carton", "int"), ("carton_weight_kg", "decimal", "12")),
        carton_count,
    ),
    C(
        "carton-volume",
        (
            "length_cm",
            "width_cm",
            "height_cm",
            ("cartons", "int"),
            "actual_weight_kg",
            ("volumetric_divisor", "decimal", "5000"),
        ),
        carton_volume,
    ),
    C("container-fill", ("total_cbm", ("container_cbm", "decimal", "67.7")), container_fill),
    C("ratio-allocation", (("total", "int"), "weight_a", "weight_b", "weight_c"), ratio_allocation),
    C(
        "safety-stock",
        ("daily_demand_sd", ("lead_time_days", "int"), ("z", "decimal", "1.65")),
        safety_stock,
    ),
    C(
        "reorder-point",
        ("daily_usage", ("lead_time_days", "int"), ("safety_stock", "int", "0")),
        reorder_point,
    ),
    C(
        "eoq",
        ("annual_demand", ("order_cost_cents", "int"), ("holding_cost_cents_per_unit_year", "int")),
        eoq,
    ),
    C(
        "learning-curve",
        ("first_unit_minutes", ("cumulative_units", "int"), ("learning_rate_pct", "decimal", "85")),
        learning_curve,
    ),
    C(
        "absenteeism-cover",
        (("operators_required", "int"), ("absence_bp", "bp")),
        absenteeism_cover,
    ),
    C("forecast", ("period_1", "period_2", "period_3"), forecast),
    C("seasonality", ("month_demand", "average_month_demand"), seasonality),
    C("slack", (("remaining_work_days", "int"), ("available_days", "int")), slack),
    C(
        "size-curve-check",
        (
            ("total_pieces", "int"),
            ("ordered_s", "int"),
            ("ordered_m", "int"),
            ("ordered_l", "int"),
            ("planned_s_bp", "bp"),
            ("planned_m_bp", "bp"),
            ("planned_l_bp", "bp"),
        ),
        size_curve_check,
    ),
    C(
        "operators-for-date",
        (
            ("quantity", "int"),
            "smv_minutes",
            ("working_days", "int"),
            ("shift_minutes", "decimal", "480"),
            ("efficiency_bp", "bp", "8000"),
        ),
        operators_for_date,
    ),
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
