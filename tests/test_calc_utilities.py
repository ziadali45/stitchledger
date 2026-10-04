"""Exact outcomes for utility calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

UTILITIES_CASES = calc_rows(
    "peak-demand-charge|"
    "peak_kw,average_kw,demand_rate_cents_per_kw,energy_kwh,energy_rate_cents_per_kwh",
    "500;200;1500;100000;12|load_factor_pct=40.00;demand_charge_cents=750000;"
    "energy_charge_cents=1200000;total_cents=1950000;demand_share_pct=38.46;verdict=spiky_load",
    "500;400;1500;100000;12|load_factor_pct=80.00;verdict=flat_load",
    "power-factor-penalty|apparent_kva,power_factor_bp,target_bp,penalty_cents_per_kvar",
    "500;8000;9500;800|real_power_kw=400.00;reactive_kvar=300.00;allowed_kvar=131.47;"
    "excess_kvar=168.53;penalty_cents=134821;verdict=below_target",
    "power-factor-penalty|apparent_kva,power_factor_bp,penalty_cents_per_kvar",
    "500;9600;800|excess_kvar=0.00;penalty_cents=0;verdict=at_target",
    "air-leak-cost|leak_litres_per_second,hours_per_day,cost_cents_per_kwh,kw_per_litre_second",
    "10;24;12;0.3|compressor_kw=3.00;daily_kwh=72.00;annual_kwh=26280;annual_cost_cents=315360;"
    "verdict=fix_the_leak",
    "air-leak-cost|leak_litres_per_second,hours_per_day,cost_cents_per_kwh",
    "1;16;12|annual_kwh=1752;annual_cost_cents=21024;verdict=monitor",
    "steam-trap-loss|leak_kg_per_hour,hours_per_year,steam_cost_cents_per_tonne",
    "50;8000;2500|steam_loss_tonnes=400.00;annual_cost_cents=1000000;daily_loss_kg=1200;"
    "verdict=replace_trap",
    "steam-trap-loss|leak_kg_per_hour",
    "5|steam_loss_tonnes=40.00;annual_cost_cents=100000;verdict=schedule_repair",
    "water-reuse-ratio|fresh_litres,reused_litres,garment_kg",
    "3000;7000;1250|total_litres=10000;reuse_share_pct=70.00;fresh_litres_per_kg=2.40;"
    "total_litres_per_kg=8.00;verdict=strong_reuse",
    "8000;2000;1250|reuse_share_pct=20.00;fresh_litres_per_kg=6.40;verdict=reuse_headroom",
    "effluent-load|chemical_kg,effluent_litres,garment_kg",
    "7.5;3000;375|concentration_mg_per_litre=2500;chemical_g_per_kg_garment=20.00;"
    "effluent_litres_per_kg=8.00;verdict=dilute",
    "30;3000;375|concentration_mg_per_litre=10000;verdict=concentrated",
)


@calc_cases(UTILITIES_CASES, "planning")
def test_utility_calculator_exact_outcomes() -> None:
    pass


UTILITIES_REFUSALS = refusal_rows(
    "peak-demand-charge|peak_kw=200;average_kw=500;demand_rate_cents_per_kw=1500;energy_kwh=1000;"
    "energy_rate_cents_per_kwh=12|bad_load",
    "air-leak-cost|leak_litres_per_second=10;hours_per_day=25",
    "water-reuse-ratio|fresh_litres=0;reused_litres=0;garment_kg=100",
)


@calc_refusals(UTILITIES_REFUSALS)
def test_utility_calculator_refusals() -> None:
    pass
