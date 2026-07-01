"""Sustainability calculator outcomes, hand-verified, plus refusals."""

from __future__ import annotations

from decimal import Decimal

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

from stitchledger.engine import run_calc

SUSTAINABILITY_CASES = calc_rows(
    "garment-carbon-footprint|pieces,fabric_kg_per_piece,fabric_factor_kg_co2e_per_kg,"
    "energy_kwh_per_piece,grid_factor_kg_co2e_per_kwh,packaging_kg_co2e_per_piece",
    "10000;0.25;5;0.4;0.5;0.05|kg_co2e_per_piece=1.5000;total_kg_co2e=15000.00;"
    "total_tonnes_co2e=15.0000;fabric_share_pct=83.33;verdict=fabric_dominated",
    "water-recycling-payback|daily_process_water_m3,reuse_bp,water_rate_cents_per_m3,"
    "discharge_rate_cents_per_m3,capex_cents,operating_days_year,maintenance_cents_year",
    "100;6000;80;40;10000000;300;160000|reused_m3_per_day=60.0000;fresh_water_m3_per_day=40.0000;"
    "net_annual_saving_cents=2000000;payback_years=5.00;verdict=reuse_pays_back",
    "waste-diversion-rate|total_waste_kg,recycled_kg,reused_kg,landfill_kg,target_bp",
    "1000;600;300;80;9000|diverted_kg=900.000;unaccounted_kg=20.000;diversion_rate_pct=90.00;"
    "verdict=diversion_target_met",
    "packaging-plastic-reduction|pieces,current_g_per_piece,proposed_g_per_piece,"
    "resin_factor_kg_co2e_per_kg,resin_price_cents_per_kg",
    "100000;18;12;2.5;180|saved_plastic_kg=600.000;avoided_kg_co2e=1500.00;"
    "resin_saving_cents=108000;reduction_pct=33.33;verdict=packaging_lightened",
    "transport-mode-shift|tonnes,distance_km,current_factor_g_per_tonne_km,"
    "proposed_factor_g_per_tonne_km,current_rate_cents_per_tonne_km,"
    "proposed_rate_cents_per_tonne_km",
    "20;800;90;30;12;9|tonne_km=16000.00;current_kg_co2e=1440.00;proposed_kg_co2e=480.00;"
    "saved_kg_co2e=960.00;cost_delta_cents=-48000;verdict=shift_saves_both",
    "renewable-electricity-share|total_kwh,solar_kwh,purchased_renewable_kwh,"
    "grid_factor_kg_co2e_per_kwh",
    "500000;180000;70000;0.5|renewable_kwh=250000.000;residual_grid_kwh=250000.000;"
    "renewable_share_pct=50.00;avoided_kg_co2e=125000.00;residual_kg_co2e=125000.00;"
    "verdict=majority_renewable",
    "effluent-reuse-balance|inflow_m3_day,treatment_loss_bp,reuse_demand_m3_day,"
    "discharge_limit_m3_day",
    "120;1000;90;25|treated_m3_day=108.0000;reused_m3_day=90.0000;discharge_m3_day=18.0000;"
    "reuse_shortfall_m3_day=0.0000;verdict=effluent_balanced",
    "deadstock-reuse-value|fabric_metres,usable_bp,replacement_rate_cents_per_m,storage_months,"
    "storage_rate_cents_per_m_month,testing_cost_cents",
    "5000;8000;350;6;2;40000|usable_metres=4000.000;unusable_metres=1000.000;"
    "gross_replacement_value_cents=1400000;storage_cost_cents=60000;net_reuse_value_cents=1300000;"
    "verdict=reuse_worthwhile",
)


@calc_cases(SUSTAINABILITY_CASES, group="production")
def test_sustainability_model_cases() -> None:
    pass


SUSTAINABILITY_REFUSALS = refusal_rows(
    "water-recycling-payback|daily_process_water_m3=100;reuse_bp=0;water_rate_cents_per_m3=80;"
    "discharge_rate_cents_per_m3=40;capex_cents=1000;operating_days_year=300;"
    "maintenance_cents_year=0",
    "waste-diversion-rate|total_waste_kg=100;recycled_kg=70;reused_kg=40;landfill_kg=0;"
    "target_bp=9000",
    "packaging-plastic-reduction|pieces=100;current_g_per_piece=12;proposed_g_per_piece=12;"
    "resin_factor_kg_co2e_per_kg=2.5;resin_price_cents_per_kg=180",
    "transport-mode-shift|tonnes=20;distance_km=800;current_factor_g_per_tonne_km=30;"
    "proposed_factor_g_per_tonne_km=90;current_rate_cents_per_tonne_km=12;"
    "proposed_rate_cents_per_tonne_km=9",
    "renewable-electricity-share|total_kwh=100;solar_kwh=80;purchased_renewable_kwh=30;"
    "grid_factor_kg_co2e_per_kwh=0.5",
    "effluent-reuse-balance|inflow_m3_day=120;treatment_loss_bp=10000;reuse_demand_m3_day=90;"
    "discharge_limit_m3_day=25",
    "deadstock-reuse-value|fabric_metres=5000;usable_bp=0;replacement_rate_cents_per_m=350;"
    "storage_months=6;storage_rate_cents_per_m_month=2;testing_cost_cents=40000",
)


@calc_refusals(SUSTAINABILITY_REFUSALS)
def test_sustainability_model_refusals() -> None:
    pass


def test_water_recycling_without_payback_names_it() -> None:
    result = run_calc(
        "water-recycling-payback",
        {
            "daily_process_water_m3": "10",
            "reuse_bp": "1000",
            "water_rate_cents_per_m3": "10",
            "discharge_rate_cents_per_m3": "0",
            "capex_cents": "1000000",
            "operating_days_year": "300",
            "maintenance_cents_year": "50000",
        },
    )
    assert result["net_annual_saving_cents"] == Decimal("-47000")
    assert result["payback_years"] is None
    assert result["verdict"] == "no_payback"


def test_effluent_over_limit_outranks_shortfall() -> None:
    result = run_calc(
        "effluent-reuse-balance",
        {
            "inflow_m3_day": "200",
            "treatment_loss_bp": "0",
            "reuse_demand_m3_day": "50",
            "discharge_limit_m3_day": "100",
        },
    )
    assert result["discharge_m3_day"] == Decimal("150.0000")
    assert result["verdict"] == "discharge_over_limit"
