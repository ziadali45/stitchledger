"""Resource arithmetic: electrical load, motors, steam and standby power.

Utility bills and utility capacity are decided by peaks, part-load
efficiency and autonomy under outage, not by monthly averages. Each
calculator states the load model it uses so an engineer can replace
the assumption with metered values instead of trusting a hidden one.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("planning")


@C("hourly_kw:t demand_rate_cents_per_kw:i energy_rate_cents_per_kwh")
def utility_load_profile(values: Values) -> dict[str, object]:
    """Peak, load factor and bill split for an hourly demand profile.

    Demand charges follow the highest hour while energy charges
    follow the area under the curve; a spiky profile pays for
    capacity it rarely uses. Load factor names that spikiness.
    """
    hourly_loads = values.decimal_list("hourly_kw")
    if len(hourly_loads) > 24:
        raise unusable("out_of_range", "hourly_kw names at most 24 hourly averages")
    peak_kw = max(hourly_loads)
    if peak_kw <= 0:
        raise unusable("out_of_range", "hourly_kw must contain a positive load")
    energy_kwh = sum(hourly_loads, Decimal(0))
    average_kw = energy_kwh / len(hourly_loads)
    load_factor = average_kw / peak_kw
    demand_charge = peak_kw * values.positive_int("demand_rate_cents_per_kw")
    energy_charge = energy_kwh * values.decimal("energy_rate_cents_per_kwh")
    return verdict_payload(
        "peak_dominated" if load_factor < Decimal("0.5") else "load_levelled",
        hours=len(hourly_loads),
        peak_kw=v.quantize(peak_kw),
        average_kw=v.quantize(average_kw),
        energy_kwh=v.quantize(energy_kwh),
        load_factor_pct=pct(average_kw, peak_kw),
        demand_charge_cents=ceil(demand_charge),
        energy_charge_cents=ceil(energy_charge),
        total_charge_cents=ceil(demand_charge + energy_charge),
    )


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
    shaft_kw = values.positive("motor_kw") * values.bp_frac("load_bp")
    old_efficiency = values.bp_frac("old_efficiency_bp")
    new_efficiency = values.bp_frac("new_efficiency_bp")
    if old_efficiency <= 0 or new_efficiency <= old_efficiency:
        raise unusable("out_of_range", "new_efficiency_bp must exceed a positive old_efficiency_bp")
    motor_efficiency_hours = values.positive_int("hours_per_year")
    tariff = values.decimal("tariff_cents_per_kwh")
    upgrade_cost = Decimal(values.positive_int("upgrade_cost_cents"))
    old_input_kw = shaft_kw / old_efficiency
    new_input_kw = shaft_kw / new_efficiency
    saved_kwh = (old_input_kw - new_input_kw) * motor_efficiency_hours
    annual_saving = saved_kwh * tariff
    if annual_saving <= 0:
        raise unusable("out_of_range", "tariff_cents_per_kwh must price the saved energy")
    payback_years = upgrade_cost / annual_saving
    return verdict_payload(
        "upgrade_pays" if payback_years <= 3 else "upgrade_slow",
        shaft_kw=v.quantize(shaft_kw, "0.0001"),
        old_input_kw=v.quantize(old_input_kw, "0.0001"),
        new_input_kw=v.quantize(new_input_kw, "0.0001"),
        saved_kwh_per_year=v.quantize(saved_kwh),
        annual_saving_cents=ceil(annual_saving),
        payback_years=v.quantize(payback_years),
    )


@C("steam_demand_kg_h:t boiler_capacity_kg_h blowdown_bp:bp=300 reserve_bp:bp=1000")
def boiler_steam_balance(values: Values) -> dict[str, object]:
    """Boiler headroom at peak steam demand including blowdown loss.

    Dyeing and finishing peaks coincide often enough that average
    steam demand cannot size a boiler. Blowdown adds a stated share
    on top of process demand, and reserve capacity is checked at
    the peak hour rather than across the day.
    """
    hourly_demand = values.decimal_list("steam_demand_kg_h")
    if len(hourly_demand) > 24:
        raise unusable("out_of_range", "steam_demand_kg_h names at most 24 hourly averages")
    boiler_steam_capacity = values.positive("boiler_capacity_kg_h")
    blowdown = values.bp_frac("blowdown_bp")
    reserve = values.bp_frac("reserve_bp")
    peak_demand = max(hourly_demand)
    average_demand = sum(hourly_demand, Decimal(0)) / len(hourly_demand)
    gross_peak = peak_demand * (1 + blowdown)
    required_capacity = gross_peak * (1 + reserve)
    return verdict_payload(
        "boiler_short" if boiler_steam_capacity < required_capacity else "boiler_adequate",
        hours=len(hourly_demand),
        peak_demand_kg_h=v.quantize(peak_demand),
        average_demand_kg_h=v.quantize(average_demand),
        blowdown_at_peak_kg_h=v.quantize(peak_demand * blowdown),
        gross_peak_kg_h=v.quantize(gross_peak),
        peak_utilisation_pct=pct(gross_peak, boiler_steam_capacity),
        required_capacity_kg_h=v.quantize(required_capacity),
        headroom_kg_h=v.quantize(boiler_steam_capacity - gross_peak),
    )


@C("tank_litres load_bp:bp full_load_litres_per_hour outage_hours=24")
def generator_fuel_autonomy(values: Values) -> dict[str, object]:
    """Generator running hours from tank size and part-load fuel use.

    Fuel burn does not fall to zero at light load: this model burns
    thirty percent of full-load consumption before useful load, then
    scales the remainder with load. Autonomy is compared with the
    outage window the factory must survive without a fuel delivery.
    """
    tank = values.positive("tank_litres")
    generator_fuel_load = values.bp_frac("load_bp")
    if generator_fuel_load <= 0:
        raise unusable("out_of_range", "load_bp must state a positive generator load")
    full_load_burn = values.positive("full_load_litres_per_hour")
    outage_hours = values.positive("outage_hours")
    burn_per_hour = full_load_burn * (Decimal("0.3") + Decimal("0.7") * generator_fuel_load)
    autonomy_hours = tank / burn_per_hour
    fuel_for_outage = burn_per_hour * outage_hours
    return verdict_payload(
        "fuel_short" if autonomy_hours < outage_hours else "fuel_adequate",
        burn_litres_per_hour=v.quantize(burn_per_hour, "0.0001"),
        autonomy_hours=v.quantize(autonomy_hours),
        fuel_for_outage_litres=v.quantize(fuel_for_outage),
        shortfall_litres=v.quantize(max(fuel_for_outage - tank, Decimal(0))),
        tank_turns_for_outage=ceil(fuel_for_outage / tank),
    )


@C(
    "area_m2 envelope_w_per_m2=45 occupants:i machine_kw lighting_kw=0 "
    "solar_gain_kw=0 installed_tons margin_bp:bp=1000"
)
def hvac_heat_load(values: Values) -> dict[str, object]:
    """Cooling load from envelope, people, machines, lights and sun.

    Sewing halls gain heat from motors and occupants as much as from
    the roof; sizing on floor area alone undersizes the plant. Each
    gain is stated separately, a design margin is added once, and
    installed tons are compared with the margined requirement.
    """
    area = values.positive("area_m2")
    envelope_kw = area * values.decimal("envelope_w_per_m2") / 1000
    occupant_kw = Decimal(values.positive_int("occupants")) * Decimal("0.075")
    internal_kw = values.decimal("machine_kw") + values.decimal("lighting_kw")
    solar_kw = values.decimal("solar_gain_kw")
    sensible_kw = envelope_kw + occupant_kw + internal_kw + solar_kw
    required_kw = sensible_kw * (1 + values.bp_frac("margin_bp"))
    required_tons = required_kw / Decimal("3.517")
    installed_tons = values.positive("installed_tons")
    return verdict_payload(
        "cooling_short" if installed_tons < required_tons else "cooling_adequate",
        envelope_kw=v.quantize(envelope_kw),
        occupant_kw=v.quantize(occupant_kw),
        internal_kw=v.quantize(internal_kw),
        sensible_load_kw=v.quantize(sensible_kw),
        required_kw=v.quantize(required_kw),
        required_tons=v.quantize(required_tons),
        installed_tons=v.quantize(installed_tons),
        headroom_tons=v.quantize(installed_tons - required_tons),
        indicative_airflow_cfm=ceil(required_tons * 400),
    )


@C(
    "capacity_kwp sun_hours_per_day derate_bp:bp self_consumption_bp:bp "
    "tariff_cents_per_kwh export_tariff_cents_per_kwh=0 install_cost_cents:i"
)
def solar_rooftop_yield(values: Values) -> dict[str, object]:
    """Rooftop solar yield and value split by self-consumption.

    A kilowatt-hour used behind the meter avoids the retail tariff
    while an exported one earns the export rate, so the same array
    pays back at different speeds depending on daytime load match.
    Derating covers temperature, soiling and inverter losses once.
    """
    solar_rooftop_capacity = values.positive("capacity_kwp")
    sun_hours = values.positive("sun_hours_per_day")
    if sun_hours > 24:
        raise unusable("out_of_range", "sun_hours_per_day cannot exceed 24")
    derate = values.bp_frac("derate_bp")
    self_share = values.bp_frac("self_consumption_bp")
    daily_kwh = solar_rooftop_capacity * sun_hours * (1 - derate)
    annual_kwh = daily_kwh * 365
    annual_value = annual_kwh * (
        self_share * values.decimal("tariff_cents_per_kwh")
        + (1 - self_share) * values.decimal("export_tariff_cents_per_kwh")
    )
    if annual_value <= 0:
        raise unusable("out_of_range", "tariffs must price the generated energy")
    install_cost = Decimal(values.positive_int("install_cost_cents"))
    payback_years = install_cost / annual_value
    return verdict_payload(
        "solar_pays" if payback_years <= 6 else "solar_slow",
        daily_kwh=v.quantize(daily_kwh),
        annual_kwh=v.quantize(annual_kwh),
        self_consumed_kwh=v.quantize(annual_kwh * self_share),
        exported_kwh=v.quantize(annual_kwh * (1 - self_share)),
        annual_value_cents=ceil(annual_value),
        payback_years=v.quantize(payback_years),
    )


@C(
    "fixtures:i old_watts new_watts hours_per_day days_per_year:i "
    "tariff_cents_per_kwh fixture_cost_cents:i occupancy_saving_bp:bp=0"
)
def lighting_energy_audit(values: Values) -> dict[str, object]:
    """Lighting retrofit savings from wattage, hours and occupancy control.

    LED savings are often quoted at full burning hours; occupancy
    control cuts the new installation's hours further, so both
    effects are separated and the retrofit cost is charged against
    the combined, honestly stated saving.
    """
    fixtures = values.positive_int("fixtures")
    old_watts = values.positive("old_watts")
    new_watts = values.positive("new_watts")
    if new_watts >= old_watts:
        raise unusable("out_of_range", "new_watts must be below old_watts for a retrofit")
    lighting_energy_hours = values.positive("hours_per_day")
    if lighting_energy_hours > 24:
        raise unusable("out_of_range", "hours_per_day cannot exceed 24")
    lighting_energy_days = values.positive_int("days_per_year")
    if lighting_energy_days > 366:
        raise unusable("out_of_range", "days_per_year cannot exceed 366")
    occupancy_saving = values.bp_frac("occupancy_saving_bp")
    old_kwh = Decimal(fixtures) * old_watts * lighting_energy_hours * lighting_energy_days / 1000
    new_kwh = (
        Decimal(fixtures)
        * new_watts
        * lighting_energy_hours
        * (1 - occupancy_saving)
        * lighting_energy_days
        / 1000
    )
    saved_kwh = old_kwh - new_kwh
    annual_saving = saved_kwh * values.decimal("tariff_cents_per_kwh")
    if annual_saving <= 0:
        raise unusable("out_of_range", "tariff_cents_per_kwh must price the saved energy")
    retrofit_cost = Decimal(fixtures * values.positive_int("fixture_cost_cents"))
    payback_years = retrofit_cost / annual_saving
    return verdict_payload(
        "lighting_pays" if payback_years <= 3 else "lighting_slow",
        old_kwh_per_year=v.quantize(old_kwh),
        new_kwh_per_year=v.quantize(new_kwh),
        saved_kwh_per_year=v.quantize(saved_kwh),
        saved_pct=pct(saved_kwh, old_kwh),
        annual_saving_cents=ceil(annual_saving),
        retrofit_cost_cents=ceil(retrofit_cost),
        payback_years=v.quantize(payback_years),
    )


@C("flow_m3_per_hour head_m pump_efficiency_bp:bp hours:i tariff_cents_per_kwh")
def water_pumping_energy(values: Values) -> dict[str, object]:
    """Pumping energy from flow, head and wire-to-water efficiency.

    Hydraulic power is density times gravity times flow times head;
    dividing by pump efficiency gives electrical draw. Specific
    energy per cubic metre lets a dyehouse compare borehole, reuse
    and municipal supply on one number.
    """
    flow = values.positive("flow_m3_per_hour")
    head = values.positive("head_m")
    efficiency = values.bp_frac("pump_efficiency_bp")
    if efficiency <= 0:
        raise unusable("out_of_range", "pump_efficiency_bp must be positive")
    water_pumping_hours = values.positive_int("hours")
    hydraulic_kw = Decimal("9.81") * (flow / 3600) * head
    electrical_kw = hydraulic_kw / efficiency
    energy_kwh = electrical_kw * water_pumping_hours
    volume_m3 = flow * water_pumping_hours
    return verdict_payload(
        "pumping_efficient" if efficiency >= Decimal("0.65") else "pumping_wasteful",
        hydraulic_kw=v.quantize(hydraulic_kw, "0.0001"),
        electrical_kw=v.quantize(electrical_kw, "0.0001"),
        volume_m3=v.quantize(volume_m3),
        energy_kwh=v.quantize(energy_kwh),
        specific_energy_kwh_per_m3=v.quantize(energy_kwh / volume_m3, "0.0001"),
        energy_cost_cents=ceil(energy_kwh * values.decimal("tariff_cents_per_kwh")),
    )


RESOURCE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
