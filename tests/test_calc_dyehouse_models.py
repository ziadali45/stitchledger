"""Dyehouse calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

DYEHOUSE_CASES = calc_rows(
    "dyehouse-water-per-kg|water_litres,fabric_kg,batches",
    "120000;2000;10|litres_per_kg=60.00;verdict=water_standard",
    "dyehouse-effluent-load|effluent_litres,cod_mg_litre,fabric_kg",
    "100000;800;2000|cod_kg=80.0000;cod_g_per_kg_fabric=40.00",
    "colour-match-delta-e|delta_l,delta_a,delta_b,tolerance",
    "0.3;0.4;0;1.0|delta_e=0.5000;verdict=shade_matched",
    "lab-dip-approval-rate|dips,approved,rounds",
    "40;10;5|approval_pct=25.00;verdict=approval_slow",
    "dye-batch-right-first-time|batches,right_first_time,redye_cost",
    "100;88;250.00|rft_pct=88.00;redye_cost_cents=300000;verdict=rft_held",
    "chemical-dosing-accuracy|target_g,actual_g,tolerance_bp",
    "500;515;200|error_g=15.00;error_pct=3.00;verdict=dosing_off",
    "dye-recipe-bath-plan|fabric_kg,liquor_ratio,dye_pct_bp",
    "500;8;200|bath_litres=4000.00;dye_kg=10.0000",
    "dyehouse-steam-cost|steam_kg,fabric_kg,steam_cost_per_kg",
    "4000;2000;0.03|steam_per_kg_fabric=2.00;total_cents=12000",
    "shade-fastness-risk|shade_depth_bp,wash_cycles,fastness_grade",
    "400;20;3.5|exposure_index=0.8000;verdict=fastness_at_risk",
    "dye-machine-utilisation|machine_capacity_kg,load_kg,cycle_hours",
    "500;400;6|load_pct=80.00;batches_per_day=4.00;verdict=machine_loaded",
    "chemical-cost-per-kg|chemical_kg,price_per_kg,fabric_kg",
    "100;2.00;2000|total_cents=20000;cents_per_kg_fabric=10.00",
    "rinse-water-plan|rinse_litres,fabric_kg,rinse_stages",
    "60000;2000;5|litres_per_kg=30.00;litres_per_stage=12000.00",
)

DYEHOUSE_REFUSALS = refusal_rows(
    "lab-dip-approval-rate|dips=10;approved=12;rounds=2",
    "dyehouse-water-per-kg|water_litres=0;fabric_kg=2000;batches=10",
    "dye-machine-utilisation|machine_capacity_kg=500;load_kg=600;cycle_hours=6",
)


@calc_cases(DYEHOUSE_CASES, "production")
def test_dyehouse_cases() -> None:
    pass


@calc_refusals(DYEHOUSE_REFUSALS)
def test_dyehouse_refusals() -> None:
    pass
