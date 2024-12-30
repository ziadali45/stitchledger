"""Sustainability calculator outcomes, hand-verified, plus refusals."""

from __future__ import annotations

from decimal import Decimal

from tests.conftest import calc_cases, calc_refusals

from stitchledger.engine import run_calc


@calc_cases(
    [
        (
            "garment-carbon-footprint",
            {
                "pieces": "10000",
                "fabric_kg_per_piece": "0.25",
                "fabric_factor_kg_co2e_per_kg": "5",
                "energy_kwh_per_piece": "0.4",
                "grid_factor_kg_co2e_per_kwh": "0.5",
                "packaging_kg_co2e_per_piece": "0.05",
            },
            {
                "kg_co2e_per_piece": Decimal("1.5000"),
                "total_kg_co2e": Decimal("15000.00"),
                "total_tonnes_co2e": Decimal("15.0000"),
                "fabric_share_pct": Decimal("83.33"),
                "verdict": "fabric_dominated",
            },
        ),
        (
            "water-recycling-payback",
            {
                "daily_process_water_m3": "100",
                "reuse_bp": "6000",
                "water_rate_cents_per_m3": "80",
                "discharge_rate_cents_per_m3": "40",
                "capex_cents": "10000000",
                "operating_days_year": "300",
                "maintenance_cents_year": "160000",
            },
            {
                "reused_m3_per_day": Decimal("60.0000"),
                "fresh_water_m3_per_day": Decimal("40.0000"),
                "net_annual_saving_cents": Decimal("2000000"),
                "payback_years": Decimal("5.00"),
                "verdict": "reuse_pays_back",
            },
        ),
        (
            "waste-diversion-rate",
            {
                "total_waste_kg": "1000",
                "recycled_kg": "600",
                "reused_kg": "300",
                "landfill_kg": "80",
                "target_bp": "9000",
            },
            {
                "diverted_kg": Decimal("900.000"),
                "unaccounted_kg": Decimal("20.000"),
                "diversion_rate_pct": Decimal("90.00"),
                "verdict": "diversion_target_met",
            },
        ),
        (
            "packaging-plastic-reduction",
            {
                "pieces": "100000",
                "current_g_per_piece": "18",
                "proposed_g_per_piece": "12",
                "resin_factor_kg_co2e_per_kg": "2.5",
                "resin_price_cents_per_kg": "180",
            },
            {
                "saved_plastic_kg": Decimal("600.000"),
                "avoided_kg_co2e": Decimal("1500.00"),
                "resin_saving_cents": Decimal("108000"),
                "reduction_pct": Decimal("33.33"),
                "verdict": "packaging_lightened",
            },
        ),
        (
            "transport-mode-shift",
            {
                "tonnes": "20",
                "distance_km": "800",
                "current_factor_g_per_tonne_km": "90",
                "proposed_factor_g_per_tonne_km": "30",
                "current_rate_cents_per_tonne_km": "12",
                "proposed_rate_cents_per_tonne_km": "9",
            },
            {
                "tonne_km": Decimal("16000.00"),
                "current_kg_co2e": Decimal("1440.00"),
                "proposed_kg_co2e": Decimal("480.00"),
                "saved_kg_co2e": Decimal("960.00"),
                "cost_delta_cents": Decimal("-48000"),
                "verdict": "shift_saves_both",
            },
        ),
        (
            "renewable-electricity-share",
            {
                "total_kwh": "500000",
                "solar_kwh": "180000",
                "purchased_renewable_kwh": "70000",
                "grid_factor_kg_co2e_per_kwh": "0.5",
            },
            {
                "renewable_kwh": Decimal("250000.000"),
                "residual_grid_kwh": Decimal("250000.000"),
                "renewable_share_pct": Decimal("50.00"),
                "avoided_kg_co2e": Decimal("125000.00"),
                "residual_kg_co2e": Decimal("125000.00"),
                "verdict": "majority_renewable",
            },
        ),
        (
            "effluent-reuse-balance",
            {
                "inflow_m3_day": "120",
                "treatment_loss_bp": "1000",
                "reuse_demand_m3_day": "90",
                "discharge_limit_m3_day": "25",
            },
            {
                "treated_m3_day": Decimal("108.0000"),
                "reused_m3_day": Decimal("90.0000"),
                "discharge_m3_day": Decimal("18.0000"),
                "reuse_shortfall_m3_day": Decimal("0.0000"),
                "verdict": "effluent_balanced",
            },
        ),
        (
            "deadstock-reuse-value",
            {
                "fabric_metres": "5000",
                "usable_bp": "8000",
                "replacement_rate_cents_per_m": "350",
                "storage_months": "6",
                "storage_rate_cents_per_m_month": "2",
                "testing_cost_cents": "40000",
            },
            {
                "usable_metres": Decimal("4000.000"),
                "unusable_metres": Decimal("1000.000"),
                "gross_replacement_value_cents": Decimal("1400000"),
                "storage_cost_cents": Decimal("60000"),
                "net_reuse_value_cents": Decimal("1300000"),
                "verdict": "reuse_worthwhile",
            },
        ),
    ],
    group="production",
)
def test_sustainability_model_cases() -> None:
    pass


@calc_refusals(
    [
        (
            "water-recycling-payback",
            {
                "daily_process_water_m3": "100",
                "reuse_bp": "0",
                "water_rate_cents_per_m3": "80",
                "discharge_rate_cents_per_m3": "40",
                "capex_cents": "1000",
                "operating_days_year": "300",
                "maintenance_cents_year": "0",
            },
            "out_of_range",
        ),
        (
            "waste-diversion-rate",
            {
                "total_waste_kg": "100",
                "recycled_kg": "70",
                "reused_kg": "40",
                "landfill_kg": "0",
                "target_bp": "9000",
            },
            "out_of_range",
        ),
        (
            "packaging-plastic-reduction",
            {
                "pieces": "100",
                "current_g_per_piece": "12",
                "proposed_g_per_piece": "12",
                "resin_factor_kg_co2e_per_kg": "2.5",
                "resin_price_cents_per_kg": "180",
            },
            "out_of_range",
        ),
        (
            "transport-mode-shift",
            {
                "tonnes": "20",
                "distance_km": "800",
                "current_factor_g_per_tonne_km": "30",
                "proposed_factor_g_per_tonne_km": "90",
                "current_rate_cents_per_tonne_km": "12",
                "proposed_rate_cents_per_tonne_km": "9",
            },
            "out_of_range",
        ),
        (
            "renewable-electricity-share",
            {
                "total_kwh": "100",
                "solar_kwh": "80",
                "purchased_renewable_kwh": "30",
                "grid_factor_kg_co2e_per_kwh": "0.5",
            },
            "out_of_range",
        ),
        (
            "effluent-reuse-balance",
            {
                "inflow_m3_day": "120",
                "treatment_loss_bp": "10000",
                "reuse_demand_m3_day": "90",
                "discharge_limit_m3_day": "25",
            },
            "out_of_range",
        ),
        (
            "deadstock-reuse-value",
            {
                "fabric_metres": "5000",
                "usable_bp": "0",
                "replacement_rate_cents_per_m": "350",
                "storage_months": "6",
                "storage_rate_cents_per_m_month": "2",
                "testing_cost_cents": "40000",
            },
            "out_of_range",
        ),
    ]
)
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
