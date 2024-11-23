"""Exact outcomes for material-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_roll_splice_plan_charges_each_join() -> None:
    params = {"roll_lengths_m": "120,95,80", "lay_length_m": "250", "splice_loss_m": "0.5"}
    result = run_calc("roll-splice-plan", params)
    assert result["rolls_used"] == 3
    assert result["splices"] == 2
    assert str(result["usable_m"]) == "294.000"
    assert str(result["remnant_m"]) == "44.000"
    assert str(result["shortfall_m"]) == "0.000"
    assert str(result["lay_utilisation_pct"]) == "85.03"
    assert result["verdict"] == "lay_covered"
    short = run_calc("roll-splice-plan", {**params, "lay_length_m": "300"})
    assert short["verdict"] == "fabric_short"
    assert str(short["shortfall_m"]) == "6.000"
    assert short["lay_utilisation_pct"] is None
    assert_calc_refusal("roll-splice-plan", {**params, "roll_lengths_m": "120,0"}, "out_of_range")


def test_shade_lot_allocation_prefers_fewest_lots() -> None:
    params = {"lot_metres": "300,450,200,600", "required_m": "1000"}
    result = run_calc("shade-lot-allocation", params)
    assert result["lots_available"] == 4
    assert str(result["total_available_m"]) == "1550.000"
    assert result["lots_used"] == 2
    assert str(result["allocated_m"]) == "1050.000"
    assert str(result["surplus_m"]) == "50.000"
    assert str(result["smallest_lot_used_m"]) == "450.000"
    assert result["verdict"] == "lots_cover"
    short = run_calc("shade-lot-allocation", {**params, "required_m": "2000"})
    assert short["verdict"] == "lots_short"
    assert short["lots_used"] == 4
    assert str(short["shortfall_m"]) == "450.000"


def test_trim_pack_rounding_waste_then_packs() -> None:
    params = {
        "required_units": "10000",
        "pack_size": "144",
        "pack_price_cents": "2500",
        "waste_bp": "500",
    }
    result = run_calc("trim-pack-rounding", params)
    assert result["waste_allowance_units"] == 500
    assert result["adjusted_units"] == 10500
    assert result["packs"] == 73
    assert result["purchased_units"] == 10512
    assert result["surplus_units"] == 512
    assert result["total_cost_cents"] == 182500
    assert str(result["effective_cost_per_required_cents"]) == "18.2500"
    assert result["verdict"] == "pack_tight"
    coarse = run_calc("trim-pack-rounding", {**params, "pack_size": "5000", "waste_bp": "0"})
    assert coarse["packs"] == 2
    assert coarse["verdict"] == "pack_tight"
    surplus = run_calc(
        "trim-pack-rounding", {**params, "required_units": "10001", "pack_size": "5000"}
    )
    assert surplus["verdict"] == "pack_surplus_high"


def test_wash_recipe_costing_dose_to_per_garment() -> None:
    params = {
        "doses_g_per_litre": "2,1.5,0.5",
        "prices_cents_per_kg": "300,800,1200",
        "liquor_litres": "500",
        "garments": "1000",
    }
    result = run_calc("wash-recipe-costing", params)
    assert result["chemicals"] == 3
    assert str(result["total_chemical_kg"]) == "2.0000"
    assert result["total_cost_cents"] == 1200
    assert str(result["cost_per_garment_cents"]) == "1.2000"
    assert str(result["liquor_per_garment_litres"]) == "0.5000"
    assert result["dearest_chemical_index"] == 1
    assert str(result["dearest_cost_share_pct"]) == "50.00"
    mismatch = {**params, "prices_cents_per_kg": "300,800"}
    assert_calc_refusal("wash-recipe-costing", mismatch, "length_mismatch")


def test_embroidery_stitch_costing_batches_and_thread() -> None:
    params = {
        "stitches_per_garment": "12000",
        "heads": "12",
        "rpm": "800",
        "garments": "1000",
        "efficiency_bp": "8500",
        "thread_m_per_1000_stitches": "7",
        "thread_price_cents_per_km": "2500",
        "machine_rate_cents_per_hour": "1800",
    }
    result = run_calc("embroidery-stitch-costing", params)
    assert result["batches"] == 84
    assert str(result["minutes_per_batch"]) == "17.65"
    assert str(result["machine_hours"]) == "24.7059"
    assert str(result["thread_metres"]) == "84000.00"
    assert result["thread_cost_cents"] == 210000
    assert result["machine_cost_cents"] == 44471
    assert result["total_cost_cents"] == 254471
    assert str(result["cost_per_garment_cents"]) == "254.4706"


def test_dye_bath_exhaustion_uptake_and_residual() -> None:
    params = {
        "initial_conc_g_per_litre": "4",
        "final_conc_g_per_litre": "0.6",
        "liquor_litres": "800",
        "fabric_kg": "100",
        "salt_g_per_litre": "40",
    }
    result = run_calc("dye-bath-exhaustion", params)
    assert str(result["exhaustion_pct"]) == "85.00"
    assert str(result["dye_uptake_g_per_kg"]) == "27.2000"
    assert str(result["residual_dye_kg"]) == "0.4800"
    assert str(result["liquor_ratio_litres_per_kg"]) == "8.0000"
    assert str(result["salt_kg"]) == "32.0000"
    assert result["verdict"] == "exhaustion_good"
    poor = run_calc("dye-bath-exhaustion", {**params, "final_conc_g_per_litre": "1.6"})
    assert poor["verdict"] == "exhaustion_poor"
    assert_calc_refusal(
        "dye-bath-exhaustion", {**params, "final_conc_g_per_litre": "4.5"}, "out_of_range"
    )


def test_fabric_gsm_variance_cost_signed() -> None:
    params = {
        "target_gsm": "180",
        "actual_gsm": "189",
        "area_m2": "12000",
        "price_cents_per_kg": "450",
        "garments": "10000",
    }
    result = run_calc("fabric-gsm-variance-cost", params)
    assert str(result["target_kg"]) == "2160.0000"
    assert str(result["actual_kg"]) == "2268.0000"
    assert str(result["variance_kg"]) == "108.0000"
    assert str(result["variance_pct"]) == "5.00"
    assert result["variance_cost_cents"] == 48600
    assert str(result["cost_per_garment_cents"]) == "4.8600"
    assert result["verdict"] == "gsm_heavy"
    light = run_calc("fabric-gsm-variance-cost", {**params, "actual_gsm": "171"})
    assert light["verdict"] == "gsm_light"
    assert light["variance_cost_cents"] == -48600
    within = run_calc("fabric-gsm-variance-cost", {**params, "actual_gsm": "183"})
    assert within["verdict"] == "gsm_within_tolerance"


def test_interlining_fusing_yield_grosses_up_area() -> None:
    params = {
        "required_area_m2": "500",
        "roll_width_m": "1.5",
        "roll_length_m": "100",
        "shrinkage_bp": "300",
        "defect_bp": "200",
        "pieces": "10000",
    }
    result = run_calc("interlining-fusing-yield", params)
    assert str(result["gross_required_m2"]) == "525.9836"
    assert str(result["roll_area_m2"]) == "150.0000"
    assert result["rolls"] == 4
    assert str(result["purchased_area_m2"]) == "600.0000"
    assert str(result["surplus_area_m2"]) == "74.0164"
    assert str(result["area_utilisation_pct"]) == "87.66"
    assert str(result["net_area_per_piece_m2"]) == "0.0500"
