"""Utility arithmetic: demand charges, power factor, leaks, effluent.

The tariff lines factories actually get billed on: peak demand,
reactive power penalties, compressed-air and steam losses that run
all night, and the water and chemical load each kilogram of washing
sends to effluent.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, model_rows
from stitchledger.engine import planning as C
from stitchledger.errors import out_of_range

_UTILITIES_MODELS_1 = model_rows("planning",
    "peak-demand-charge|"
    "peak_kw average_kw demand_rate_cents_per_kw energy_kwh:i energy_rate_cents_per_kwh:i|"
    "peak_demand_peak:positive:peak_kw,peak_demand_average:decimal:average_kw,"
    "demand_rate:integer:demand_rate_cents_per_kw,energy_kwh:integer:energy_kwh,"
    "energy_rate:integer:energy_rate_cents_per_kwh|"
    "!2:bad_load:average_kw cannot exceed peak_kw::peak_demand_average > peak_demand_peak;"
    "demand_charge=peak_demand_peak * demand_rate;"
    "energy_charge=Decimal(energy_kwh * energy_rate);"
    "peak_demand_total=demand_charge + energy_charge|"
    "spiky_load flat_load peak_demand_average / peak_demand_peak < Decimal('0.5')|"
    "load_factor_pct=pct(peak_demand_average, peak_demand_peak);"
    "demand_charge_cents=v.quantize(demand_charge, '1');"
    "energy_charge_cents=v.quantize(energy_charge, '1');"
    "total_cents=v.quantize(peak_demand_total, '1');"
    "demand_share_pct=pct(demand_charge, peak_demand_total) if peak_demand_total else '0.00'|"
    "Demand charge from peak kW beside the energy charge.",
)


@C("apparent_kva power_factor_bp:bp target_bp:bp=9500 penalty_cents_per_kvar:i=0")
def power_factor_penalty(values: Values) -> CalcResult:
    """Reactive power above target power factor, priced per kvar.

    Real power is apparent times power factor; the reactive excess
    over the target triangle is what capacitor banks must supply or
    the tariff penalises.
    """
    apparent = values.positive("apparent_kva")
    pf = values.bp_frac("power_factor_bp")
    target = values.bp_frac("target_bp")
    if pf <= 0 or target <= 0:
        raise out_of_range("power factor must be positive")
    real_kw = apparent * pf
    # kvar = kW * tan(acos(pf)); computed via sqrt(1-pf^2)/pf.
    reactive = real_kw * (1 - pf * pf).sqrt() / pf
    allowed = real_kw * (1 - target * target).sqrt() / target
    excess = max(reactive - allowed, Decimal(0))
    penalty_rate = values.integer("penalty_cents_per_kvar")
    return "below_target" if excess > 0 else "at_target", {
        "real_power_kw": v.quantize(real_kw),
        "reactive_kvar": v.quantize(reactive),
        "allowed_kvar": v.quantize(allowed),
        "excess_kvar": v.quantize(excess),
        "capacitor_kvar_needed": v.quantize(excess),
        "penalty_cents": v.quantize(excess * penalty_rate, "1"),
    }


_UTILITIES_MODELS_2 = model_rows("planning",
    "air-leak-cost|"
    "leak_litres_per_second hours_per_day:i=24 cost_cents_per_kwh:i=12 kw_per_litre_second=0.3|"
    "leak:positive:leak_litres_per_second,air_leak_hours:integer:hours_per_day,"
    "cost_rate:integer:cost_cents_per_kwh,kw_per_unit:decimal:kw_per_litre_second|"
    "!2:out_of_range:hours_per_day must be between 1 and 24::not 0 < air_leak_hours <= 24;"
    "power_kw=leak * kw_per_unit;daily_kwh=power_kw * air_leak_hours;"
    "annual_kwh=daily_kwh * 365|fix_the_leak monitor annual_kwh * cost_rate > 100000|"
    "compressor_kw=v.quantize(power_kw);daily_kwh=v.quantize(daily_kwh);"
    "annual_kwh=v.quantize(annual_kwh, '1');"
    "annual_cost_cents=v.quantize(annual_kwh * cost_rate, '1')|"
    "Compressed-air leak priced as compressor energy, all year.",
    "steam-trap-loss|"
    "leak_kg_per_hour:i hours_per_year:i=8000 steam_cost_cents_per_tonne:i=2500|"
    "leak:integer:leak_kg_per_hour,steam_trap_hours:integer:hours_per_year,"
    "cost_per_tonne:integer:steam_cost_cents_per_tonne|"
    "!2:out_of_range:leak_kg_per_hour must be positive::leak <= 0;"
    "tonnes=Decimal(leak * steam_trap_hours) / 1000|"
    "replace_trap schedule_repair tonnes > 100|steam_loss_tonnes=v.quantize(tonnes);"
    "annual_cost_cents=v.quantize(tonnes * cost_per_tonne, '1');daily_loss_kg=leak * 24|"
    "Failed-open steam trap loss as tonnes and money per year.",
    "water-reuse-ratio|fresh_litres:i reused_litres:i garment_kg|fresh:integer:fresh_litres,"
    "reused:integer:reused_litres,garment_kg:positive:garment_kg|water_reuse_total=fresh + "
    "reused;!2:out_of_range:total water must be positive:water_reuse_total <= 0|strong_reuse "
    "reuse_headroom reused * 2 >= water_reuse_total|total_litres=water_reuse_total;"
    "reuse_share_pct=pct(Decimal(reused), Decimal(water_reuse_total));"
    "fresh_litres_per_kg=v.quantize(Decimal(fresh) / garment_kg);"
    "total_litres_per_kg=v.quantize(Decimal(water_reuse_total) / garment_kg)|Wash water reuse "
    "share and fresh litres per kilogram of garments..",
    "effluent-load|chemical_kg effluent_litres:i garment_kg|chemical:decimal:chemical_kg,"
    "effluent:integer:effluent_litres,garment_kg:positive:garment_kg|"
    "!2:out_of_range:effluent_litres must be positive:effluent <= 0;"
    "concentration_mg_l=chemical * 1000000 / effluent|concentrated dilute concentration_mg_l > "
    "5000|concentration_mg_per_litre=v.quantize(concentration_mg_l, '1');"
    "chemical_g_per_kg_garment=v.quantize(chemical * 1000 / garment_kg);"
    "effluent_litres_per_kg=v.quantize(Decimal(effluent) / garment_kg)|Chemical load "
    "concentration and per kilogram of washed garments..",
)

UTILITY_CALCS = calcs_from(__name__) + _UTILITIES_MODELS_1 + _UTILITIES_MODELS_2
