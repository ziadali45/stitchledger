"""Utility arithmetic: demand charges, power factor, leaks, effluent.

The tariff lines factories actually get billed on: peak demand,
reactive power penalties, compressed-air and steam losses that run
all night, and the water and chemical load each kilogram of washing
sends to effluent.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("planning")


@C("peak_kw average_kw demand_rate_cents_per_kw energy_kwh:i energy_rate_cents_per_kwh:i")
def peak_demand_charge(values: Values) -> dict[str, object]:
    """Demand charge from peak kW beside the energy charge.

    Load factor (average over peak) shows how spiky the factory is;
    the demand share of the bill is what load shifting can attack.
    """
    peak_demand_peak = values.positive("peak_kw")
    peak_demand_average = values.decimal("average_kw")
    if peak_demand_average > peak_demand_peak:
        raise unusable("bad_load", "average_kw cannot exceed peak_kw")
    demand_rate = values.integer("demand_rate_cents_per_kw")
    energy_kwh = values.integer("energy_kwh")
    energy_rate = values.integer("energy_rate_cents_per_kwh")
    demand_charge = peak_demand_peak * demand_rate
    energy_charge = Decimal(energy_kwh * energy_rate)
    peak_demand_total = demand_charge + energy_charge
    return verdict_payload(
        "spiky_load" if peak_demand_average / peak_demand_peak < Decimal("0.5") else "flat_load",
        load_factor_pct=pct(peak_demand_average, peak_demand_peak),
        demand_charge_cents=v.quantize(demand_charge, "1"),
        energy_charge_cents=v.quantize(energy_charge, "1"),
        total_cents=v.quantize(peak_demand_total, "1"),
        demand_share_pct=pct(demand_charge, peak_demand_total) if peak_demand_total else "0.00",
    )


@C("apparent_kva power_factor_bp:bp target_bp:bp=9500 penalty_cents_per_kvar:i=0")
def power_factor_penalty(values: Values) -> dict[str, object]:
    """Reactive power above target power factor, priced per kvar.

    Real power is apparent times power factor; the reactive excess
    over the target triangle is what capacitor banks must supply or
    the tariff penalises.
    """
    apparent = values.positive("apparent_kva")
    pf = values.bp_frac("power_factor_bp")
    target = values.bp_frac("target_bp")
    if pf <= 0 or target <= 0:
        raise unusable("out_of_range", "power factor must be positive")
    real_kw = apparent * pf
    # kvar = kW * tan(acos(pf)); computed via sqrt(1-pf^2)/pf.
    reactive = real_kw * (1 - pf * pf).sqrt() / pf
    allowed = real_kw * (1 - target * target).sqrt() / target
    excess = max(reactive - allowed, Decimal(0))
    penalty_rate = values.integer("penalty_cents_per_kvar")
    return verdict_payload(
        "below_target" if excess > 0 else "at_target",
        real_power_kw=v.quantize(real_kw),
        reactive_kvar=v.quantize(reactive),
        allowed_kvar=v.quantize(allowed),
        excess_kvar=v.quantize(excess),
        capacitor_kvar_needed=v.quantize(excess),
        penalty_cents=v.quantize(excess * penalty_rate, "1"),
    )


@C("leak_litres_per_second hours_per_day:i=24 cost_cents_per_kwh:i=12 kw_per_litre_second=0.3")
def air_leak_cost(values: Values) -> dict[str, object]:
    """Compressed-air leak priced as compressor energy, all year.

    A leak runs whenever the header is pressurised, including nights
    and holidays the factory is dark; annualising at stated hours is
    what makes a hiss worth a fitter's visit.
    """
    leak = values.positive("leak_litres_per_second")
    air_leak_hours = values.integer("hours_per_day")
    if not 0 < air_leak_hours <= 24:
        raise unusable("out_of_range", "hours_per_day must be between 1 and 24")
    cost_rate = values.integer("cost_cents_per_kwh")
    kw_per_unit = values.decimal("kw_per_litre_second")
    power_kw = leak * kw_per_unit
    daily_kwh = power_kw * air_leak_hours
    annual_kwh = daily_kwh * 365
    return verdict_payload(
        "fix_the_leak" if annual_kwh * cost_rate > 100000 else "monitor",
        compressor_kw=v.quantize(power_kw),
        daily_kwh=v.quantize(daily_kwh),
        annual_kwh=v.quantize(annual_kwh, "1"),
        annual_cost_cents=v.quantize(annual_kwh * cost_rate, "1"),
    )


@C("leak_kg_per_hour:i hours_per_year:i=8000 steam_cost_cents_per_tonne:i=2500")
def steam_trap_loss(values: Values) -> dict[str, object]:
    """Failed-open steam trap loss as tonnes and money per year."""
    leak = values.integer("leak_kg_per_hour")
    if leak <= 0:
        raise unusable("out_of_range", "leak_kg_per_hour must be positive")
    steam_trap_hours = values.integer("hours_per_year")
    cost_per_tonne = values.integer("steam_cost_cents_per_tonne")
    tonnes = Decimal(leak * steam_trap_hours) / 1000
    return verdict_payload(
        "replace_trap" if tonnes > 100 else "schedule_repair",
        steam_loss_tonnes=v.quantize(tonnes),
        annual_cost_cents=v.quantize(tonnes * cost_per_tonne, "1"),
        daily_loss_kg=leak * 24,
    )


@C("fresh_litres:i reused_litres:i garment_kg")
def water_reuse_ratio(values: Values) -> dict[str, object]:
    """Wash water reuse share and fresh litres per kilogram of garments."""
    fresh = values.integer("fresh_litres")
    reused = values.integer("reused_litres")
    garment_kg = values.positive("garment_kg")
    water_reuse_total = fresh + reused
    if water_reuse_total <= 0:
        raise unusable("out_of_range", "total water must be positive")
    return verdict_payload(
        "strong_reuse" if reused * 2 >= water_reuse_total else "reuse_headroom",
        total_litres=water_reuse_total,
        reuse_share_pct=pct(Decimal(reused), Decimal(water_reuse_total)),
        fresh_litres_per_kg=v.quantize(Decimal(fresh) / garment_kg),
        total_litres_per_kg=v.quantize(Decimal(water_reuse_total) / garment_kg),
    )


@C("chemical_kg effluent_litres:i garment_kg")
def effluent_load(values: Values) -> dict[str, object]:
    """Chemical load concentration and per kilogram of washed garments."""
    chemical = values.decimal("chemical_kg")
    effluent = values.integer("effluent_litres")
    garment_kg = values.positive("garment_kg")
    if effluent <= 0:
        raise unusable("out_of_range", "effluent_litres must be positive")
    concentration_mg_l = chemical * 1000000 / effluent
    return verdict_payload(
        "concentrated" if concentration_mg_l > 5000 else "dilute",
        concentration_mg_per_litre=v.quantize(concentration_mg_l, "1"),
        chemical_g_per_kg_garment=v.quantize(chemical * 1000 / garment_kg),
        effluent_litres_per_kg=v.quantize(Decimal(effluent) / garment_kg),
    )


UTILITY_CALCS: tuple[Calc, ...] = C.calcs
