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
from stitchledger.errors import out_of_range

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


@C("distance_m speed_m_min doors:i")
def evacuation_travel_time(values: Values) -> CalcResult:
    """Travel time to the nearest exit at walking speed, per door load.

    Flow time queues at doors; travel time walks to them. The sum
    is the evacuation estimate, and distance against a 45-metre
    travel limit is the layout check behind it.
    """
    distance_m = values.positive("distance_m")
    speed = values.positive("speed_m_min")
    door_count = values.positive_int("doors")
    travel_minutes = distance_m / speed
    return "travel_long" if distance_m > 45 else "travel_within_limit", {
        "travel_minutes": v.quantize(travel_minutes),
        "travel_seconds": v.quantize(travel_minutes * 60),
        "metres_per_door": v.quantize(distance_m / door_count),
    }


@C("tank_litres demand_l_min reserve_minutes:i")
def sprinkler_tank_duration(values: Values) -> CalcResult:
    """Sprinkler tank duration at design demand against reserve time.

    Tank volume divided by demand is how long sprinklers run
    before the tank empties; against the required reserve it
    states whether storage or demand is the shortfall.
    """
    tank_litres = values.positive("tank_litres")
    demand = values.positive("demand_l_min")
    reserve_minutes = values.positive_int("reserve_minutes")
    duration = tank_litres / demand
    return "tank_short" if duration < reserve_minutes else "tank_held", {
        "duration_minutes": v.quantize(duration),
        "required_litres": v.quantize(demand * reserve_minutes),
        "margin_litres": v.quantize(tank_litres - demand * reserve_minutes),
    }


@C("fabric_kg ignition_temp_c ambient_c")
def fabric_ignition_margin(values: Values) -> CalcResult:
    """Ignition temperature margin over the hottest ambient exposure.

    Stored fabric near heat sources lives on the gap between
    ambient peak and ignition; the margin in degrees, with the
    mass at risk, ranks which store needs separation first.
    """
    fabric_kg = values.positive("fabric_kg")
    ignition_temp = values.positive("ignition_temp_c")
    ambient_temp = values.positive("ambient_c")
    margin = ignition_temp - ambient_temp
    return "ignition_close" if margin < 100 else "ignition_distant", {
        "margin_c": v.quantize(margin),
        "fabric_kg": v.quantize(fabric_kg),
        "margin_pct_of_ignition": v.quantize(margin * 100 / ignition_temp),
    }


@C("workers:i trained:i drills_per_year:i")
def fire_drill_coverage(values: Values) -> CalcResult:
    """Trained-worker share and drill frequency against the roster.

    Evacuation plans assume trained marshals on every shift;
    trained share at the stated drill frequency states whether
    coverage is a roster fact or a certificate on the wall.
    """
    worker_count = values.positive_int("workers")
    trained_count = values.positive_int("trained")
    drill_count = values.positive_int("drills_per_year")
    if trained_count > worker_count:
        raise out_of_range("trained cannot exceed workers", field="trained")
    trained_share = Decimal(trained_count) / worker_count
    return "coverage_thin" if trained_share < Decimal("0.1") else "coverage_held", {
        "trained_pct": v.quantize(trained_share * 100),
        "workers_per_trained": v.quantize(Decimal(worker_count) / trained_count),
        "drills_per_year": drill_count,
    }


@C("hose_length_m pressure_bar nozzle_mm")
def hose_reel_reach(values: Values) -> CalcResult:
    """Hose-reel jet reach estimate from pressure and nozzle size.

    Jet range grows with pressure and nozzle diameter; reach
    against hose length states the radius one reel actually
    protects before a second reel is the answer.
    """
    hose_length = values.positive("hose_length_m")
    pressure = values.positive("pressure_bar")
    nozzle_mm = values.positive("nozzle_mm")
    jet_reach = pressure * nozzle_mm / 10
    return "reach_short" if jet_reach < 10 else "reach_held", {
        "jet_reach_m": v.quantize(jet_reach),
        "protected_radius_m": v.quantize(hose_length + jet_reach),
        "hose_length_m": v.quantize(hose_length),
    }


@C("detectors:i area_m2 spacing_m")
def smoke_detector_density(values: Values) -> CalcResult:
    """Smoke detector coverage area each against spacing provision.

    Area per detector against the spacing square states whether
    detection coverage is dense enough to catch a smouldering
    bale before it is a compartment fire.
    """
    detector_count = values.positive_int("detectors")
    area_m2 = values.positive("area_m2")
    spacing_m = values.positive("spacing_m")
    area_each = area_m2 / detector_count
    spacing_area = spacing_m * spacing_m
    return "detection_sparse" if area_each > spacing_area else "detection_dense", {
        "area_per_detector_m2": v.quantize(area_each),
        "spacing_area_m2": v.quantize(spacing_area),
        "required_detectors": ceil(area_m2 / spacing_area),
    }


FIRE_SAFETY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
