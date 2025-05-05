"""Planning arithmetic: capacity load, packing, ratios and lead times."""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_capacity_models import CAPACITY_MODEL_CALCS
from stitchledger.calc_circular_models import CIRCULAR_MODEL_CALCS
from stitchledger.calc_continuity import CONTINUITY_CALCS
from stitchledger.calc_cut_order_models import CUT_ORDER_MODEL_CALCS
from stitchledger.calc_dispatch import DISPATCH_CALCS
from stitchledger.calc_energy_models import ENERGY_MODEL_CALCS
from stitchledger.calc_flow_models import FLOW_MODEL_CALCS
from stitchledger.calc_forecast import FORECAST_CALCS
from stitchledger.calc_freight_models import FREIGHT_MODEL_CALCS
from stitchledger.calc_logistics import LOGISTICS_CALCS
from stitchledger.calc_logistics_models import LOGISTICS_MODEL_CALCS
from stitchledger.calc_optimisation import OPTIMISATION_CALCS
from stitchledger.calc_packaging_materials import PACKAGING_MATERIAL_CALCS
from stitchledger.calc_packing import PACKING_CALCS
from stitchledger.calc_resource_models import RESOURCE_MODEL_CALCS
from stitchledger.calc_schedule_risk import SCHEDULE_RISK_CALCS
from stitchledger.calc_season_models import SEASON_MODEL_CALCS
from stitchledger.calc_sourcing_models import SOURCING_MODEL_CALCS
from stitchledger.calc_storage_models import STORAGE_MODEL_CALCS
from stitchledger.calc_traceability_models import TRACEABILITY_MODEL_CALCS
from stitchledger.calc_upkeep_models import UPKEEP_MODEL_CALCS
from stitchledger.calc_utilities import UTILITY_CALCS
from stitchledger.calc_warehouse_models import WAREHOUSE_MODEL_CALCS
from stitchledger.engine import Calc, CalcResult, Values, ceil, floor, grouped, pct
from stitchledger.errors import out_of_range

C = grouped("planning")


@C("booked_minutes available_minutes")
def capacity_load(values: Values) -> CalcResult:
    """Booked standard minutes against available line minutes."""
    booked = values.decimal("booked_minutes")
    available = values.positive("available_minutes")
    capacity_load_value = pct(booked, available)
    return (
        "overloaded"
        if capacity_load_value > 100
        else "tight"
        if capacity_load_value > 90
        else "available"
    ), {"load_pct": capacity_load_value, "free_minutes": v.quantize(available - booked)}


@C("quantity:i smv_minutes operators:i shift_minutes efficiency_bp:bp")
def production_days(values: Values) -> dict[str, object]:
    """Working days to sew an order on one line at planned efficiency."""
    qty = Decimal(values.integer("quantity"))
    smv = values.positive("smv_minutes")
    production_days_operators = Decimal(values.integer("operators"))
    minutes = values.positive("shift_minutes")
    efficiency = values.bp_frac("efficiency_bp")
    if production_days_operators <= 0 or efficiency <= 0:
        raise out_of_range("operators and efficiency must be positive")
    daily = production_days_operators * minutes * efficiency / smv
    production_days_value = qty / daily
    return {
        "daily_output": v.quantize(daily),
        "production_days": v.quantize(production_days_value),
        "whole_days": ceil(production_days_value),
    }


@C("fabric_days:i trim_days:i production_days:i finishing_days:i transit_days:i overlap_days:i=0")
def lead_time(values: Values) -> dict[str, object]:
    """Total critical-path days with overlapping stages credited once."""
    stages = [
        values.integer(name)
        for name in (
            "fabric_days",
            "trim_days",
            "production_days",
            "finishing_days",
            "transit_days",
        )
    ]
    overlap = values.integer("overlap_days")
    lead_time_total = max(stages[0], stages[1]) + stages[2] + stages[3] + stages[4] - overlap
    if lead_time_total < 0:
        raise out_of_range("overlap exceeds the critical path")
    return {"critical_path_days": lead_time_total, "material_days": max(stages[0], stages[1])}


