"""Exact outcomes for resource-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_utility_load_profile_bill_split() -> None:
    utility_load_params = {
        "hourly_kw": "100,200,300,200",
        "demand_rate_cents_per_kw": "500",
        "energy_rate_cents_per_kwh": "12.5",
    }
    utility_load_result = run_calc("utility-load-profile", utility_load_params)
    assert str(utility_load_result["peak_kw"]) == "300.00"
    assert str(utility_load_result["average_kw"]) == "200.00"
    assert str(utility_load_result["energy_kwh"]) == "800.00"
    assert str(utility_load_result["load_factor_pct"]) == "66.67"
    assert utility_load_result["demand_charge_cents"] == 150000
    assert utility_load_result["energy_charge_cents"] == 10000
    assert utility_load_result["total_charge_cents"] == 160000
    assert utility_load_result["verdict"] == "load_levelled"
    spiky = run_calc("utility-load-profile", {**utility_load_params, "hourly_kw": "10,10,300,10"})
    assert spiky["verdict"] == "peak_dominated"
    assert_calc_refusal(
        "utility-load-profile",
        {**utility_load_params, "hourly_kw": ",".join(["1"] * 25)},
        "out_of_range",
    )


def test_motor_efficiency_upgrade_part_load_payback() -> None:
    motor_efficiency_params = {
        "motor_kw": "75",
        "load_bp": "8000",
        "old_efficiency_bp": "8800",
        "new_efficiency_bp": "9500",
        "hours_per_year": "6000",
        "tariff_cents_per_kwh": "12",
        "upgrade_cost_cents": "900000",
    }
    motor_efficiency_result = run_calc("motor-efficiency-upgrade", motor_efficiency_params)
    assert str(motor_efficiency_result["shaft_kw"]) == "60.0000"
    assert str(motor_efficiency_result["old_input_kw"]) == "68.1818"
    assert str(motor_efficiency_result["new_input_kw"]) == "63.1579"
    assert str(motor_efficiency_result["saved_kwh_per_year"]) == "30143.54"
    assert motor_efficiency_result["annual_saving_cents"] == 361723
    assert str(motor_efficiency_result["payback_years"]) == "2.49"
    assert motor_efficiency_result["verdict"] == "upgrade_pays"
    assert_calc_refusal(
        "motor-efficiency-upgrade",
        {**motor_efficiency_params, "new_efficiency_bp": "8800"},
        "out_of_range",
    )


def test_boiler_steam_balance_peak_with_blowdown() -> None:
    boiler_steam_params = {"steam_demand_kg_h": "2000,3500,3000", "boiler_capacity_kg_h": "4500"}
    boiler_steam_result = run_calc("boiler-steam-balance", boiler_steam_params)
    assert str(boiler_steam_result["peak_demand_kg_h"]) == "3500.00"
    assert str(boiler_steam_result["average_demand_kg_h"]) == "2833.33"
    assert str(boiler_steam_result["blowdown_at_peak_kg_h"]) == "105.00"
    assert str(boiler_steam_result["gross_peak_kg_h"]) == "3605.00"
    assert str(boiler_steam_result["peak_utilisation_pct"]) == "80.11"
    assert str(boiler_steam_result["required_capacity_kg_h"]) == "3965.50"
    assert str(boiler_steam_result["headroom_kg_h"]) == "895.00"
    assert boiler_steam_result["verdict"] == "boiler_adequate"
    short = run_calc(
        "boiler-steam-balance", {**boiler_steam_params, "boiler_capacity_kg_h": "3800"}
    )
    assert short["verdict"] == "boiler_short"


def test_generator_fuel_autonomy_part_load_burn() -> None:
    generator_fuel_params = {
        "tank_litres": "1000",
        "load_bp": "6000",
        "full_load_litres_per_hour": "80",
        "outage_hours": "24",
    }
    generator_fuel_result = run_calc("generator-fuel-autonomy", generator_fuel_params)
    assert str(generator_fuel_result["burn_litres_per_hour"]) == "57.6000"
    assert str(generator_fuel_result["autonomy_hours"]) == "17.36"
    assert str(generator_fuel_result["fuel_for_outage_litres"]) == "1382.40"
    assert str(generator_fuel_result["shortfall_litres"]) == "382.40"
    assert generator_fuel_result["tank_turns_for_outage"] == 2
    assert generator_fuel_result["verdict"] == "fuel_short"
    adequate = run_calc("generator-fuel-autonomy", {**generator_fuel_params, "tank_litres": "1500"})
    assert adequate["verdict"] == "fuel_adequate"
    assert adequate["shortfall_litres"] == 0


def test_hvac_heat_load_gain_breakdown() -> None:
    hvac_heat_params = {
        "area_m2": "2000",
        "occupants": "200",
        "machine_kw": "80",
        "lighting_kw": "20",
        "solar_gain_kw": "30",
        "installed_tons": "80",
    }
    hvac_heat_result = run_calc("hvac-heat-load", hvac_heat_params)
    assert str(hvac_heat_result["envelope_kw"]) == "90.00"
    assert str(hvac_heat_result["occupant_kw"]) == "15.00"
    assert str(hvac_heat_result["internal_kw"]) == "100.00"
    assert str(hvac_heat_result["sensible_load_kw"]) == "235.00"
    assert str(hvac_heat_result["required_kw"]) == "258.50"
    assert str(hvac_heat_result["required_tons"]) == "73.50"
    assert str(hvac_heat_result["headroom_tons"]) == "6.50"
    assert hvac_heat_result["indicative_airflow_cfm"] == 29401
    assert hvac_heat_result["verdict"] == "cooling_adequate"
    short = run_calc("hvac-heat-load", {**hvac_heat_params, "installed_tons": "70"})
    assert short["verdict"] == "cooling_short"


def test_solar_rooftop_yield_self_consumption_value() -> None:
    solar_rooftop_params = {
        "capacity_kwp": "500",
        "sun_hours_per_day": "5.5",
        "derate_bp": "1500",
        "self_consumption_bp": "8000",
        "tariff_cents_per_kwh": "12",
        "export_tariff_cents_per_kwh": "4",
        "install_cost_cents": "45000000",
    }
    solar_rooftop_result = run_calc("solar-rooftop-yield", solar_rooftop_params)
    assert str(solar_rooftop_result["daily_kwh"]) == "2337.50"
    assert str(solar_rooftop_result["annual_kwh"]) == "853187.50"
    assert str(solar_rooftop_result["self_consumed_kwh"]) == "682550.00"
    assert str(solar_rooftop_result["exported_kwh"]) == "170637.50"
    assert solar_rooftop_result["annual_value_cents"] == 8873150
    assert str(solar_rooftop_result["payback_years"]) == "5.07"
    assert solar_rooftop_result["verdict"] == "solar_pays"
    assert_calc_refusal(
        "solar-rooftop-yield", {**solar_rooftop_params, "sun_hours_per_day": "25"}, "out_of_range"
    )


def test_lighting_energy_audit_occupancy_saving() -> None:
    lighting_energy_params = {
        "fixtures": "400",
        "old_watts": "58",
        "new_watts": "24",
        "hours_per_day": "16",
        "days_per_year": "300",
        "tariff_cents_per_kwh": "12",
        "fixture_cost_cents": "4500",
        "occupancy_saving_bp": "1000",
    }
    lighting_energy_result = run_calc("lighting-energy-audit", lighting_energy_params)
    assert str(lighting_energy_result["old_kwh_per_year"]) == "111360.00"
    assert str(lighting_energy_result["new_kwh_per_year"]) == "41472.00"
    assert str(lighting_energy_result["saved_kwh_per_year"]) == "69888.00"
    assert str(lighting_energy_result["saved_pct"]) == "62.76"
    assert lighting_energy_result["annual_saving_cents"] == 838656
    assert lighting_energy_result["retrofit_cost_cents"] == 1800000
    assert str(lighting_energy_result["payback_years"]) == "2.15"
    assert lighting_energy_result["verdict"] == "lighting_pays"
    assert_calc_refusal(
        "lighting-energy-audit", {**lighting_energy_params, "new_watts": "58"}, "out_of_range"
    )


def test_water_pumping_energy_specific_energy() -> None:
    water_pumping_params = {
        "flow_m3_per_hour": "120",
        "head_m": "35",
        "pump_efficiency_bp": "7000",
        "hours": "720",
        "tariff_cents_per_kwh": "12",
    }
    water_pumping_result = run_calc("water-pumping-energy", water_pumping_params)
    assert str(water_pumping_result["hydraulic_kw"]) == "11.4450"
    assert str(water_pumping_result["electrical_kw"]) == "16.3500"
    assert str(water_pumping_result["volume_m3"]) == "86400.00"
    assert str(water_pumping_result["energy_kwh"]) == "11772.00"
    assert str(water_pumping_result["specific_energy_kwh_per_m3"]) == "0.1362"
    assert water_pumping_result["energy_cost_cents"] == 141264
    assert water_pumping_result["verdict"] == "pumping_efficient"
    wasteful = run_calc(
        "water-pumping-energy", {**water_pumping_params, "pump_efficiency_bp": "5000"}
    )
    assert wasteful["verdict"] == "pumping_wasteful"
