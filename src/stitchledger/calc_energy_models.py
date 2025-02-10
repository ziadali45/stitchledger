"""Energy arithmetic: compressed air, motor draw, steam heat, lighting, ventilation,
extraction, generator, diesel."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("planning")

# Sensible heat of water, kJ per kg per degree C.

WATER_KJ_PER_KG_C = Decimal("4.186")


KJ_PER_KWH = Decimal(3600)


@C("leak_litres_per_second hours_per_day days_per_year:i cost_cents_per_m3")
def compressed_air_leak_cost(values: Values) -> dict[str, object]:
    """Annual volume and cost of a compressed-air leak.

    A leak runs whenever the header is pressurised, not only when
    machines sew. Volume is leak rate over pressurised hours; cost
    applies the stated delivered-air price per cubic metre.
    """
    leak = values.positive("leak_litres_per_second")
    hours = values.positive("hours_per_day")
    days = values.positive_int("days_per_year")
    cost_per_m3 = values.positive("cost_cents_per_m3")
    if hours > 24 or days > 366:
        raise out_of_range("hours_per_day within 24 and days_per_year within 366")
    volume_m3 = leak * 3600 * hours * days / 1000
    annual_cost = ceil(volume_m3 * cost_per_m3)
    return verdict_payload(
        "material_leak" if volume_m3 >= 10000 else "minor_leak",
        annual_volume_m3=v.quantize(volume_m3, "0.1"),
        daily_volume_m3=v.quantize(volume_m3 / days, "0.1"),
        annual_cost_cents=annual_cost,
        monthly_cost_cents=ceil(Decimal(annual_cost) / 12),
    )


@C("machines:i motor_kw load_bp:bp=6000 hours_per_day days:i tariff_cents_per_kwh")
def sewing_machine_energy(values: Values) -> dict[str, object]:
    """Sewing-motor energy over a period at stated load factor.

    Nameplate kilowatts overstate draw; the load factor states the
    average share actually drawn while sewing. Energy and cost are
    exact products of machines, load, hours and tariff.
    """
    machines = values.positive_int("machines")
    motor_kw = values.positive("motor_kw")
    load = values.bp_frac("load_bp")
    hours = values.positive("hours_per_day")
    days = values.positive_int("days")
    tariff = values.positive("tariff_cents_per_kwh")
    if load <= 0 or load > 1 or hours > 24:
        raise out_of_range("load_bp inside 1..10000 and hours_per_day within 24")
    kwh = Decimal(machines) * motor_kw * load * hours * days
    return verdict_payload(
        "energy_costed",
        total_kwh=v.quantize(kwh, "0.1"),
        kwh_per_machine_day=v.quantize(kwh / (machines * days), "0.001"),
        connected_kw=v.quantize(Decimal(machines) * motor_kw, "0.1"),
        average_draw_kw=v.quantize(Decimal(machines) * motor_kw * load, "0.1"),
        energy_cost_cents=ceil(kwh * tariff),
    )


@C("steam_kg_per_hour blowdown_bp:bp operating_hours:i makeup_temp_c=25 energy_cost_cents_per_kwh")
def boiler_blowdown_loss(values: Values) -> dict[str, object]:
    """Heat thrown away in boiler blowdown, on sensible-heat basis.

    Blowdown water leaves near boiling; makeup replaces it cold. The
    loss is blowdown mass times 4.186 kJ/kg/C times the rise from
    makeup temperature to 100 C, converted at 3600 kJ per kWh.
    Latent heat is not claimed: this is the floor of the loss.
    """
    steam = values.positive("steam_kg_per_hour")
    blowdown = values.bp_frac("blowdown_bp")
    hours = values.positive_int("operating_hours")
    makeup = values.decimal("makeup_temp_c")
    cost = values.positive("energy_cost_cents_per_kwh")
    if blowdown <= 0 or blowdown >= 1 or makeup < 0 or makeup >= 100:
        raise out_of_range("blowdown_bp inside 1..9999, makeup_temp_c inside 0..99")
    blowdown_kg = steam * blowdown * hours
    kwh = blowdown_kg * WATER_KJ_PER_KG_C * (100 - makeup) / KJ_PER_KWH
    return verdict_payload(
        "blowdown_high" if blowdown > Decimal("0.08") else "blowdown_controlled",
        blowdown_kg=v.quantize(blowdown_kg, "0.1"),
        heat_loss_kwh=v.quantize(kwh, "0.1"),
        heat_loss_cost_cents=ceil(kwh * cost),
        blowdown_pct=v.quantize(blowdown * 100),
    )


@C(
    "steam_kg_per_hour return_bp:bp operating_hours:i "
    "feedwater_temp_c=25 condensate_temp_c=80 energy_cost_cents_per_kwh"
)
def condensate_return_saving(values: Values) -> dict[str, object]:
    """Heat saved by returning condensate instead of cold makeup.

    Returned condensate arrives hot; the saving is returned mass
    times 4.186 kJ/kg/C times its lift over feedwater temperature.
    Condensate at or below feedwater temperature saves nothing and
    is refused rather than reported as a negative saving.
    """
    steam = values.positive("steam_kg_per_hour")
    returned_share = values.bp_frac("return_bp")
    hours = values.positive_int("operating_hours")
    feedwater = values.decimal("feedwater_temp_c")
    condensate = values.decimal("condensate_temp_c")
    cost = values.positive("energy_cost_cents_per_kwh")
    if returned_share <= 0 or returned_share > 1:
        raise out_of_range("return_bp must be inside 1..10000", field="return_bp")
    if condensate <= feedwater:
        raise out_of_range("condensate_temp_c must exceed feedwater_temp_c")
    returned_kg = steam * returned_share * hours
    kwh = returned_kg * WATER_KJ_PER_KG_C * (condensate - feedwater) / KJ_PER_KWH
    return verdict_payload(
        "return_strong" if returned_share >= Decimal("0.7") else "return_weak",
        returned_kg=v.quantize(returned_kg, "0.1"),
        makeup_kg=v.quantize(steam * hours - returned_kg, "0.1"),
        heat_saved_kwh=v.quantize(kwh, "0.1"),
        saving_cents=ceil(kwh * cost),
        return_pct=v.quantize(returned_share * 100),
    )


@C(
    "fixtures:i lumens_per_fixture:i area_m2 utilisation_bp:bp=7000 "
    "maintenance_bp:bp=8000 target_lux=750"
)
def lighting_lux_adequacy(values: Values) -> dict[str, object]:
    """Maintained lux on the sewing floor against a stated target.

    Lumen method: fixture lumens times utilisation and maintenance
    factors over area. Fixtures needed at the same factors price the
    gap; adding fixtures without the factors overpromises lux.
    """
    fixtures = values.positive_int("fixtures")
    lumens = values.positive_int("lumens_per_fixture")
    area = values.positive("area_m2")
    utilisation = values.bp_frac("utilisation_bp")
    maintenance = values.bp_frac("maintenance_bp")
    target = values.positive("target_lux")
    if not (0 < utilisation <= 1 and 0 < maintenance <= 1):
        raise out_of_range("utilisation_bp and maintenance_bp inside 1..10000")
    effective = Decimal(lumens) * utilisation * maintenance
    lux = Decimal(fixtures) * effective / area
    needed = ceil(target * area / effective)
    return verdict_payload(
        "lux_adequate" if lux >= target else "lux_shortfall",
        maintained_lux=v.quantize(lux, "0.1"),
        target_lux=v.quantize(target, "0.1"),
        fixtures_needed=needed,
        extra_fixtures=max(needed - fixtures, 0),
        watts_note="lumens stated per fixture; wattage priced elsewhere",
    )


@C("room_volume_m3 fan_airflow_m3_per_hour fans:i target_ach=6")
def ventilation_air_changes(values: Values) -> dict[str, object]:
    """Air changes per hour against target, fans needed to reach it.

    ACH is total fan airflow over room volume. The fan count that
    reaches target at the same unit airflow states whether the gap
    is one fan or a redesign.
    """
    volume = values.positive("room_volume_m3")
    airflow = values.positive("fan_airflow_m3_per_hour")
    fans = values.positive_int("fans")
    target = values.positive("target_ach")
    ach = Decimal(fans) * airflow / volume
    needed = ceil(target * volume / airflow)
    return verdict_payload(
        "ventilation_adequate" if ach >= target else "ventilation_shortfall",
        air_changes_per_hour=v.quantize(ach),
        target_ach=v.quantize(target),
        total_airflow_m3_per_hour=v.quantize(Decimal(fans) * airflow, "0.1"),
        fans_needed=needed,
        extra_fans=max(needed - fans, 0),
    )


@C("hoods:i face_velocity_m_s hood_area_m2 duct_velocity_m_s=18")
def dust_extraction_airflow(values: Values) -> dict[str, object]:
    """Extraction airflow from hood face velocity, and duct diameter.

    Total flow is hoods times face velocity times hood area. Duct
    area follows from the stated transport velocity, and diameter
    from area, so a main duct can be sized from the hood schedule.
    """
    hoods = values.positive_int("hoods")
    face_velocity = values.positive("face_velocity_m_s")
    hood_area = values.positive("hood_area_m2")
    duct_velocity = values.positive("duct_velocity_m_s")
    flow_m3_s = Decimal(hoods) * face_velocity * hood_area
    duct_area = flow_m3_s / duct_velocity
    diameter = (4 * duct_area / Decimal("3.141592653589793")).sqrt()
    return verdict_payload(
        "extraction_sized",
        airflow_m3_per_second=v.quantize(flow_m3_s, "0.001"),
        airflow_m3_per_hour=v.quantize(flow_m3_s * 3600, "0.1"),
        duct_area_m2=v.quantize(duct_area, "0.001"),
        duct_diameter_m=v.quantize(diameter, "0.001"),
        duct_diameter_mm=v.quantize(diameter * 1000, "0.1"),
    )


@C("rated_kw avg_load_kw peak_load_kw hours:i fuel_litres_per_kwh")
def generator_load_factor(values: Values) -> dict[str, object]:
    """Generator load factor, peak headroom and fuel over a period.

    Diesel sets run badly at both ends: peak above rating trips,
    sustained average under roughly a third of rating wet-stacks.
    Load factor and peak share name which end the set lives at.
    """
    rated = values.positive("rated_kw")
    average = values.positive("avg_load_kw")
    peak = values.positive("peak_load_kw")
    hours = values.positive_int("hours")
    fuel_rate = values.positive("fuel_litres_per_kwh")
    if peak < average:
        raise out_of_range("peak_load_kw must be at least avg_load_kw")
    load_factor = average / rated
    energy = average * hours
    return verdict_payload(
        "overloaded"
        if peak > rated
        else "underloaded"
        if load_factor < Decimal("0.3")
        else "load_healthy",
        load_factor_pct=v.quantize(load_factor * 100),
        peak_share_pct=pct(peak, rated),
        headroom_kw=v.quantize(rated - peak, "0.1"),
        energy_kwh=v.quantize(energy, "0.1"),
        fuel_litres=v.quantize(energy * fuel_rate, "0.1"),
    )


@C("tank_litres usable_bp:bp=9000 consumption_litres_per_hour required_hours=72")
def diesel_storage_autonomy(values: Values) -> dict[str, object]:
    """Generator diesel autonomy from usable tank volume.

    Nameplate tank volume overstates usable fuel: the unusable heel
    and expansion space come off first. Shortfall litres price the
    additional storage a stated autonomy requirement needs.
    """
    tank = values.positive("tank_litres")
    usable_share = values.bp_frac("usable_bp")
    consumption = values.positive("consumption_litres_per_hour")
    required = values.positive("required_hours")
    if usable_share <= 0 or usable_share > 1:
        raise out_of_range("usable_bp must be inside 1..10000", field="usable_bp")
    usable = tank * usable_share
    autonomy = usable / consumption
    shortfall = max(required * consumption - usable, Decimal(0))
    return verdict_payload(
        "autonomy_met" if autonomy >= required else "autonomy_shortfall",
        usable_litres=v.quantize(usable, "0.1"),
        autonomy_hours=v.quantize(autonomy, "0.1"),
        autonomy_days=v.quantize(autonomy / 24),
        required_hours=v.quantize(required, "0.1"),
        shortfall_litres=v.quantize(shortfall, "0.1"),
        tank_litres_needed=v.quantize((required * consumption) / usable_share, "0.1"),
    )


ENERGY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
