"""Fire-safety arithmetic for the factory floor and warehouse.

Sprinkler density, extinguisher coverage, evacuation flow, smoke
venting, fire load and emergency lighting are audit quantities with
stated minima. These calculators state the provision against the
requirement so a compliance walk measures instead of eyeballing.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped
from stitchledger.errors import out_of_range

C = grouped("quality")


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


C.models(
    "sprinkler-density|area_m2 density_l_min_m2 heads:i|area_m2:positive:area_m2,"
    "density:positive:density_l_min_m2,head_count:positive_int:heads|demand=area_m2 * density|"
    "demand_high demand_standard demand > 2000|demand_l_min=v.quantize(demand);"
    "flow_per_head_l_min=v.quantize(demand / head_count);area_per_head_m2=v.quantize(area_m2 / "
    "head_count)|Sprinkler flow demand and flow per head at a design density.~Design density "
    "times protected area is the water demand the pump and tank must meet, flow per head "
    "checks the selected sprinkler against its listing at that demand.",
    "extinguisher-coverage|area_m2 coverage_per_unit_m2 units:i|area_m2:positive:area_m2,"
    "coverage_each:positive:coverage_per_unit_m2,provided:positive_int:units|"
    "required=ceil(area_m2 / coverage_each)|extinguishers_short extinguishers_covered provided "
    "< required|required_units=required;provided_units=provided;shortfall_units=max(required - "
    "provided, 0)|Extinguishers required for an area against units provided.~Travel-distance "
    "rules cap the area one extinguisher covers, required units against provided states the "
    "shortfall an audit would raise before it is raised.",
    "evacuation-flow-time|occupants:i exit_width_m flow_per_m_min|"
    "occupant_count:positive_int:occupants,exit_width:positive:exit_width_m,"
    "specific_flow:positive:flow_per_m_min|flow_minutes=Decimal(occupant_count) / (exit_width "
    "* specific_flow)|evacuation_slow evacuation_clear flow_minutes > 2|"
    "flow_minutes=v.quantize(flow_minutes);"
    "occupants_per_metre=v.quantize(Decimal(occupant_count) / exit_width);"
    "required_width_m=v.quantize(Decimal(occupant_count) / (specific_flow * 2))|Evacuation "
    "flow time through the available exit width.~Occupants divided by exit width times "
    "specific flow is the queueing time at the doors, against a two-minute target it states "
    "whether width or headcount is the binding constraint.",
    "smoke-vent-area|floor_area_m2 vent_ratio_bp:bp vents:i|floor_area:positive:floor_area_m2,"
    "vent_share:bp_frac:vent_ratio_bp,vent_count:positive_int:vents|vent_area=floor_area * "
    "vent_share|venting_large venting_standard vent_share > Decimal('0.05')|"
    "vent_area_m2=v.quantize(vent_area);area_per_vent_m2=v.quantize(vent_area / vent_count);"
    "vent_ratio_pct=v.quantize(vent_share * 100)|Smoke vent area required as a share of floor "
    "area, per vent.~Natural smoke venting is sized as a percentage of floor area, total vent "
    "area and area per vent check the roof provision against the stated ratio.",
    "fire-load-density|combustible_kg calorific_mj_kg area_m2|"
    "combustible_kg:positive:combustible_kg,calorific:positive:calorific_mj_kg,"
    "area_m2:positive:area_m2|density=combustible_kg * calorific / area_m2|fire_load_high "
    "fire_load_moderate density > 1000|fire_load_mj=v.quantize(combustible_kg * calorific);"
    "density_mj_m2=v.quantize(density);kg_per_m2=v.quantize(combustible_kg / area_m2)|Fire "
    "load density of stored combustibles per square metre.~Mass times calorific value over "
    "floor area is the energy a compartment fire must dissipate, density bands drive the "
    "sprinkler and separation requirements that follow.",
    "emergency-light-duration|battery_ah load_w voltage|battery_ah:positive:battery_ah,"
    "load_w:positive:load_w,voltage:positive:voltage|duration_hours=battery_ah * voltage / "
    "load_w|duration_short duration_held duration_hours < 3|stored_wh=v.quantize(battery_ah * "
    "voltage);duration_hours=v.quantize(duration_hours);margin_hours=v.quantize(duration_hours "
    "- 3)|Emergency lighting duration from battery capacity and load.~Battery amp-hours times "
    "voltage is stored energy, divided by the lighting load it states the duration against the "
    "three hours escape lighting is normally required to hold.",
    "evacuation-travel-time|distance_m speed_m_min doors:i|distance_m:positive:distance_m,"
    "speed:positive:speed_m_min,door_count:positive_int:doors|travel_minutes=distance_m / "
    "speed|travel_long travel_within_limit distance_m > 45|"
    "travel_minutes=v.quantize(travel_minutes);travel_seconds=v.quantize(travel_minutes * 60);"
    "metres_per_door=v.quantize(distance_m / door_count)|Travel time to the nearest exit at "
    "walking speed, per door load.~Flow time queues at doors, travel time walks to them. The "
    "sum is the evacuation estimate, and distance against a 45-metre travel limit is the "
    "layout check behind it.",
    "sprinkler-tank-duration|tank_litres demand_l_min reserve_minutes:i|"
    "tank_litres:positive:tank_litres,demand:positive:demand_l_min,"
    "reserve_minutes:positive_int:reserve_minutes|duration=tank_litres / demand|tank_short "
    "tank_held duration < reserve_minutes|duration_minutes=v.quantize(duration);"
    "required_litres=v.quantize(demand * reserve_minutes);margin_litres=v.quantize(tank_litres "
    "- demand * reserve_minutes)|Sprinkler tank duration at design demand against reserve "
    "time.~Tank volume divided by demand is how long sprinklers run before the tank empties, "
    "against the required reserve it states whether storage or demand is the shortfall.",
    "fabric-ignition-margin|fabric_kg ignition_temp_c ambient_c|fabric_kg:positive:fabric_kg,"
    "ignition_temp:positive:ignition_temp_c,ambient_temp:positive:ambient_c|"
    "margin=ignition_temp - ambient_temp|ignition_close ignition_distant margin < 100|"
    "margin_c=v.quantize(margin);fabric_kg=v.quantize(fabric_kg);"
    "margin_pct_of_ignition=v.quantize(margin * 100 / ignition_temp)|Ignition temperature "
    "margin over the hottest ambient exposure.~Stored fabric near heat sources lives on the "
    "gap between ambient peak and ignition, the margin in degrees, with the mass at risk, "
    "ranks which store needs separation first.",
    "hose-reel-reach|hose_length_m pressure_bar nozzle_mm|hose_length:positive:hose_length_m,"
    "pressure:positive:pressure_bar,nozzle_mm:positive:nozzle_mm|jet_reach=pressure * "
    "nozzle_mm / 10|reach_short reach_held jet_reach < 10|jet_reach_m=v.quantize(jet_reach);"
    "protected_radius_m=v.quantize(hose_length + jet_reach);"
    "hose_length_m=v.quantize(hose_length)|Hose-reel jet reach estimate from pressure and "
    "nozzle size.~Jet range grows with pressure and nozzle diameter, reach against hose length "
    "states the radius one reel actually protects before a second reel is the answer.",
    "smoke-detector-density|detectors:i area_m2 spacing_m|"
    "detector_count:positive_int:detectors,area_m2:positive:area_m2,"
    "spacing_m:positive:spacing_m|area_each=area_m2 / detector_count;spacing_area=spacing_m * "
    "spacing_m|detection_sparse detection_dense area_each > spacing_area|"
    "area_per_detector_m2=v.quantize(area_each);spacing_area_m2=v.quantize(spacing_area);"
    "required_detectors=ceil(area_m2 / spacing_area)|Smoke detector coverage area each against "
    "spacing provision.~Area per detector against the spacing square states whether detection "
    "coverage is dense enough to catch a smouldering bale before it is a compartment fire.",
)

FIRE_SAFETY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
