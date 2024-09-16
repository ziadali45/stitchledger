"""Exact outcomes for utility calculators."""

from __future__ import annotations

import pytest
from tests.conftest import assert_calc_case, assert_calc_refusal

CASES = [
    (
        "peak-demand-charge",
        {
            "peak_kw": "500",
            "average_kw": "200",
            "demand_rate_cents_per_kw": "1500",
            "energy_kwh": "100000",
            "energy_rate_cents_per_kwh": "12",
        },
        {
            "load_factor_pct": "40.00",
            "demand_charge_cents": "750000",
            "energy_charge_cents": "1200000",
            "total_cents": "1950000",
            "demand_share_pct": "38.46",
            "verdict": "spiky_load",
        },
    ),
    (
        "peak-demand-charge",
        {
            "peak_kw": "500",
            "average_kw": "400",
            "demand_rate_cents_per_kw": "1500",
            "energy_kwh": "100000",
            "energy_rate_cents_per_kwh": "12",
        },
        {"load_factor_pct": "80.00", "verdict": "flat_load"},
    ),
    (
        # 500kVA at pf 0.80 is the 3-4-5 triangle: 400kW, 300kvar.
        # Allowed at pf 0.95 is 400 * tan(acos 0.95) = 131.47kvar.
        "power-factor-penalty",
        {
            "apparent_kva": "500",
            "power_factor_bp": "8000",
            "target_bp": "9500",
            "penalty_cents_per_kvar": "800",
        },
        {
            "real_power_kw": "400.00",
            "reactive_kvar": "300.00",
            "allowed_kvar": "131.47",
            "excess_kvar": "168.53",
            "penalty_cents": "134821",
            "verdict": "below_target",
        },
    ),
    (
        "power-factor-penalty",
        {"apparent_kva": "500", "power_factor_bp": "9600", "penalty_cents_per_kvar": "800"},
        {"excess_kvar": "0.00", "penalty_cents": "0", "verdict": "at_target"},
    ),
    (
        "air-leak-cost",
        {
            "leak_litres_per_second": "10",
            "hours_per_day": "24",
            "cost_cents_per_kwh": "12",
            "kw_per_litre_second": "0.3",
        },
        {
            "compressor_kw": "3.00",
            "daily_kwh": "72.00",
            "annual_kwh": "26280",
            "annual_cost_cents": "315360",
            "verdict": "fix_the_leak",
        },
    ),
    (
        "air-leak-cost",
        {"leak_litres_per_second": "1", "hours_per_day": "16", "cost_cents_per_kwh": "12"},
        {"annual_kwh": "1752", "annual_cost_cents": "21024", "verdict": "monitor"},
    ),
    (
        "steam-trap-loss",
        {"leak_kg_per_hour": "50", "hours_per_year": "8000", "steam_cost_cents_per_tonne": "2500"},
        {
            "steam_loss_tonnes": "400.00",
            "annual_cost_cents": "1000000",
            "daily_loss_kg": 1200,
            "verdict": "replace_trap",
        },
    ),
    (
        "steam-trap-loss",
        {"leak_kg_per_hour": "5"},
        {"steam_loss_tonnes": "40.00", "annual_cost_cents": "100000", "verdict": "schedule_repair"},
    ),
    (
        "water-reuse-ratio",
        {"fresh_litres": "3000", "reused_litres": "7000", "garment_kg": "1250"},
        {
            "total_litres": 10000,
            "reuse_share_pct": "70.00",
            "fresh_litres_per_kg": "2.40",
            "total_litres_per_kg": "8.00",
            "verdict": "strong_reuse",
        },
    ),
    (
        "water-reuse-ratio",
        {"fresh_litres": "8000", "reused_litres": "2000", "garment_kg": "1250"},
        {"reuse_share_pct": "20.00", "fresh_litres_per_kg": "6.40", "verdict": "reuse_headroom"},
    ),
    (
        "effluent-load",
        {"chemical_kg": "7.5", "effluent_litres": "3000", "garment_kg": "375"},
        {
            "concentration_mg_per_litre": "2500",
            "chemical_g_per_kg_garment": "20.00",
            "effluent_litres_per_kg": "8.00",
            "verdict": "dilute",
        },
    ),
    (
        "effluent-load",
        {"chemical_kg": "30", "effluent_litres": "3000", "garment_kg": "375"},
        {"concentration_mg_per_litre": "10000", "verdict": "concentrated"},
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_utility_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    assert_calc_case(name, params, expected, "planning")


REFUSALS = [
    (
        "peak-demand-charge",
        {
            "peak_kw": "200",
            "average_kw": "500",
            "demand_rate_cents_per_kw": "1500",
            "energy_kwh": "1000",
            "energy_rate_cents_per_kwh": "12",
        },
        "bad_load",
    ),
    ("air-leak-cost", {"leak_litres_per_second": "10", "hours_per_day": "25"}, "out_of_range"),
    (
        "water-reuse-ratio",
        {"fresh_litres": "0", "reused_litres": "0", "garment_kg": "100"},
        "out_of_range",
    ),
]


@pytest.mark.parametrize(("name", "params", "code"), REFUSALS)
def test_utility_calculator_refusals(name: str, params: dict[str, str], code: str) -> None:
    assert_calc_refusal(name, params, code)
