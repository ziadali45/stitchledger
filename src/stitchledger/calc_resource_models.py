"""Resource arithmetic: electrical load, motors, steam and standby power.

Utility bills and utility capacity are decided by peaks, part-load
efficiency and autonomy under outage, not by monthly averages. Each
calculator states the load model it uses so an engineer can replace
the assumption with metered values instead of trusting a hidden one.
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
    pct,
    positive,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("planning")


@C("hourly_kw:t demand_rate_cents_per_kw:i energy_rate_cents_per_kwh")
def utility_load_profile(values: Values) -> dict[str, object]:
    """Peak, load factor and bill split for an hourly demand profile.

    Demand charges follow the highest hour while energy charges
    follow the area under the curve; a spiky profile pays for
    capacity it rarely uses. Load factor names that spikiness.
    """
    hourly_loads = decimal_list(values, "hourly_kw")
    if len(hourly_loads) > 24:
        raise unusable("out_of_range", "hourly_kw names at most 24 hourly averages")
    peak_kw = max(hourly_loads)
    if peak_kw <= 0:
        raise unusable("out_of_range", "hourly_kw must contain a positive load")
    energy_kwh = sum(hourly_loads, Decimal(0))
    average_kw = energy_kwh / len(hourly_loads)
    load_factor = average_kw / peak_kw
    demand_charge = peak_kw * positive_int(values, "demand_rate_cents_per_kw")
    energy_charge = energy_kwh * d(values, "energy_rate_cents_per_kwh")
    return {
        "hours": len(hourly_loads),
        "peak_kw": v.quantize(peak_kw),
        "average_kw": v.quantize(average_kw),
        "energy_kwh": v.quantize(energy_kwh),
        "load_factor_pct": pct(average_kw, peak_kw),
        "demand_charge_cents": ceil(demand_charge),
        "energy_charge_cents": ceil(energy_charge),
        "total_charge_cents": ceil(demand_charge + energy_charge),
        "verdict": "peak_dominated" if load_factor < Decimal("0.5") else "load_levelled",
    }


@C(
    "motor_kw load_bp:bp old_efficiency_bp:bp new_efficiency_bp:bp "
    "hours_per_year:i tariff_cents_per_kwh upgrade_cost_cents:i"
)
def motor_efficiency_upgrade(values: Values) -> dict[str, object]:
    """Payback for replacing a motor at its actual shaft load.

    Nameplate kilowatts overstate savings when a motor runs part
    loaded; input power divides shaft load by efficiency at both
    the old and new rating, and only the difference is saved.
    """
    shaft_kw = positive(values, "motor_kw") * bp_frac(values, "load_bp")
    old_efficiency = bp_frac(values, "old_efficiency_bp")
    new_efficiency = bp_frac(values, "new_efficiency_bp")
    if old_efficiency <= 0 or new_efficiency <= old_efficiency:
        raise unusable("out_of_range", "new_efficiency_bp must exceed a positive old_efficiency_bp")
    hours = positive_int(values, "hours_per_year")
    tariff = d(values, "tariff_cents_per_kwh")
    upgrade_cost = Decimal(positive_int(values, "upgrade_cost_cents"))
    old_input_kw = shaft_kw / old_efficiency
    new_input_kw = shaft_kw / new_efficiency
    saved_kwh = (old_input_kw - new_input_kw) * hours
    annual_saving = saved_kwh * tariff
    if annual_saving <= 0:
        raise unusable("out_of_range", "tariff_cents_per_kwh must price the saved energy")
    payback_years = upgrade_cost / annual_saving
    return {
        "shaft_kw": v.quantize(shaft_kw, "0.0001"),
        "old_input_kw": v.quantize(old_input_kw, "0.0001"),
        "new_input_kw": v.quantize(new_input_kw, "0.0001"),
        "saved_kwh_per_year": v.quantize(saved_kwh),
        "annual_saving_cents": ceil(annual_saving),
        "payback_years": v.quantize(payback_years),
        "verdict": "upgrade_pays" if payback_years <= 3 else "upgrade_slow",
    }


@C("steam_demand_kg_h:t boiler_capacity_kg_h blowdown_bp:bp=300 reserve_bp:bp=1000")
def boiler_steam_balance(values: Values) -> dict[str, object]:
    """Boiler headroom at peak steam demand including blowdown loss.

    Dyeing and finishing peaks coincide often enough that average
    steam demand cannot size a boiler. Blowdown adds a stated share
    on top of process demand, and reserve capacity is checked at
    the peak hour rather than across the day.
    """
    hourly_demand = decimal_list(values, "steam_demand_kg_h")
    if len(hourly_demand) > 24:
        raise unusable("out_of_range", "steam_demand_kg_h names at most 24 hourly averages")
    capacity = positive(values, "boiler_capacity_kg_h")
    blowdown = bp_frac(values, "blowdown_bp")
    reserve = bp_frac(values, "reserve_bp")
    peak_demand = max(hourly_demand)
    average_demand = sum(hourly_demand, Decimal(0)) / len(hourly_demand)
    gross_peak = peak_demand * (1 + blowdown)
    required_capacity = gross_peak * (1 + reserve)
    return {
        "hours": len(hourly_demand),
        "peak_demand_kg_h": v.quantize(peak_demand),
        "average_demand_kg_h": v.quantize(average_demand),
        "blowdown_at_peak_kg_h": v.quantize(peak_demand * blowdown),
        "gross_peak_kg_h": v.quantize(gross_peak),
        "peak_utilisation_pct": pct(gross_peak, capacity),
        "required_capacity_kg_h": v.quantize(required_capacity),
        "headroom_kg_h": v.quantize(capacity - gross_peak),
        "verdict": "boiler_short" if capacity < required_capacity else "boiler_adequate",
    }


@C("tank_litres load_bp:bp full_load_litres_per_hour outage_hours=24")
def generator_fuel_autonomy(values: Values) -> dict[str, object]:
    """Generator running hours from tank size and part-load fuel use.

    Fuel burn does not fall to zero at light load: this model burns
    thirty percent of full-load consumption before useful load, then
    scales the remainder with load. Autonomy is compared with the
    outage window the factory must survive without a fuel delivery.
    """
    tank = positive(values, "tank_litres")
    load = bp_frac(values, "load_bp")
    if load <= 0:
        raise unusable("out_of_range", "load_bp must state a positive generator load")
    full_load_burn = positive(values, "full_load_litres_per_hour")
    outage_hours = positive(values, "outage_hours")
    burn_per_hour = full_load_burn * (Decimal("0.3") + Decimal("0.7") * load)
    autonomy_hours = tank / burn_per_hour
    fuel_for_outage = burn_per_hour * outage_hours
    return {
        "burn_litres_per_hour": v.quantize(burn_per_hour, "0.0001"),
        "autonomy_hours": v.quantize(autonomy_hours),
        "fuel_for_outage_litres": v.quantize(fuel_for_outage),
        "shortfall_litres": v.quantize(max(fuel_for_outage - tank, Decimal(0))),
        "tank_turns_for_outage": ceil(fuel_for_outage / tank),
        "verdict": "fuel_short" if autonomy_hours < outage_hours else "fuel_adequate",
    }


RESOURCE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
