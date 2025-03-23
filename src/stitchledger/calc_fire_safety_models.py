"""Fire-safety arithmetic for the factory floor and warehouse.

Sprinkler density, extinguisher coverage, evacuation flow, smoke
venting, fire load and emergency lighting are audit quantities with
stated minima. These calculators state the provision against the
requirement so a compliance walk measures instead of eyeballing.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped

C = grouped("quality")


@C("area_m2 density_l_min_m2 heads:i")
def sprinkler_density(values: Values) -> CalcResult:
    """Sprinkler flow demand and flow per head at a design density.

    Design density times protected area is the water demand the
    pump and tank must meet; flow per head checks the selected
    sprinkler against its listing at that demand.
    """
    area_m2 = values.positive("area_m2")
    density = values.positive("density_l_min_m2")
    head_count = values.positive_int("heads")
    demand = area_m2 * density
    return "demand_high" if demand > 2000 else "demand_standard", {
        "demand_l_min": v.quantize(demand),
        "flow_per_head_l_min": v.quantize(demand / head_count),
        "area_per_head_m2": v.quantize(area_m2 / head_count),
    }


@C("area_m2 coverage_per_unit_m2 units:i")
def extinguisher_coverage(values: Values) -> CalcResult:
    """Extinguishers required for an area against units provided.

    Travel-distance rules cap the area one extinguisher covers;
    required units against provided states the shortfall an audit
    would raise before it is raised.
    """
    area_m2 = values.positive("area_m2")
    coverage_each = values.positive("coverage_per_unit_m2")
    provided = values.positive_int("units")
    required = ceil(area_m2 / coverage_each)
    return "extinguishers_short" if provided < required else "extinguishers_covered", {
        "required_units": required,
        "provided_units": provided,
        "shortfall_units": max(required - provided, 0),
    }


@C("occupants:i exit_width_m flow_per_m_min")
def evacuation_flow_time(values: Values) -> CalcResult:
    """Evacuation flow time through the available exit width.

    Occupants divided by exit width times specific flow is the
    queueing time at the doors; against a two-minute target it
    states whether width or headcount is the binding constraint.
    """
    occupant_count = values.positive_int("occupants")
    exit_width = values.positive("exit_width_m")
    specific_flow = values.positive("flow_per_m_min")
    flow_minutes = Decimal(occupant_count) / (exit_width * specific_flow)
    return "evacuation_slow" if flow_minutes > 2 else "evacuation_clear", {
        "flow_minutes": v.quantize(flow_minutes),
        "occupants_per_metre": v.quantize(Decimal(occupant_count) / exit_width),
        "required_width_m": v.quantize(Decimal(occupant_count) / (specific_flow * 2)),
    }


@C("floor_area_m2 vent_ratio_bp:bp vents:i")
def smoke_vent_area(values: Values) -> CalcResult:
    """Smoke vent area required as a share of floor area, per vent.

    Natural smoke venting is sized as a percentage of floor area;
    total vent area and area per vent check the roof provision
    against the stated ratio.
    """
    floor_area = values.positive("floor_area_m2")
    vent_share = values.bp_frac("vent_ratio_bp")
    vent_count = values.positive_int("vents")
    vent_area = floor_area * vent_share
    return "venting_large" if vent_share > Decimal("0.05") else "venting_standard", {
        "vent_area_m2": v.quantize(vent_area),
        "area_per_vent_m2": v.quantize(vent_area / vent_count),
        "vent_ratio_pct": v.quantize(vent_share * 100),
    }


@C("combustible_kg calorific_mj_kg area_m2")
def fire_load_density(values: Values) -> CalcResult:
    """Fire load density of stored combustibles per square metre.

    Mass times calorific value over floor area is the energy a
    compartment fire must dissipate; density bands drive the
    sprinkler and separation requirements that follow.
    """
    combustible_kg = values.positive("combustible_kg")
    calorific = values.positive("calorific_mj_kg")
    area_m2 = values.positive("area_m2")
    density = combustible_kg * calorific / area_m2
    return "fire_load_high" if density > 1000 else "fire_load_moderate", {
        "fire_load_mj": v.quantize(combustible_kg * calorific),
        "density_mj_m2": v.quantize(density),
        "kg_per_m2": v.quantize(combustible_kg / area_m2),
    }


@C("battery_ah load_w voltage")
def emergency_light_duration(values: Values) -> CalcResult:
    """Emergency lighting duration from battery capacity and load.

    Battery amp-hours times voltage is stored energy; divided by
    the lighting load it states the duration against the three
    hours escape lighting is normally required to hold.
    """
    battery_ah = values.positive("battery_ah")
    load_w = values.positive("load_w")
    voltage = values.positive("voltage")
    duration_hours = battery_ah * voltage / load_w
    return "duration_short" if duration_hours < 3 else "duration_held", {
        "stored_wh": v.quantize(battery_ah * voltage),
        "duration_hours": v.quantize(duration_hours),
        "margin_hours": v.quantize(duration_hours - 3),
    }


FIRE_SAFETY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
