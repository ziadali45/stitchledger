"""Exact outcomes for resource-model calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

RESOURCE_CASES = calc_rows(
    "utility-load-profile|hourly_kw,demand_rate_cents_per_kw,energy_rate_cents_per_kwh",
    "100,200,300,200;500;12.5|peak_kw=300.00;average_kw=200.00;energy_kwh=800.00;"
    "load_factor_pct=66.67;demand_charge_cents=150000;energy_charge_cents=10000;"
    "total_charge_cents=160000;verdict=load_levelled",
    "10,10,300,10;500;12.5|verdict=peak_dominated",
    "motor-efficiency-upgrade|motor_kw,load_bp,old_efficiency_bp,new_efficiency_bp,hours_per_year,"
    "tariff_cents_per_kwh,upgrade_cost_cents",
    "75;8000;8800;9500;6000;12;900000|shaft_kw=60.0000;old_input_kw=68.1818;new_input_kw=63.1579;"
    "saved_kwh_per_year=30143.54;annual_saving_cents=361723;payback_years=2.49;"
    "verdict=upgrade_pays",
    "boiler-steam-balance|steam_demand_kg_h,boiler_capacity_kg_h",
    "2000,3500,3000;4500|peak_demand_kg_h=3500.00;average_demand_kg_h=2833.33;"
    "blowdown_at_peak_kg_h=105.00;gross_peak_kg_h=3605.00;peak_utilisation_pct=80.11;"
    "required_capacity_kg_h=3965.50;headroom_kg_h=895.00;verdict=boiler_adequate",
    "2000,3500,3000;3800|verdict=boiler_short",
    "generator-fuel-autonomy|tank_litres,load_bp,full_load_litres_per_hour,outage_hours",
    "1000;6000;80;24|burn_litres_per_hour=57.6000;autonomy_hours=17.36;"
    "fuel_for_outage_litres=1382.40;shortfall_litres=382.40;tank_turns_for_outage=2;"
    "verdict=fuel_short",
    "1500;6000;80;24|verdict=fuel_adequate;shortfall_litres=0.00",
    "hvac-heat-load|area_m2,occupants,machine_kw,lighting_kw,solar_gain_kw,installed_tons",
    "2000;200;80;20;30;80|envelope_kw=90.00;occupant_kw=15.00;internal_kw=100.00;"
    "sensible_load_kw=235.00;required_kw=258.50;required_tons=73.50;headroom_tons=6.50;"
    "indicative_airflow_cfm=29401;verdict=cooling_adequate",
    "2000;200;80;20;30;70|verdict=cooling_short",
    "solar-rooftop-yield|capacity_kwp,sun_hours_per_day,derate_bp,self_consumption_bp,"
    "tariff_cents_per_kwh,export_tariff_cents_per_kwh,install_cost_cents",
    "500;5.5;1500;8000;12;4;45000000|daily_kwh=2337.50;annual_kwh=853187.50;"
    "self_consumed_kwh=682550.00;exported_kwh=170637.50;annual_value_cents=8873150;"
    "payback_years=5.07;verdict=solar_pays",
    "lighting-energy-audit|fixtures,old_watts,new_watts,hours_per_day,days_per_year,"
    "tariff_cents_per_kwh,fixture_cost_cents,occupancy_saving_bp",
    "400;58;24;16;300;12;4500;1000|old_kwh_per_year=111360.00;new_kwh_per_year=41472.00;"
    "saved_kwh_per_year=69888.00;saved_pct=62.76;annual_saving_cents=838656;"
    "retrofit_cost_cents=1800000;payback_years=2.15;verdict=lighting_pays",
    "water-pumping-energy|flow_m3_per_hour,head_m,pump_efficiency_bp,hours,tariff_cents_per_kwh",
    "120;35;7000;720;12|hydraulic_kw=11.4450;electrical_kw=16.3500;volume_m3=86400.00;"
    "energy_kwh=11772.00;specific_energy_kwh_per_m3=0.1363;energy_cost_cents=141264;"
    "verdict=pumping_efficient",
    "120;35;5000;720;12|verdict=pumping_wasteful",
)

RESOURCE_REFUSALS = refusal_rows(
    "utility-load-profile|hourly_kw=1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1;"
    "demand_rate_cents_per_kw=500;energy_rate_cents_per_kwh=12.5",
    "motor-efficiency-upgrade|motor_kw=75;load_bp=8000;old_efficiency_bp=8800;"
    "new_efficiency_bp=8800;hours_per_year=6000;tariff_cents_per_kwh=12;upgrade_cost_cents=900000",
    "solar-rooftop-yield|capacity_kwp=500;sun_hours_per_day=25;derate_bp=1500;"
    "self_consumption_bp=8000;tariff_cents_per_kwh=12;export_tariff_cents_per_kwh=4;"
    "install_cost_cents=45000000",
    "lighting-energy-audit|fixtures=400;old_watts=58;new_watts=58;hours_per_day=16;"
    "days_per_year=300;tariff_cents_per_kwh=12;fixture_cost_cents=4500;occupancy_saving_bp=1000",
)


@calc_cases(RESOURCE_CASES, group="planning")
def test_resource_model_cases() -> None:
    pass


@calc_refusals(RESOURCE_REFUSALS)
def test_resource_model_refusals() -> None:
    pass
