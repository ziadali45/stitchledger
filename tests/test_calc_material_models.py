"""Exact outcomes for material-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal, calc_cases, calc_table

from stitchledger.engine import run_calc


def test_roll_splice_plan_charges_each_join() -> None:
    roll_splice_params = {
        "roll_lengths_m": "120,95,80",
        "lay_length_m": "250",
        "splice_loss_m": "0.5",
    }
    roll_splice_result = run_calc("roll-splice-plan", roll_splice_params)
    assert roll_splice_result["rolls_used"] == 3
    assert roll_splice_result["splices"] == 2
    assert str(roll_splice_result["usable_m"]) == "294.000"
    assert str(roll_splice_result["remnant_m"]) == "44.000"
    assert str(roll_splice_result["shortfall_m"]) == "0.000"
    assert str(roll_splice_result["lay_utilisation_pct"]) == "85.03"
    assert roll_splice_result["verdict"] == "lay_covered"
    short = run_calc("roll-splice-plan", {**roll_splice_params, "lay_length_m": "300"})
    assert short["verdict"] == "fabric_short"
    assert str(short["shortfall_m"]) == "6.000"
    assert short["lay_utilisation_pct"] is None
    assert_calc_refusal("roll-splice-plan", {**roll_splice_params, "roll_lengths_m": "120,0"})


def test_shade_lot_allocation_prefers_fewest_lots() -> None:
    shade_lot_params = {"lot_metres": "300,450,200,600", "required_m": "1000"}
    shade_lot_result = run_calc("shade-lot-allocation", shade_lot_params)
    assert shade_lot_result["lots_available"] == 4
    assert str(shade_lot_result["total_available_m"]) == "1550.000"
    assert shade_lot_result["lots_used"] == 2
    assert str(shade_lot_result["allocated_m"]) == "1050.000"
    assert str(shade_lot_result["surplus_m"]) == "50.000"
    assert str(shade_lot_result["smallest_lot_used_m"]) == "450.000"
    assert shade_lot_result["verdict"] == "lots_cover"
    short = run_calc("shade-lot-allocation", {**shade_lot_params, "required_m": "2000"})
    assert short["verdict"] == "lots_short"
    assert short["lots_used"] == 4
    assert str(short["shortfall_m"]) == "450.000"


def test_trim_pack_rounding_waste_then_packs() -> None:
    trim_pack_params = {
        "required_units": "10000",
        "pack_size": "144",
        "pack_price_cents": "2500",
        "waste_bp": "500",
    }
    trim_pack_result = run_calc("trim-pack-rounding", trim_pack_params)
    assert trim_pack_result["waste_allowance_units"] == 500
    assert trim_pack_result["adjusted_units"] == 10500
    assert trim_pack_result["packs"] == 73
    assert trim_pack_result["purchased_units"] == 10512
    assert trim_pack_result["surplus_units"] == 512
    assert trim_pack_result["total_cost_cents"] == 182500
    assert str(trim_pack_result["effective_cost_per_required_cents"]) == "18.2500"
    assert trim_pack_result["verdict"] == "pack_tight"
    coarse = run_calc(
        "trim-pack-rounding", {**trim_pack_params, "pack_size": "5000", "waste_bp": "0"}
    )
    assert coarse["packs"] == 2
    assert coarse["verdict"] == "pack_tight"
    surplus = run_calc(
        "trim-pack-rounding", {**trim_pack_params, "required_units": "10001", "pack_size": "5000"}
    )
    assert surplus["verdict"] == "pack_surplus_high"


def test_wash_recipe_costing_dose_to_per_garment() -> None:
    wash_recipe_params = {
        "doses_g_per_litre": "2,1.5,0.5",
        "prices_cents_per_kg": "300,800,1200",
        "liquor_litres": "500",
        "garments": "1000",
    }
    wash_recipe_result = run_calc("wash-recipe-costing", wash_recipe_params)
    assert wash_recipe_result["chemicals"] == 3
    assert str(wash_recipe_result["total_chemical_kg"]) == "2.0000"
    assert wash_recipe_result["total_cost_cents"] == 1200
    assert str(wash_recipe_result["cost_per_garment_cents"]) == "1.2000"
    assert str(wash_recipe_result["liquor_per_garment_litres"]) == "0.5000"
    assert wash_recipe_result["dearest_chemical_index"] == 1
    assert str(wash_recipe_result["dearest_cost_share_pct"]) == "50.00"
    mismatch = {**wash_recipe_params, "prices_cents_per_kg": "300,800"}
    assert_calc_refusal("wash-recipe-costing", mismatch, "length_mismatch")


def test_embroidery_stitch_costing_batches_and_thread() -> None:
    embroidery_stitch_params = {
        "stitches_per_garment": "12000",
        "heads": "12",
        "rpm": "800",
        "garments": "1000",
        "efficiency_bp": "8500",
        "thread_m_per_1000_stitches": "7",
        "thread_price_cents_per_km": "2500",
        "machine_rate_cents_per_hour": "1800",
    }
    embroidery_stitch_result = run_calc("embroidery-stitch-costing", embroidery_stitch_params)
    assert embroidery_stitch_result["batches"] == 84
    assert str(embroidery_stitch_result["minutes_per_batch"]) == "17.65"
    assert str(embroidery_stitch_result["machine_hours"]) == "24.7059"
    assert str(embroidery_stitch_result["thread_metres"]) == "84000.00"
    assert embroidery_stitch_result["thread_cost_cents"] == 210000
    assert embroidery_stitch_result["machine_cost_cents"] == 44471
    assert embroidery_stitch_result["total_cost_cents"] == 254471
    assert str(embroidery_stitch_result["cost_per_garment_cents"]) == "254.4706"


def test_dye_bath_exhaustion_uptake_and_residual() -> None:
    dye_bath_params = {
        "initial_conc_g_per_litre": "4",
        "final_conc_g_per_litre": "0.6",
        "liquor_litres": "800",
        "fabric_kg": "100",
        "salt_g_per_litre": "40",
    }
    dye_bath_result = run_calc("dye-bath-exhaustion", dye_bath_params)
    assert str(dye_bath_result["exhaustion_pct"]) == "85.00"
    assert str(dye_bath_result["dye_uptake_g_per_kg"]) == "27.2000"
    assert str(dye_bath_result["residual_dye_kg"]) == "0.4800"
    assert str(dye_bath_result["liquor_ratio_litres_per_kg"]) == "8.0000"
    assert str(dye_bath_result["salt_kg"]) == "32.0000"
    assert dye_bath_result["verdict"] == "exhaustion_good"
    poor = run_calc("dye-bath-exhaustion", {**dye_bath_params, "final_conc_g_per_litre": "1.6"})
    assert poor["verdict"] == "exhaustion_poor"
    assert_calc_refusal("dye-bath-exhaustion", {**dye_bath_params, "final_conc_g_per_litre": "4.5"})


def test_fabric_gsm_variance_cost_signed() -> None:
    fabric_gsm_params = {
        "target_gsm": "180",
        "actual_gsm": "189",
        "area_m2": "12000",
        "price_cents_per_kg": "450",
        "garments": "10000",
    }
    fabric_gsm_result = run_calc("fabric-gsm-variance-cost", fabric_gsm_params)
    assert str(fabric_gsm_result["target_kg"]) == "2160.0000"
    assert str(fabric_gsm_result["actual_kg"]) == "2268.0000"
    assert str(fabric_gsm_result["variance_kg"]) == "108.0000"
    assert str(fabric_gsm_result["variance_pct"]) == "5.00"
    assert fabric_gsm_result["variance_cost_cents"] == 48600
    assert str(fabric_gsm_result["cost_per_garment_cents"]) == "4.8600"
    assert fabric_gsm_result["verdict"] == "gsm_heavy"
    light = run_calc("fabric-gsm-variance-cost", {**fabric_gsm_params, "actual_gsm": "171"})
    assert light["verdict"] == "gsm_light"
    assert light["variance_cost_cents"] == -48600
    within = run_calc("fabric-gsm-variance-cost", {**fabric_gsm_params, "actual_gsm": "183"})
    assert within["verdict"] == "gsm_within_tolerance"


def test_interlining_fusing_yield_grosses_up_area() -> None:
    interlining_fusing_params = {
        "required_area_m2": "500",
        "roll_width_m": "1.5",
        "roll_length_m": "100",
        "shrinkage_bp": "300",
        "defect_bp": "200",
        "pieces": "10000",
    }
    interlining_fusing_result = run_calc("interlining-fusing-yield", interlining_fusing_params)
    assert str(interlining_fusing_result["gross_required_m2"]) == "525.9836"
    assert str(interlining_fusing_result["roll_area_m2"]) == "150.0000"
    assert interlining_fusing_result["rolls"] == 4
    assert str(interlining_fusing_result["purchased_area_m2"]) == "600.0000"
    assert str(interlining_fusing_result["surplus_area_m2"]) == "74.0164"
    assert str(interlining_fusing_result["area_utilisation_pct"]) == "87.66"
    assert str(interlining_fusing_result["net_area_per_piece_m2"]) == "0.0500"


SWIM_CASES = (
    calc_table(
        "swim-elastic-recovery",
        ("stretched_length_cm", "recovered_length_cm", "original_length_cm"),
        [
            (
                ("15", "10.1", "10"),
                {"growth_pct": "1.00", "recovery_pct": "98.00", "verdict": "elastic_recovered"},
            ),
            (("15", "10.5", "10"), {"growth_pct": "5.00", "verdict": "elastic_grown"}),
        ],
    )
    + calc_table(
        "swim-chlorine-resistance",
        ("strength_before_n", "strength_after_n", "exposure_hours"),
        [
            (("200", "170", "100"), {"retained_pct": "85.00", "verdict": "chlorine_resistant"}),
            (("200", "120", "100"), {"retained_pct": "60.00", "verdict": "chlorine_degraded"}),
        ],
    )
    + calc_table(
        "swim-upf-rating",
        ("uv_transmittance_bp", "transmittance_variance_bp"),
        [
            (("200", None), {"upf": "50.0", "verdict": "upf_excellent"}),
            (("500", "100"), {"upf": "16.7", "verdict": "upf_limited"}),
        ],
    )
    + calc_table(
        "swim-lining-consumption",
        ("shell_area_m2", "lining_share_bp", "garments", "waste_bp"),
        [
            (
                ("0.4", "10000", "1000", "500"),
                {"order_lining_m2": "420.0", "verdict": "lining_full"},
            ),
            (
                ("0.4", "5000", "1000", "0"),
                {"order_lining_m2": "200.0", "verdict": "lining_partial"},
            ),
        ],
    )
    + calc_table(
        "swim-cup-grading",
        ("base_cup_volume_ml", "grade_step_ml", "sizes"),
        [
            (("300", "50", "6"), {"largest_ml": "550.0", "verdict": "cup_range_standard"}),
            (("200", "60", "6"), {"largest_ml": "500.0", "verdict": "cup_range_wide"}),
        ],
    )
    + calc_table(
        "swim-strap-load",
        ("body_mass_kg", "straps", "safety_factor"),
        [
            (("60", "2", "3"), {"load_per_strap_n": "294.3", "verdict": "strap_heavy_load"}),
            (("40", "4", "2"), {"load_per_strap_n": "98.1", "verdict": "strap_standard"}),
        ],
    )
    + calc_table(
        "swim-print-placement",
        ("panel_width_cm", "motif_width_cm", "repeats"),
        [
            (("40", "8", "4"), {"coverage_pct": "80.00", "verdict": "print_fits"}),
            (("40", "8", "6"), {"margin_cm": "-8.0", "verdict": "print_overflows"}),
        ],
    )
    + calc_table(
        "swim-saltwater-fade",
        ("colour_change_grade", "exposure_cycles", "required_grade"),
        [
            (("4.5", "20", "4"), {"grade_margin": "0.50", "verdict": "fade_held"}),
            (("3.5", "20", "4"), {"grade_margin": "-0.50", "verdict": "fade_failed"}),
        ],
    )
)


@calc_cases(SWIM_CASES, group="production")
def test_swimwear_exact_outcomes() -> None:
    """Swimwear case table above carries the exact assertions."""


THERMAL_CASES = (
    calc_table(
        "thermal-tog-per-weight",
        ("fabric_gsm", "tog_rating"),
        [
            (("200", "2.5"), {"tog_per_100gsm": "1.25", "verdict": "thermal_efficient"}),
            (("300", "2"), {"tog_per_100gsm": "0.67", "verdict": "thermal_heavy"}),
        ],
    )
    + calc_table(
        "thermal-merino-share",
        ("merino_share_bp", "required_bp"),
        [
            (("8000", "7000"), {"share_pct": "80.00", "verdict": "merino_held"}),
            (("5000", "7000"), {"margin_bp": -2000, "verdict": "merino_low"}),
        ],
    )
    + calc_table(
        "thermal-wicking-rate",
        ("wicking_height_cm", "minutes"),
        [
            (("15", "20"), {"cm_per_minute": "0.750", "verdict": "wicking_fast"}),
            (("6", "20"), {"cm_per_minute": "0.300", "verdict": "wicking_slow"}),
        ],
    )
    + calc_table(
        "thermal-drying-time",
        ("drying_minutes", "required_minutes"),
        [
            (("90", "120"), {"margin_minutes": 30, "verdict": "dries_fast"}),
            (("180", "120"), {"margin_minutes": -60, "verdict": "dries_slow"}),
        ],
    )
    + calc_table(
        "thermal-seam-comfort",
        ("seam_count", "flatlock_share_bp"),
        [
            (("10", "9000"), {"flatlock_seams": 9, "verdict": "seams_flat"}),
            (("10", "5000"), {"flatlock_seams": 5, "verdict": "seams_raised"}),
        ],
    )
    + calc_table(
        "thermal-cuff-length",
        ("cuff_length_cm", "wrist_cm"),
        [
            (("20", "18"), {"margin_cm": "2.0", "verdict": "cuff_covers"}),
            (("16", "18"), {"margin_cm": "-2.0", "verdict": "cuff_short"}),
        ],
    )
    + calc_table(
        "thermal-odour-retention",
        ("odour_grade", "required_grade", "wears"),
        [
            (("4", "3", "5"), {"margin": 1, "verdict": "odour_held"}),
            (("2", "3", "5"), {"margin": -1, "verdict": "odour_retained"}),
        ],
    )
    + calc_table(
        "thermal-layer-share",
        ("layer_weight_g", "total_outfit_g"),
        [
            (("250", "2000"), {"share_pct": "12.50", "verdict": "layer_light"}),
            (("400", "2000"), {"share_pct": "20.00", "verdict": "layer_heavy"}),
        ],
    )
)


@calc_cases(THERMAL_CASES, group="production")
def test_thermal_exact_outcomes() -> None:
    """Thermal case table above carries the exact assertions."""


ACCESSORY_CASES = (
    calc_table(
        "cap-size-fit",
        ("head_circumference_cm", "cap_circumference_cm"),
        [
            (("58", "59"), {"ease_cm": "1.0", "verdict": "cap_fits"}),
            (("58", "62"), {"ease_cm": "4.0", "verdict": "cap_off_size"}),
        ],
    )
    + calc_table(
        "hat-brim-shade",
        ("brim_width_cm", "face_width_cm"),
        [
            (("9", "16"), {"brim_ratio": "0.562", "verdict": "brim_shades"}),
            (("6", "16"), {"brim_ratio": "0.375", "verdict": "brim_narrow"}),
        ],
    )
    + calc_table(
        "scarf-wrap-length",
        ("scarf_length_cm", "neck_circumference_cm", "wraps"),
        [
            (("180", "40", "2"), {"tail_cm": "50.0", "verdict": "scarf_tails_long"}),
            (("120", "40", "2"), {"tail_cm": "20.0", "verdict": "scarf_tails_long"}),
        ],
    )
    + calc_table(
        "belt-hole-position",
        ("belt_length_cm", "waist_cm", "hole_spacing_cm"),
        [
            (
                ("105", "86", "2.5"),
                {"overhang_cm": "19.0", "holes_beyond_waist": 7, "verdict": "belt_fits"},
            ),
            (("92", "86", "2.5"), {"overhang_cm": "6.0", "verdict": "belt_short"}),
        ],
    )
    + calc_table(
        "tote-load-density",
        ("bag_volume_litres", "load_kg"),
        [
            (("20", "6"), {"kg_per_litre": "0.300", "verdict": "carry_standard"}),
            (("20", "10"), {"kg_per_litre": "0.500", "verdict": "carry_heavy"}),
        ],
    )
    + calc_table(
        "crossbody-strap-drop",
        ("strap_length_cm", "torso_cm"),
        [
            (("130", "60"), {"drop_cm": "65.0", "verdict": "drop_hip"}),
            (("110", "60"), {"drop_cm": "55.0", "verdict": "drop_waist"}),
        ],
    )
    + calc_table(
        "glove-length-fit",
        ("glove_length_cm", "hand_length_cm"),
        [
            (("24", "19"), {"ease_cm": "5.0", "verdict": "glove_fits"}),
            (("18", "19"), {"ease_cm": "-1.0", "verdict": "glove_short"}),
        ],
    )
    + calc_table(
        "sock-cuff-grip",
        ("sock_cuff_cm", "ankle_cm"),
        [
            (("22", "24"), {"margin_cm": "2.0", "verdict": "sock_stays"}),
            (("26", "24"), {"margin_cm": "-2.0", "verdict": "sock_slips"}),
        ],
    )
)


@calc_cases(ACCESSORY_CASES, group="production")
def test_accessory_exact_outcomes() -> None:
    """Accessory case table above carries the exact assertions."""


FISHING_CASES = (
    calc_table(
        "fishing-wader-height",
        ("wader_height_cm", "water_depth_cm"),
        [
            (("140", "110"), {"clearance_cm": "30.0", "verdict": "wader_dry"}),
            (("100", "110"), {"clearance_cm": "-10.0", "verdict": "wader_floods"}),
        ],
    )
    + calc_table(
        "fishing-vest-pockets",
        ("vest_pockets", "tackle_items"),
        [
            (("12", "10"), {"items_per_pocket": "0.83", "verdict": "pockets_ample"}),
            (("6", "10"), {"items_per_pocket": "1.67", "verdict": "pockets_short"}),
        ],
    )
    + calc_table(
        "fishing-sun-protection",
        ("sun_protection_bp", "required_bp"),
        [
            (("9800", "9500"), {"margin_bp": 300, "verdict": "sun_held"}),
            (("9000", "9500"), {"margin_bp": -500, "verdict": "sun_exposed"}),
        ],
    )
    + calc_table(
        "fishing-wading-grip",
        ("boot_sole_lugs", "lug_depth_mm"),
        [
            (("24", "6"), {"total_lug_mm": "144.0", "verdict": "grip_held"}),
            (("12", "4"), {"total_lug_mm": "48.0", "verdict": "grip_slips"}),
        ],
    )
    + calc_table(
        "fishing-fly-box-pocket",
        ("jacket_pocket_depth_cm", "fly_box_cm"),
        [
            (("16", "14"), {"margin_cm": "2.0", "verdict": "box_fits"}),
            (("12", "14"), {"margin_cm": "-2.0", "verdict": "box_protrudes"}),
        ],
    )
    + calc_table(
        "fishing-thermal-layer",
        ("thermal_layer_gsm", "water_temp_c"),
        [
            (("220", "10"), {"verdict": "thermal_held"}),
            (("150", "10"), {"verdict": "thermal_cold"}),
        ],
    )
    + calc_table(
        "fishing-rain-shell",
        ("rain_jacket_head_mm", "required_mm"),
        [
            (("15000", "10000"), {"margin_mm": 5000, "verdict": "shell_held"}),
            (("8000", "10000"), {"margin_mm": -2000, "verdict": "shell_leaks"}),
        ],
    )
    + calc_table(
        "fishing-glove-dexterity",
        ("glove_finger_openings", "dexterity_required"),
        [
            (("3", "2"), {"margin": 1, "verdict": "dexterity_held"}),
            (("1", "2"), {"margin": -1, "verdict": "dexterity_limited"}),
        ],
    )
)


@calc_cases(FISHING_CASES, group="production")
def test_fishing_exact_outcomes() -> None:
    """Fishing case table above carries the exact assertions."""


CLIMBING_CASES = (
    calc_table(
        "climbing-harness-fit",
        ("harness_waist_cm", "waist_cm"),
        [
            (("92", "86"), {"ease_cm": "6.0", "verdict": "harness_fits"}),
            (("100", "86"), {"ease_cm": "14.0", "verdict": "harness_off"}),
        ],
    )
    + calc_table(
        "climbing-shoe-downturn",
        ("shoe_downturn_mm", "required_mm"),
        [
            (("12", "10"), {"margin_mm": "2.00", "verdict": "downturn_aggressive"}),
            (("6", "10"), {"margin_mm": "-4.00", "verdict": "downturn_flat"}),
        ],
    )
    + calc_table(
        "climbing-chalk-bag",
        ("chalk_bag_volume_ml", "chalk_g"),
        [
            (("500", "80"), {"ml_per_gram": "6.25", "verdict": "chalk_ample"}),
            (("250", "80"), {"ml_per_gram": "3.12", "verdict": "chalk_tight"}),
        ],
    )
    + calc_table(
        "climbing-trouser-stretch",
        ("trouser_stretch_bp", "required_bp"),
        [
            (("4000", "3000"), {"margin_bp": 1000, "verdict": "step_free"}),
            (("2000", "3000"), {"margin_bp": -1000, "verdict": "step_restricted"}),
        ],
    )
    + calc_table(
        "climbing-rope-device",
        ("rope_diameter_mm", "device_min_mm", "device_max_mm"),
        [
            (("9.8", "8.5", "11"), {"margin_low_mm": "1.30", "verdict": "rope_compatible"}),
            (("8", "8.5", "11"), {"margin_low_mm": "-0.50", "verdict": "rope_incompatible"}),
        ],
    )
    + calc_table(
        "climbing-quickdraw-count",
        ("quickdraw_count", "route_bolts"),
        [
            (("14", "11"), {"margin": 3, "verdict": "draws_ample"}),
            (("12", "11"), {"margin": 1, "verdict": "draws_short"}),
        ],
    )
    + calc_table(
        "climbing-helmet-fit",
        ("helmet_circumference_cm", "head_circumference_cm"),
        [
            (("59", "57"), {"ease_cm": "2.0", "verdict": "helmet_fits"}),
            (("62", "57"), {"ease_cm": "5.0", "verdict": "helmet_off"}),
        ],
    )
    + calc_table(
        "climbing-approach-grip",
        ("approach_shoe_grip", "required_grip"),
        [
            (("0.7", "0.6"), {"margin": "0.100", "verdict": "grip_held"}),
            (("0.5", "0.6"), {"margin": "-0.100", "verdict": "grip_slips"}),
        ],
    )
)


@calc_cases(CLIMBING_CASES, group="production")
def test_climbing_exact_outcomes() -> None:
    """Climbing case table above carries the exact assertions."""


SURFING_CASES = (
    calc_table(
        "surfing-wetsuit-thickness",
        ("wetsuit_thickness_mm", "water_temp_c"),
        [
            (("5", "12"), {"mm_per_degree": "0.417", "verdict": "wetsuit_warm"}),
            (("3", "12"), {"mm_per_degree": "0.250", "verdict": "wetsuit_cold"}),
        ],
    )
    + calc_table(
        "surfing-board-volume",
        ("board_volume_litres", "surfer_weight_kg"),
        [
            (("32", "75"), {"litres_per_kg": "0.427", "verdict": "board_buoyant"}),
            (("26", "75"), {"litres_per_kg": "0.347", "verdict": "board_sink"}),
        ],
    )
    + calc_table(
        "surfing-leash-length",
        ("leash_length_m", "board_length_m"),
        [
            (("2.1", "1.9"), {"margin_m": "0.20", "verdict": "leash_matched"}),
            (("1.8", "1.9"), {"margin_m": "-0.10", "verdict": "leash_short"}),
        ],
    )
    + calc_table(
        "surfing-rashguard-upf",
        ("rashguard_upf", "required_upf"),
        [
            (("50", "40"), {"margin": 10, "verdict": "upf_held"}),
            (("30", "40"), {"margin": -10, "verdict": "upf_low"}),
        ],
    )
    + calc_table(
        "surfing-reef-booties",
        ("bootie_thickness_mm", "reef_sharpness"),
        [
            (("5", "4"), {"margin_mm": "1.00", "verdict": "booties_held"}),
            (("3", "4"), {"margin_mm": "-1.00", "verdict": "booties_cut"}),
        ],
    )
    + calc_table(
        "surfing-wax-grade",
        ("wax_tropical_bp", "water_temp_c"),
        [
            (("8000", "27"), {"tropical_pct": "80.00", "verdict": "wax_matched"}),
            (("8000", "18"), {"verdict": "wax_mismatched"}),
        ],
    )
    + calc_table(
        "surfing-fin-setup",
        ("fin_count", "board_type"),
        [
            (("3", "thruster"), {"expected_fins": 3, "verdict": "fin_setup_matched"}),
            (("4", "thruster"), {"expected_fins": 3, "verdict": "fin_setup_off"}),
        ],
    )
    + calc_table(
        "surfing-hood-thickness",
        ("hood_thickness_mm", "water_temp_c"),
        [(("3", "10"), {"verdict": "hood_warm"}), (("2", "10"), {"verdict": "hood_cold"})],
    )
)


@calc_cases(SURFING_CASES, group="production")
def test_surfing_exact_outcomes() -> None:
    """Surfing case table above carries the exact assertions."""


SAILING_CASES = (
    calc_table(
        "sailing-foul-weather",
        ("foul_weather_head_mm", "required_mm"),
        [
            (("20000", "15000"), {"margin_mm": 5000, "verdict": "foulies_held"}),
            (("10000", "15000"), {"margin_mm": -5000, "verdict": "foulies_leak"}),
        ],
    )
    + calc_table(
        "sailing-lifejacket-buoyancy",
        ("lifejacket_buoyancy_n", "required_n"),
        [
            (("275", "150"), {"margin_n": "125.0", "verdict": "buoyancy_held"}),
            (("100", "150"), {"margin_n": "-50.0", "verdict": "buoyancy_low"}),
        ],
    )
    + calc_table(
        "sailing-deck-shoe-grip",
        ("deck_shoe_grip", "required_grip"),
        [
            (("0.6", "0.5"), {"margin": "0.100", "verdict": "grip_held"}),
            (("0.4", "0.5"), {"margin": "-0.100", "verdict": "grip_slips"}),
        ],
    )
    + calc_table(
        "sailing-salopette-height",
        ("salopette_height_cm", "torso_cm"),
        [
            (("36", "62"), {"bib_share_pct": "58.06", "verdict": "bib_high"}),
            (("26", "62"), {"bib_share_pct": "41.94", "verdict": "bib_low"}),
        ],
    )
    + calc_table(
        "sailing-rope-glove",
        ("glove_grip_cn", "rope_tension_cn"),
        [
            (("80", "65"), {"margin_cn": "15.0", "verdict": "rope_held"}),
            (("50", "65"), {"margin_cn": "-15.0", "verdict": "rope_slips"}),
        ],
    )
    + calc_table(
        "sailing-dry-bag",
        ("dry_bag_volume_litres", "gear_volume_litres"),
        [
            (("30", "24"), {"margin_litres": "6.0", "verdict": "gear_fits"}),
            (("20", "24"), {"margin_litres": "-4.0", "verdict": "gear_overflows"}),
        ],
    )
    + calc_table(
        "sailing-thermal-layer",
        ("thermal_layer_gsm", "sea_temp_c"),
        [
            (("220", "12"), {"verdict": "thermal_held"}),
            (("150", "12"), {"verdict": "thermal_cold"}),
        ],
    )
    + calc_table(
        "sailing-hat-retainer",
        ("hat_retainer_cm", "head_circumference_cm"),
        [
            (("70", "58"), {"margin_cm": "12.0", "verdict": "hat_retained"}),
            (("50", "58"), {"margin_cm": "-8.0", "verdict": "hat_lost"}),
        ],
    )
)


@calc_cases(SAILING_CASES, group="production")
def test_sailing_exact_outcomes() -> None:
    """Sailing case table above carries the exact assertions."""
