"""Planning arithmetic: capacity load, packing, ratios and lead times."""

from __future__ import annotations

import math
from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Param, Values, d, i, pct
from stitchledger.errors import unusable

P = Param


def _positive(values: Values, name: str) -> Decimal:
    value = d(values, name)
    if value <= 0:
        raise unusable("out_of_range", f"{name} must be positive", field=name)
    return value


def capacity_load(values: Values) -> dict[str, object]:
    """Booked standard minutes against available line minutes."""
    booked = d(values, "booked_minutes")
    available = _positive(values, "available_minutes")
    load = pct(booked, available)
    return {
        "load_pct": load,
        "free_minutes": v.quantize(available - booked),
        "verdict": "overloaded" if load > 100 else "tight" if load > 90 else "available",
    }


def production_days(values: Values) -> dict[str, object]:
    """Working days to sew an order on one line at planned efficiency."""
    qty = Decimal(i(values, "quantity"))
    smv = _positive(values, "smv_minutes")
    operators = Decimal(i(values, "operators"))
    minutes = _positive(values, "shift_minutes")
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
    qty = i(values, "quantity")
    per_carton = i(values, "pieces_per_carton")
    if per_carton <= 0:
        raise unusable("out_of_range", "pieces_per_carton must be positive")
    cartons = -(-qty // per_carton)
    return {
        "cartons": cartons,
        "last_carton_pieces": qty - (cartons - 1) * per_carton if cartons else 0,
        "gross_weight_kg": v.quantize(Decimal(cartons) * d(values, "carton_weight_kg")),
    }


def carton_volume(values: Values) -> dict[str, object]:
    """Cubic metres and volumetric weight for a carton consignment."""
    length = _positive(values, "length_cm")
    width = _positive(values, "width_cm")
    height = _positive(values, "height_cm")
    cartons = Decimal(i(values, "cartons"))
    cbm_each = length * width * height / Decimal(1_000_000)
    divisor = _positive(values, "volumetric_divisor")
    volumetric_kg = length * width * height / divisor * cartons
    actual_kg = d(values, "actual_weight_kg")
    return {
        "cbm_each": v.quantize(cbm_each, "0.0001"),
        "total_cbm": v.quantize(cbm_each * cartons, "0.0001"),
        "volumetric_weight_kg": v.quantize(volumetric_kg),
        "chargeable_weight_kg": v.quantize(max(volumetric_kg, actual_kg)),
    }


def container_fill(values: Values) -> dict[str, object]:
    cbm = d(values, "total_cbm")
    capacity = _positive(values, "container_cbm")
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
    first = _positive(values, "first_unit_minutes")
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
    month = d(values, "month_demand")
    average = _positive(values, "average_month_demand")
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
    total = Decimal(i(values, "total_pieces"))
    if total <= 0:
        raise unusable("out_of_range", "total_pieces must be positive")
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


PLANNING_CALCS: tuple[Calc, ...] = (
    Calc(
        "capacity-load",
        "planning",
        (P("booked_minutes"), P("available_minutes")),
        capacity_load,
        "booked against available line minutes",
    ),
    Calc(
        "production-days",
        "planning",
        (
            P("quantity", "int"),
            P("smv_minutes"),
            P("operators", "int"),
            P("shift_minutes"),
            P("efficiency_bp", "bp"),
        ),
        production_days,
        "working days to sew an order",
    ),
    Calc(
        "lead-time",
        "planning",
        (
            P("fabric_days", "int"),
            P("trim_days", "int"),
            P("production_days", "int"),
            P("finishing_days", "int"),
            P("transit_days", "int"),
            P("overlap_days", "int", default="0"),
        ),
        lead_time,
        "critical path lead time",
    ),
    Calc(
        "carton-count",
        "planning",
        (P("quantity", "int"), P("pieces_per_carton", "int"), P("carton_weight_kg", default="12")),
        carton_count,
        "cartons and gross weight",
    ),
    Calc(
        "carton-volume",
        "planning",
        (
            P("length_cm"),
            P("width_cm"),
            P("height_cm"),
            P("cartons", "int"),
            P("actual_weight_kg"),
            P("volumetric_divisor", default="5000"),
        ),
        carton_volume,
        "CBM and chargeable weight",
    ),
    Calc(
        "container-fill",
        "planning",
        (P("total_cbm"), P("container_cbm", default="67.7")),
        container_fill,
        "containers and fill rate",
    ),
    Calc(
        "ratio-allocation",
        "planning",
        (P("total", "int"), P("weight_a"), P("weight_b"), P("weight_c")),
        ratio_allocation,
        "largest-remainder ratio split",
    ),
    Calc(
        "safety-stock",
        "planning",
        (P("daily_demand_sd"), P("lead_time_days", "int"), P("z", default="1.65")),
        safety_stock,
        "z-score safety stock",
    ),
    Calc(
        "reorder-point",
        "planning",
        (P("daily_usage"), P("lead_time_days", "int"), P("safety_stock", "int", default="0")),
        reorder_point,
        "when to reorder trims",
    ),
    Calc(
        "eoq",
        "planning",
        (
            P("annual_demand"),
            P("order_cost_cents", "int"),
            P("holding_cost_cents_per_unit_year", "int"),
        ),
        eoq,
        "economic order quantity",
    ),
    Calc(
        "learning-curve",
        "planning",
        (
            P("first_unit_minutes"),
            P("cumulative_units", "int"),
            P("learning_rate_pct", default="85"),
        ),
        learning_curve,
        "unit time as output doubles",
    ),
    Calc(
        "absenteeism-cover",
        "planning",
        (P("operators_required", "int"), P("absence_bp", "bp")),
        absenteeism_cover,
        "floaters for expected absence",
    ),
    Calc(
        "forecast",
        "planning",
        (P("period_1"), P("period_2"), P("period_3")),
        forecast,
        "weighted moving average forecast",
    ),
    Calc(
        "seasonality",
        "planning",
        (P("month_demand"), P("average_month_demand")),
        seasonality,
        "seasonal demand index",
    ),
    Calc(
        "slack",
        "planning",
        (P("remaining_work_days", "int"), P("available_days", "int")),
        slack,
        "schedule slack to ship date",
    ),
    Calc(
        "size-curve-check",
        "planning",
        (
            P("total_pieces", "int"),
            P("ordered_s", "int"),
            P("ordered_m", "int"),
            P("ordered_l", "int"),
            P("planned_s_bp", "bp"),
            P("planned_m_bp", "bp"),
            P("planned_l_bp", "bp"),
        ),
        size_curve_check,
        "ordered mix versus planned curve",
    ),
)
