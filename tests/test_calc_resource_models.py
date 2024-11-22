"""Exact outcomes for resource-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_utility_load_profile_bill_split() -> None:
    params = {
        "hourly_kw": "100,200,300,200",
        "demand_rate_cents_per_kw": "500",
        "energy_rate_cents_per_kwh": "12.5",
    }
    result = run_calc("utility-load-profile", params)
    assert str(result["peak_kw"]) == "300.00"
    assert str(result["average_kw"]) == "200.00"
    assert str(result["energy_kwh"]) == "800.00"
    assert str(result["load_factor_pct"]) == "66.67"
    assert result["demand_charge_cents"] == 150000
    assert result["energy_charge_cents"] == 10000
    assert result["total_charge_cents"] == 160000
    assert result["verdict"] == "load_levelled"
    spiky = run_calc("utility-load-profile", {**params, "hourly_kw": "10,10,300,10"})
    assert spiky["verdict"] == "peak_dominated"
    assert_calc_refusal(
        "utility-load-profile", {**params, "hourly_kw": ",".join(["1"] * 25)}, "out_of_range"
    )


def test_motor_efficiency_upgrade_part_load_payback() -> None:
    params = {
        "motor_kw": "75",
        "load_bp": "8000",
        "old_efficiency_bp": "8800",
        "new_efficiency_bp": "9500",
        "hours_per_year": "6000",
        "tariff_cents_per_kwh": "12",
        "upgrade_cost_cents": "900000",
    }
    result = run_calc("motor-efficiency-upgrade", params)
    assert str(result["shaft_kw"]) == "60.0000"
    assert str(result["old_input_kw"]) == "68.1818"
    assert str(result["new_input_kw"]) == "63.1579"
    assert str(result["saved_kwh_per_year"]) == "30143.54"
    assert result["annual_saving_cents"] == 361723
    assert str(result["payback_years"]) == "2.49"
    assert result["verdict"] == "upgrade_pays"
    assert_calc_refusal(
        "motor-efficiency-upgrade", {**params, "new_efficiency_bp": "8800"}, "out_of_range"
    )


def test_boiler_steam_balance_peak_with_blowdown() -> None:
    params = {"steam_demand_kg_h": "2000,3500,3000", "boiler_capacity_kg_h": "4500"}
    result = run_calc("boiler-steam-balance", params)
    assert str(result["peak_demand_kg_h"]) == "3500.00"
    assert str(result["average_demand_kg_h"]) == "2833.33"
    assert str(result["blowdown_at_peak_kg_h"]) == "105.00"
    assert str(result["gross_peak_kg_h"]) == "3605.00"
    assert str(result["peak_utilisation_pct"]) == "80.11"
    assert str(result["required_capacity_kg_h"]) == "3965.50"
    assert str(result["headroom_kg_h"]) == "895.00"
    assert result["verdict"] == "boiler_adequate"
    short = run_calc("boiler-steam-balance", {**params, "boiler_capacity_kg_h": "3800"})
    assert short["verdict"] == "boiler_short"


def test_generator_fuel_autonomy_part_load_burn() -> None:
    params = {
        "tank_litres": "1000",
        "load_bp": "6000",
        "full_load_litres_per_hour": "80",
        "outage_hours": "24",
    }
    result = run_calc("generator-fuel-autonomy", params)
    assert str(result["burn_litres_per_hour"]) == "57.6000"
    assert str(result["autonomy_hours"]) == "17.36"
    assert str(result["fuel_for_outage_litres"]) == "1382.40"
    assert str(result["shortfall_litres"]) == "382.40"
    assert result["tank_turns_for_outage"] == 2
    assert result["verdict"] == "fuel_short"
    adequate = run_calc("generator-fuel-autonomy", {**params, "tank_litres": "1500"})
    assert adequate["verdict"] == "fuel_adequate"
    assert adequate["shortfall_litres"] == 0


def test_hvac_heat_load_gain_breakdown() -> None:
    params = {
        "area_m2": "2000",
        "occupants": "200",
        "machine_kw": "80",
        "lighting_kw": "20",
        "solar_gain_kw": "30",
        "installed_tons": "80",
    }
    result = run_calc("hvac-heat-load", params)
    assert str(result["envelope_kw"]) == "90.00"
    assert str(result["occupant_kw"]) == "15.00"
    assert str(result["internal_kw"]) == "100.00"
    assert str(result["sensible_load_kw"]) == "235.00"
    assert str(result["required_kw"]) == "258.50"
    assert str(result["required_tons"]) == "73.50"
    assert str(result["headroom_tons"]) == "6.50"
    assert result["indicative_airflow_cfm"] == 29401
    assert result["verdict"] == "cooling_adequate"
    short = run_calc("hvac-heat-load", {**params, "installed_tons": "70"})
    assert short["verdict"] == "cooling_short"


def test_solar_rooftop_yield_self_consumption_value() -> None:
    params = {
        "capacity_kwp": "500",
        "sun_hours_per_day": "5.5",
        "derate_bp": "1500",
        "self_consumption_bp": "8000",
        "tariff_cents_per_kwh": "12",
        "export_tariff_cents_per_kwh": "4",
        "install_cost_cents": "45000000",
    }
    result = run_calc("solar-rooftop-yield", params)
    assert str(result["daily_kwh"]) == "2337.50"
    assert str(result["annual_kwh"]) == "853187.50"
    assert str(result["self_consumed_kwh"]) == "682550.00"
    assert str(result["exported_kwh"]) == "170637.50"
    assert result["annual_value_cents"] == 8873150
    assert str(result["payback_years"]) == "5.07"
    assert result["verdict"] == "solar_pays"
    assert_calc_refusal(
        "solar-rooftop-yield", {**params, "sun_hours_per_day": "25"}, "out_of_range"
    )


def test_lighting_energy_audit_occupancy_saving() -> None:
    params = {
        "fixtures": "400",
        "old_watts": "58",
        "new_watts": "24",
        "hours_per_day": "16",
        "days_per_year": "300",
        "tariff_cents_per_kwh": "12",
        "fixture_cost_cents": "4500",
        "occupancy_saving_bp": "1000",
    }
    result = run_calc("lighting-energy-audit", params)
    assert str(result["old_kwh_per_year"]) == "111360.00"
    assert str(result["new_kwh_per_year"]) == "41472.00"
    assert str(result["saved_kwh_per_year"]) == "69888.00"
    assert str(result["saved_pct"]) == "62.76"
    assert result["annual_saving_cents"] == 838656
    assert result["retrofit_cost_cents"] == 1800000
    assert str(result["payback_years"]) == "2.15"
    assert result["verdict"] == "lighting_pays"
    assert_calc_refusal("lighting-energy-audit", {**params, "new_watts": "58"}, "out_of_range")


def test_water_pumping_energy_specific_energy() -> None:
    params = {
        "flow_m3_per_hour": "120",
        "head_m": "35",
        "pump_efficiency_bp": "7000",
        "hours": "720",
        "tariff_cents_per_kwh": "12",
    }
    result = run_calc("water-pumping-energy", params)
    assert str(result["hydraulic_kw"]) == "11.4450"
    assert str(result["electrical_kw"]) == "16.3500"
    assert str(result["volume_m3"]) == "86400.00"
    assert str(result["energy_kwh"]) == "11772.00"
    assert str(result["specific_energy_kwh_per_m3"]) == "0.1362"
    assert result["energy_cost_cents"] == 141264
    assert result["verdict"] == "pumping_efficient"
    wasteful = run_calc("water-pumping-energy", {**params, "pump_efficiency_bp": "5000"})
    assert wasteful["verdict"] == "pumping_wasteful"
