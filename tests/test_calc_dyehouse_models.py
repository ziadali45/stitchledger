"""Dyehouse calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

DYEHOUSE_CASES = [
    (
        "dyehouse-water-per-kg",
        {"water_litres": "120000", "fabric_kg": "2000", "batches": "10"},
        {"litres_per_kg": "60.00", "verdict": "water_standard"},
    ),
    (
        "dyehouse-effluent-load",
        {"effluent_litres": "100000", "cod_mg_litre": "800", "fabric_kg": "2000"},
        {"cod_kg": "80.0000", "cod_g_per_kg_fabric": "40.00"},
    ),
    (
        "colour-match-delta-e",
        {"delta_l": "0.3", "delta_a": "0.4", "delta_b": "0", "tolerance": "1.0"},
        {"delta_e": "0.5000", "verdict": "shade_matched"},
    ),
    (
        "lab-dip-approval-rate",
        {"dips": "40", "approved": "10", "rounds": "5"},
        {"approval_pct": "25.00", "verdict": "approval_slow"},
    ),
    (
        "dye-batch-right-first-time",
        {"batches": "100", "right_first_time": "88", "redye_cost": "250.00"},
        {"rft_pct": "88.00", "redye_cost_cents": 300000, "verdict": "rft_held"},
    ),
    (
        "chemical-dosing-accuracy",
        {"target_g": "500", "actual_g": "515", "tolerance_bp": "200"},
        {"error_g": "15.00", "error_pct": "3.00", "verdict": "dosing_off"},
    ),
    (
        "dye-recipe-bath-plan",
        {"fabric_kg": "500", "liquor_ratio": "8", "dye_pct_bp": "200"},
        {"bath_litres": "4000.00", "dye_kg": "10.0000"},
    ),
    (
        "dyehouse-steam-cost",
        {"steam_kg": "4000", "fabric_kg": "2000", "steam_cost_per_kg": "0.03"},
        {"steam_per_kg_fabric": "2.00", "total_cents": 12000},
    ),
    (
        "shade-fastness-risk",
        {"shade_depth_bp": "400", "wash_cycles": "20", "fastness_grade": "3.5"},
        {"exposure_index": "0.8000", "verdict": "fastness_at_risk"},
    ),
    (
        "dye-machine-utilisation",
        {"machine_capacity_kg": "500", "load_kg": "400", "cycle_hours": "6"},
        {"load_pct": "80.00", "batches_per_day": "4.00", "verdict": "machine_loaded"},
    ),
    (
        "chemical-cost-per-kg",
        {"chemical_kg": "100", "price_per_kg": "2.00", "fabric_kg": "2000"},
        {"total_cents": 20000, "cents_per_kg_fabric": "10.00"},
    ),
    (
        "rinse-water-plan",
        {"rinse_litres": "60000", "fabric_kg": "2000", "rinse_stages": "5"},
        {"litres_per_kg": "30.00", "litres_per_stage": "12000.00"},
    ),
]

DYEHOUSE_REFUSALS = [
    ("lab-dip-approval-rate", {"dips": "10", "approved": "12", "rounds": "2"}),
    ("dyehouse-water-per-kg", {"water_litres": "0", "fabric_kg": "2000", "batches": "10"}),
    (
        "dye-machine-utilisation",
        {"machine_capacity_kg": "500", "load_kg": "600", "cycle_hours": "6"},
    ),
]


@calc_cases(DYEHOUSE_CASES, "production")
def test_dyehouse_cases() -> None:
    pass


@calc_refusals(DYEHOUSE_REFUSALS)
def test_dyehouse_refusals() -> None:
    pass