@C("quantity:i pieces_per_carton:i carton_weight_kg=12")
def carton_count(values: Values) -> dict[str, object]:
    """Cartons and gross weight."""
    qty = values.integer("quantity")
    per_carton = values.positive_int("pieces_per_carton")
    cartons = -(-qty // per_carton)
    return {
        "cartons": cartons,
        "last_carton_pieces": qty - (cartons - 1) * per_carton if cartons else 0,
        "gross_weight_kg": v.quantize(Decimal(cartons) * values.decimal("carton_weight_kg")),
    }


@C("length_cm width_cm height_cm cartons:i actual_weight_kg volumetric_divisor=5000")
def carton_volume(values: Values) -> dict[str, object]:
    """Cubic metres and volumetric weight for a carton consignment."""
    length = values.positive("length_cm")
    width = values.positive("width_cm")
    height = values.positive("height_cm")
    cartons = Decimal(values.integer("cartons"))
    cbm_each = length * width * height / Decimal(1_000_000)
    divisor = values.positive("volumetric_divisor")
    volumetric_kg = length * width * height / divisor * cartons
    actual_kg = values.decimal("actual_weight_kg")
    return {
        "cbm_each": v.quantize(cbm_each, "0.0001"),
        "total_cbm": v.quantize(cbm_each * cartons, "0.0001"),
        "volumetric_weight_kg": v.quantize(volumetric_kg),
        "chargeable_weight_kg": v.quantize(max(volumetric_kg, actual_kg)),
    }


@C("total_cbm container_cbm=67.7")
def container_fill(values: Values) -> dict[str, object]:
    """Containers and fill rate."""
    cbm = values.decimal("total_cbm")
    container_fill_capacity = values.positive("container_cbm")
    containers = ceil(cbm / container_fill_capacity)
    return {
        "containers": int(containers),
        "fill_pct": pct(cbm, container_fill_capacity * containers) if containers else Decimal(0),
        "spare_cbm": v.quantize(container_fill_capacity * containers - cbm),
    }


@C("total:i weight_a weight_b weight_c")
def ratio_allocation(values: Values) -> dict[str, object]:
    """Split a quantity by three ratio weights, largest remainder wins."""
    ratio_allocation_total = values.integer("total")
    weights = [values.decimal(name) for name in ("weight_a", "weight_b", "weight_c")]
    if sum(weights) <= 0:
        raise out_of_range("ratio weights must sum above zero")
    exact = [Decimal(ratio_allocation_total) * weight / sum(weights) for weight in weights]
    floors = [floor(item) for item in exact]
    remainder = ratio_allocation_total - sum(floors)
    order = sorted(range(3), key=lambda idx: exact[idx] - floors[idx], reverse=True)
    for idx in order[:remainder]:
        floors[idx] += 1
    return {"a": floors[0], "b": floors[1], "c": floors[2], "total": sum(floors)}


@C("daily_demand_sd lead_time_days:i z=1.65")
def safety_stock(values: Values) -> dict[str, object]:
    """Safety stock from demand variability over lead time (z-score model)."""
    daily_sd = float(values.decimal("daily_demand_sd"))
    lead_days = values.integer("lead_time_days")
    z = float(values.decimal("z"))
    stock = z * daily_sd * math.sqrt(lead_days)
    return {"safety_stock_units": math.ceil(stock), "exact_units": v.quantize(Decimal(str(stock)))}


@C("daily_usage lead_time_days:i safety_stock:i=0")
def reorder_point(values: Values) -> dict[str, object]:
    """When to reorder trims."""
    daily = values.decimal("daily_usage")
    lead = Decimal(values.integer("lead_time_days"))
    safety = Decimal(values.integer("safety_stock"))
    return {
        "reorder_point": v.quantize(daily * lead + safety),
        "lead_time_demand": v.quantize(daily * lead),
    }


@C("annual_demand order_cost_cents:i holding_cost_cents_per_unit_year:i")
def eoq(values: Values) -> dict[str, object]:
    """Economic order quantity for trims and packaging."""
    annual = float(values.decimal("annual_demand"))
    order_cost = float(values.integer("order_cost_cents"))
    holding = float(values.integer("holding_cost_cents_per_unit_year"))
    if annual <= 0 or holding <= 0:
        raise out_of_range("annual demand and holding cost must be positive")
    qty = math.sqrt(2 * annual * order_cost / holding)
    return {"eoq_units": math.ceil(qty), "orders_per_year": v.quantize(Decimal(str(annual / qty)))}


@C("first_unit_minutes cumulative_units:i learning_rate_pct=85")
def learning_curve(values: Values) -> dict[str, object]:
    """Unit time after cumulative output doubles at a learning rate."""
    first = values.positive("first_unit_minutes")
    units = values.integer("cumulative_units")
    learning_curve_rate = float(values.decimal("learning_rate_pct")) / 100
    if units <= 0 or not 0 < learning_curve_rate <= 1:
        raise out_of_range("units positive and learning rate in (0,100]")
    exponent = math.log(learning_curve_rate) / math.log(2)
    unit_time = float(first) * units**exponent
    return {
        "unit_minutes": v.quantize(Decimal(str(unit_time)), "0.0001"),
        "improvement_pct": v.quantize(Decimal(str((1 - unit_time / float(first)) * 100))),
    }


@C("operators_required:i absence_bp:bp")
def absenteeism_cover(values: Values) -> dict[str, object]:
    """Floaters needed so expected attendance still staffs the line."""
    required = Decimal(values.integer("operators_required"))
    absence_bp = values.bp_frac("absence_bp")
    if absence_bp >= 1:
        raise out_of_range("absence rate must be below 100 percent")
    roster = required / (1 - absence_bp)
    return {"roster_operators": ceil(roster), "floaters": ceil(roster) - int(required)}


@C("period_1 period_2 period_3")
def forecast(values: Values) -> dict[str, object]:
    """Weighted moving-average forecast from three recent periods."""
    periods = [values.decimal(name) for name in ("period_1", "period_2", "period_3")]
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


@C("month_demand average_month_demand")
def seasonality(values: Values) -> CalcResult:
    """Seasonal demand index."""
    month = values.decimal("month_demand")
    seasonality_average = values.positive("average_month_demand")
    index = month / seasonality_average
    return "peak" if index > Decimal("1.15") else "trough" if index < Decimal(
        "0.85"
    ) else "normal", {"seasonality_index": v.quantize(index, "0.0001")}


@C("remaining_work_days:i available_days:i")
def slack(values: Values) -> CalcResult:
    """Schedule slack between earliest finish and the ship deadline."""
    remaining = values.integer("remaining_work_days")
    available = values.integer("available_days")
    slack_days = available - remaining
    return "late" if slack_days < 0 else "at_risk" if slack_days <= 2 else "on_track", {
        "slack_days": slack_days,
        "buffer_pct": pct(Decimal(slack_days), Decimal(available)) if available else Decimal(0),
    }


@C(
    "total_pieces:i ordered_s:i ordered_m:i ordered_l:i planned_s_bp:bp planned_m_bp:bp "
    "planned_l_bp:bp"
)
def size_curve_check(values: Values) -> dict[str, object]:
    """Compare an ordered size mix against the planned curve shares."""
    size_curve_total = Decimal(values.positive_int("total_pieces"))
    size_curve_rows = []
    for label in ("s", "m", "l"):
        ordered = Decimal(values.integer(f"ordered_{label}"))
        planned_bp = Decimal(values.integer(f"planned_{label}_bp")) / 10_000
        size_curve_rows.append(
            {
                "size": label.upper(),
                "ordered": int(ordered),
                "ordered_pct": pct(ordered, size_curve_total),
                "planned_pct": v.quantize(planned_bp * 100),
                "variance_pieces": int(ordered - size_curve_total * planned_bp),
            }
        )
    return {"rows": size_curve_rows, "total_pieces": int(size_curve_total)}


@C("quantity:i smv_minutes working_days:i shift_minutes=480 efficiency_bp:bp=8000")
def operators_for_date(values: Values) -> dict[str, object]:
    """Operators needed to finish a quantity in the working days left."""
    operators_for_quantity = Decimal(values.integer("quantity"))
    smv = values.positive("smv_minutes")
    operators_for_days = values.integer("working_days")
    minutes = values.positive("shift_minutes")
    efficiency = Decimal(values.integer("efficiency_bp")) / 10000
    if operators_for_days <= 0 or efficiency <= 0:
        raise out_of_range("working_days and efficiency must be positive")
    required_minutes = operators_for_quantity * smv / efficiency
    per_operator = minutes * operators_for_days
    operators_for_operators = math.ceil(required_minutes / per_operator)
    return {
        "required_minutes": v.quantize(required_minutes, "0.01"),
        "minutes_per_operator": v.quantize(per_operator, "0.01"),
        "operators_required": operators_for_operators,
        "utilisation_pct": pct(required_minutes, per_operator * operators_for_operators),
    }


PLANNING_CALCS: tuple[Calc, ...] = (
    C.calcs
    + LOGISTICS_CALCS
    + DISPATCH_CALCS
    + PACKING_CALCS
    + CONTINUITY_CALCS
    + UTILITY_CALCS
    + SCHEDULE_RISK_CALCS
    + OPTIMISATION_CALCS
    + FORECAST_CALCS
    + CAPACITY_MODEL_CALCS
    + RESOURCE_MODEL_CALCS
    + LOGISTICS_MODEL_CALCS
    + STORAGE_MODEL_CALCS
    + FLOW_MODEL_CALCS
    + UPKEEP_MODEL_CALCS
    + ENERGY_MODEL_CALCS
    + PACKAGING_MATERIAL_CALCS
    + CUT_ORDER_MODEL_CALCS
    + CIRCULAR_MODEL_CALCS
    + FREIGHT_MODEL_CALCS
    + WAREHOUSE_MODEL_CALCS
    + TRACEABILITY_MODEL_CALCS
    + SEASON_MODEL_CALCS
    + SOURCING_MODEL_CALCS
)
