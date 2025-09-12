"""Exact outcomes for people-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal, calc_cases, calc_tables

from stitchledger.engine import run_calc


def test_multi_skill_flexibility_fragile_coverage() -> None:
    multi_skill_params = {"operators_per_operation": "3,1,2,1,4,2", "operations": "6"}
    multi_skill_result = run_calc("multi-skill-flexibility", multi_skill_params)
    assert str(multi_skill_result["mean_coverage_depth"]) == "2.1667"
    assert multi_skill_result["single_covered"] == 2
    assert str(multi_skill_result["single_covered_pct"]) == "33.33"
    assert multi_skill_result["verdict"] == "fragile"
    uncovered = run_calc(
        "multi-skill-flexibility", {"operators_per_operation": "2,0,3", "operations": "3"}
    )
    assert uncovered["verdict"] == "uncovered_present"
    mismatch = {"operators_per_operation": "2,3", "operations": "3"}
    assert_calc_refusal("multi-skill-flexibility", mismatch, "length_mismatch")


def test_wage_per_earned_minute_efficiency_tax() -> None:
    # 30,000c over 12,480 attended minutes at 75% efficiency.
    wage_per_params = {
        "monthly_wage_cents": "30000",
        "attended_minutes": "12480",
        "efficiency_bp": "7500",
    }
    wage_per_result = run_calc("wage-per-earned-minute", wage_per_params)
    assert str(wage_per_result["attended_rate_cents"]) == "2.4038"
    assert str(wage_per_result["earned_rate_cents"]) == "3.2051"
    assert str(wage_per_result["efficiency_tax_pct"]) == "33.33"
    assert wage_per_result["verdict"] == "efficiency_ok"
    low = run_calc("wage-per-earned-minute", {**wage_per_params, "efficiency_bp": "5000"})
    assert low["verdict"] == "efficiency_costly"
    assert_calc_refusal("wage-per-earned-minute", {**wage_per_params, "efficiency_bp": "0"})


def test_operator_churn_cost_cash_and_lost_pieces() -> None:
    operator_churn_params = {
        "operators": "200",
        "leavers_per_year": "60",
        "replacement_cost_cents": "15000",
        "training_days": "20",
        "daily_output": "40",
    }
    operator_churn_result = run_calc("operator-churn-cost", operator_churn_params)
    assert str(operator_churn_result["churn_pct"]) == "30.00"
    assert operator_churn_result["replacement_cash_cents"] == 900000
    assert str(operator_churn_result["lost_pieces_training"]) == "24000.00"
    assert operator_churn_result["cost_per_operator_cents"] == 4500
    assert operator_churn_result["verdict"] == "churn_high"
    managed = run_calc("operator-churn-cost", {**operator_churn_params, "leavers_per_year": "20"})
    assert managed["verdict"] == "churn_managed"


def test_supervision_span_wide_and_ok() -> None:
    wide = run_calc("supervision-span", {"operators": "240", "supervisors": "6", "lines": "8"})
    assert str(wide["operators_per_supervisor"]) == "40.00"
    assert str(wide["supervisors_per_line"]) == "0.7500"
    assert wide["verdict"] == "span_wide"
    ok = run_calc("supervision-span", {"operators": "200", "supervisors": "8", "lines": "8"})
    assert str(ok["operators_per_supervisor"]) == "25.00"
    assert ok["verdict"] == "span_ok"


def test_overtime_output_curve_fatigue_and_premium() -> None:
    # 40/hour decaying 4% per hour over 3 hours: 40 + 38.4 + 36.8.
    overtime_output_params = {
        "base_pieces_per_hour": "40",
        "overtime_hours": "3",
        "wage_cents_per_hour": "600",
    }
    overtime_output_result = run_calc("overtime-output-curve", overtime_output_params)
    assert str(overtime_output_result["overtime_pieces"]) == "115.20"
    assert overtime_output_result["overtime_pay_cents"] == 2700
    assert str(overtime_output_result["cost_per_piece_cents"]) == "23.44"
    assert str(overtime_output_result["last_hour_rate"]) == "36.80"
    assert overtime_output_result["verdict"] == "overtime_ok"
    assert_calc_refusal("overtime-output-curve", {**overtime_output_params, "overtime_hours": "9"})


def test_trainee_ramp_output_shortfall() -> None:
    trainee_ramp_result = run_calc(
        "trainee-ramp-output", {"target_pieces_per_day": "80", "ramp_weeks": "4"}
    )
    assert trainee_ramp_result["ramp_days"] == 20
    assert str(trainee_ramp_result["average_efficiency_pct"]) == "70.00"
    assert str(trainee_ramp_result["trainee_pieces"]) == "1120.00"
    assert str(trainee_ramp_result["shortfall_pieces"]) == "480.00"
    assert trainee_ramp_result["verdict"] == "ramp_standard"
    long_ramp = run_calc("trainee-ramp-output", {"target_pieces_per_day": "80", "ramp_weeks": "12"})
    assert long_ramp["verdict"] == "ramp_long"


def test_absence_day_cost_expected_values() -> None:
    absence_day_params = {
        "operators": "200",
        "absence_bp": "600",
        "daily_output_per_operator": "60",
        "cover_cost_cents_per_day": "2500",
    }
    absence_day_result = run_calc("absence-day-cost", absence_day_params)
    assert str(absence_day_result["expected_absent"]) == "12.00"
    assert str(absence_day_result["lost_pieces_per_day"]) == "720.00"
    assert absence_day_result["cover_spend_cents_per_day"] == 30000
    assert absence_day_result["verdict"] == "absence_managed"
    high = run_calc("absence-day-cost", {**absence_day_params, "absence_bp": "1200"})
    assert high["verdict"] == "absence_high"


def test_skill_premium_mix_blended_wage() -> None:
    skill_premium_params = {"grade_counts": "100,60,40", "grade_wages_cents": "20000,26000,34000"}
    skill_premium_result = run_calc("skill-premium-mix", skill_premium_params)
    assert skill_premium_result["headcount"] == 200
    assert skill_premium_result["wage_bill_cents"] == 4920000
    assert skill_premium_result["blended_wage_cents"] == 24600
    assert str(skill_premium_result["premium_share_pct"]) == "18.70"
    assert skill_premium_result["verdict"] == "entry_heavy"
    mismatch = {"grade_counts": "100,60", "grade_wages_cents": "20000"}
    assert_calc_refusal("skill-premium-mix", mismatch, "length_mismatch")


UNIFORM_CASES = calc_tables(
    (
        "uniform-issue-plan",
        ("wearers", "sets_per_wearer", "spare_bp"),
        [
            (
                ("120", "3", "500"),
                {"issued_sets": 360, "total_sets": 378, "verdict": "issue_with_spares"},
            ),
            (("50", "2", None), {"total_sets": 100, "verdict": "issue_exact"}),
        ],
    ),
    (
        "uniform-service-life",
        ("laundry_cycles", "rated_cycles", "garments"),
        [
            (("40", "50", "360"), {"life_used_pct": "80.00", "verdict": "uniform_in_service"}),
            (("55", "50", "360"), {"cycles_remaining": -5, "verdict": "uniform_end_of_life"}),
        ],
    ),
    (
        "uniform-size-curve",
        ("size_counts", "total_wearers"),
        [
            (("10,30,50,30", "120"), {"largest_share_pct": "41.67", "verdict": "curve_balanced"}),
            (("10,30,50", "120"), {"counted_wearers": 90, "verdict": "curve_unreconciled"}),
        ],
    ),
    (
        "logo-embroidery-time",
        ("embroidery_stitches", "machines", "stitches_per_minute"),
        [
            (
                ("8000", "4", "800"),
                {"minutes_per_logo": "10.00", "logos_per_hour": "24.0", "verdict": "logo_standard"},
            ),
            (("20000", "2", "800"), {"minutes_per_logo": "25.00", "verdict": "logo_dense"}),
        ],
    ),
    (
        "name-tape-requirement",
        ("name_tape_metres", "garments", "waste_bp"),
        [
            (("0.15", "360", "1000"), {"gross_metres": "59.4", "verdict": "tape_standard"}),
            (("0.15", "4000", "0"), {"gross_metres": "600.0", "verdict": "tape_bulk"}),
        ],
    ),
    (
        "uniform-replacement-budget",
        ("replacement_bp", "fleet_sets", "unit_cost"),
        [
            (
                ("2000", "360", "45.00"),
                {"replacement_sets": 72, "budget_cents": 324000, "verdict": "replacement_standard"},
            ),
            (("4000", "360", "45.00"), {"replacement_sets": 144, "verdict": "replacement_heavy"}),
        ],
    ),
    (
        "uniform-fitting-capacity",
        ("fit_sessions", "wearers", "minutes_per_session"),
        [
            (("6", "120", "30"), {"wearers_per_session": "20.0", "verdict": "fitting_planned"}),
            (("4", "120", "30"), {"wearers_per_session": "30.0", "verdict": "fitting_tight"}),
        ],
    ),
    (
        "uniform-returns-recovery",
        ("returned_sets", "issued_sets", "reusable_bp"),
        [
            (("200", "360", "7500"), {"recovered_sets": 150, "verdict": "returns_strong"}),
            (("100", "360", "7500"), {"recovered_sets": 75, "verdict": "returns_weak"}),
        ],
    ),
)


@calc_cases(UNIFORM_CASES, group="production")
def test_uniform_exact_outcomes() -> None:
    """Uniform case table above carries the exact assertions."""


SCRUBS_CASES = calc_tables(
    (
        "scrubs-hygiene-wash",
        ("wash_temp_c", "required_temp_c", "cycles"),
        [
            (("71", "65", "50"), {"margin_c": "6.0", "verdict": "hygiene_held"}),
            (("60", "65", "50"), {"margin_c": "-5.0", "verdict": "hygiene_short"}),
        ],
    ),
    (
        "scrubs-fluid-resistance",
        ("fluid_ml", "strike_through_ml"),
        [
            (("100", "0"), {"penetration_pct": "0.00", "verdict": "fluid_blocked"}),
            (("100", "5"), {"penetration_pct": "5.00", "verdict": "fluid_penetrates"}),
        ],
    ),
    (
        "scrubs-pocket-provision",
        ("pocket_count", "required_pockets"),
        [
            (("5", "4"), {"margin": 1, "verdict": "pockets_covered"}),
            (("2", "4"), {"margin": -2, "verdict": "pockets_short"}),
        ],
    ),
    (
        "scrubs-colour-coding",
        ("colour_code", "departments"),
        [
            (("teal", "teal,navy,burgundy"), {"departments_coded": 3, "verdict": "colour_coded"}),
            (("pink", "teal,navy"), {"departments_coded": 2, "verdict": "colour_uncoded"}),
        ],
    ),
    (
        "chef-hat-height",
        ("hat_height_cm", "required_height_cm"),
        [
            (("25", "23"), {"margin_cm": "2.0", "verdict": "hat_standard"}),
            (("20", "23"), {"margin_cm": "-3.0", "verdict": "hat_short"}),
        ],
    ),
    (
        "chef-apron-coverage",
        ("apron_length_cm", "knee_height_cm"),
        [
            (("90", "85"), {"margin_cm": "5.0", "verdict": "apron_covers"}),
            (("80", "85"), {"margin_cm": "-5.0", "verdict": "apron_short"}),
        ],
    ),
    (
        "chef-jacket-ventilation",
        ("jacket_layers", "kitchen_temp_c"),
        [
            (("2", "32"), {"verdict": "ventilation_needed"}),
            (("1", "32"), {"verdict": "ventilation_ok"}),
        ],
    ),
    (
        "kitchen-shoe-grip",
        ("shoe_grip_coefficient", "required_coefficient"),
        [
            (("0.6", "0.5"), {"margin": "0.100", "verdict": "grip_held"}),
            (("0.4", "0.5"), {"margin": "-0.100", "verdict": "grip_slips"}),
        ],
    ),
)


@calc_cases(SCRUBS_CASES, group="production")
def test_scrubs_chef_exact_outcomes() -> None:
    """Scrubs and chef case table above carries the exact assertions."""


SCHOOL_CASES = calc_tables(
    (
        "school-blazer-demand",
        ("pupils", "blazer_share_bp"),
        [
            (("900", "8000"), {"blazers": 720, "verdict": "blazer_bulk"}),
            (("400", "8000"), {"blazers": 320, "verdict": "blazer_standard"}),
        ],
    ),
    (
        "school-tie-length",
        ("tie_length_cm", "pupil_height_cm"),
        [
            (("45", "150"), {"tie_share_pct": "30.00", "verdict": "tie_proportioned"}),
            (("60", "150"), {"tie_share_pct": "40.00", "verdict": "tie_long"}),
        ],
    ),
    (
        "school-skirt-length",
        ("skirt_length_cm", "knee_height_cm"),
        [
            (("55", "52"), {"margin_cm": "3.0", "verdict": "skirt_compliant"}),
            (("48", "52"), {"margin_cm": "-4.0", "verdict": "skirt_short"}),
        ],
    ),
    (
        "school-growth-allowance",
        ("growth_cm", "term_months"),
        [
            (("6", "4"), {"cm_per_month": "1.50", "verdict": "growth_fast"}),
            (("3", "4"), {"cm_per_month": "0.75", "verdict": "growth_steady"}),
        ],
    ),
    (
        "school-pe-kit-rotation",
        ("pe_kit_sets", "pupils", "wash_days"),
        [
            (("1800", "900", "3"), {"sets_per_pupil": "2.00", "verdict": "rotation_covered"}),
            (("900", "900", "3"), {"sets_per_pupil": "1.00", "verdict": "rotation_tight"}),
        ],
    ),
    (
        "school-shoe-size-curve",
        ("shoe_size_step", "sizes", "pupils"),
        [
            (
                ("0.5", "9", "900"),
                {"range_sizes": "4.0", "pupils_per_size": "100.0", "verdict": "curve_wide"},
            ),
            (("0.5", "6", "900"), {"range_sizes": "2.5", "verdict": "curve_standard"}),
        ],
    ),
    (
        "school-lost-property",
        ("lost_items", "pupils", "term_weeks"),
        [
            (("300", "900", "12"), {"items_per_pupil_week": "0.028", "verdict": "loss_standard"}),
            (("900", "900", "12"), {"items_per_pupil_week": "0.083", "verdict": "loss_high"}),
        ],
    ),
    (
        "school-uniform-grant",
        ("grant_cents", "uniform_cost", "pupils"),
        [
            (
                ("120.00", "150.00", "200"),
                {
                    "shortfall_per_pupil_cents": 3000,
                    "total_shortfall_cents": 600000,
                    "verdict": "grant_partial",
                },
            ),
            (
                ("160.00", "150.00", "200"),
                {"shortfall_per_pupil_cents": -1000, "verdict": "grant_covers"},
            ),
        ],
    ),
)


@calc_cases(SCHOOL_CASES, group="production")
def test_school_uniform_exact_outcomes() -> None:
    """School uniform case table above carries the exact assertions."""


EQUESTRIAN_CASES = calc_tables(
    (
        "equestrian-knee-patch",
        ("knee_patch_cm", "thigh_cm"),
        [
            (("20", "38"), {"patch_share_pct": "52.63", "verdict": "patch_full"}),
            (("14", "38"), {"patch_share_pct": "36.84", "verdict": "patch_partial"}),
        ],
    ),
    (
        "equestrian-seat-grip",
        ("seat_grip_bp", "required_bp"),
        [
            (("8000", "6000"), {"margin_bp": 2000, "verdict": "seat_secure"}),
            (("4000", "6000"), {"margin_bp": -2000, "verdict": "seat_slips"}),
        ],
    ),
    (
        "equestrian-boot-height",
        ("boot_height_cm", "calf_cm"),
        [
            (("46", "42"), {"margin_cm": "4.0", "verdict": "boot_tall"}),
            (("38", "42"), {"margin_cm": "-4.0", "verdict": "boot_short"}),
        ],
    ),
    (
        "equestrian-show-jacket",
        ("jacket_length_cm", "torso_cm"),
        [
            (("68", "62"), {"jacket_share_pct": "109.68", "verdict": "jacket_classic"}),
            (("58", "62"), {"jacket_share_pct": "93.55", "verdict": "jacket_short"}),
        ],
    ),
    (
        "equestrian-rein-grip",
        ("glove_grip_cn", "rein_tension_cn"),
        [
            (("60", "45"), {"margin_cn": "15.0", "verdict": "rein_held"}),
            (("35", "45"), {"margin_cn": "-10.0", "verdict": "rein_slips"}),
        ],
    ),
    (
        "equestrian-helmet-fit",
        ("helmet_circumference_cm", "head_circumference_cm"),
        [
            (("58", "57"), {"ease_cm": "1.0", "verdict": "helmet_fits"}),
            (("61", "57"), {"ease_cm": "4.0", "verdict": "helmet_off"}),
        ],
    ),
    (
        "equestrian-breeches-rise",
        ("breeches_waist_cm", "waist_cm", "rise_cm"),
        [
            (("74", "72", "30"), {"waist_ease_cm": "2.0", "verdict": "rise_high"}),
            (("74", "72", "24"), {"waist_ease_cm": "2.0", "verdict": "rise_mid"}),
        ],
    ),
    (
        "equestrian-stock-tie",
        ("stock_tie_length_cm", "neck_cm"),
        [
            (("110", "40"), {"wraps": "2.75", "verdict": "stock_wraps"}),
            (("70", "40"), {"wraps": "1.75", "verdict": "stock_short"}),
        ],
    ),
)


@calc_cases(EQUESTRIAN_CASES, group="production")
def test_equestrian_exact_outcomes() -> None:
    """Equestrian case table above carries the exact assertions."""


TENNIS_CASES = calc_tables(
    (
        "tennis-skirt-length",
        ("skirt_length_cm", "thigh_cm"),
        [
            (("34", "40"), {"skirt_share_pct": "85.00", "verdict": "skirt_match"}),
            (("28", "40"), {"skirt_share_pct": "70.00", "verdict": "skirt_short"}),
        ],
    ),
    (
        "tennis-ball-pocket",
        ("ball_pocket_count", "balls"),
        [
            (("2", "2"), {"margin": 0, "verdict": "balls_carried"}),
            (("1", "2"), {"margin": -1, "verdict": "balls_short"}),
        ],
    ),
    (
        "tennis-visor-shade",
        ("visor_brim_cm", "face_width_cm"),
        [
            (("9", "16"), {"brim_ratio": "0.562", "verdict": "visor_shades"}),
            (("6", "16"), {"brim_ratio": "0.375", "verdict": "visor_narrow"}),
        ],
    ),
    (
        "tennis-sweatband-capacity",
        ("sweatband_absorbency_ml", "sweat_ml"),
        [
            (("60", "45"), {"margin_ml": "15.0", "verdict": "sweatband_holds"}),
            (("30", "45"), {"margin_ml": "-15.0", "verdict": "sweatband_saturated"}),
        ],
    ),
    (
        "tennis-shoe-lateral",
        ("shoe_lateral_support_n", "required_n"),
        [
            (("300", "250"), {"margin_n": "50.0", "verdict": "lateral_held"}),
            (("200", "250"), {"margin_n": "-50.0", "verdict": "lateral_rolls"}),
        ],
    ),
    (
        "tennis-dress-stretch",
        ("dress_stretch_bp", "required_bp"),
        [
            (("5000", "4000"), {"margin_bp": 1000, "verdict": "stretch_held"}),
            (("3000", "4000"), {"margin_bp": -1000, "verdict": "stretch_restricts"}),
        ],
    ),
    (
        "tennis-shorts-inseam",
        ("shorts_inseam_cm", "thigh_cm"),
        [
            (("18", "32"), {"inseam_share_pct": "56.25", "verdict": "inseam_match"}),
            (("13", "32"), {"inseam_share_pct": "40.62", "verdict": "inseam_short"}),
        ],
    ),
    (
        "tennis-warmup-ratio",
        ("warmup_minutes", "match_minutes"),
        [
            (("20", "120"), {"warmup_share_pct": "16.67", "verdict": "warmup_ample"}),
            (("10", "120"), {"warmup_share_pct": "8.33", "verdict": "warmup_brief"}),
        ],
    ),
)


@calc_cases(TENNIS_CASES, group="production")
def test_tennis_exact_outcomes() -> None:
    """Tennis case table above carries the exact assertions."""


WINTER_CASES = calc_tables(
    (
        "winter-coat-length",
        ("coat_length_cm", "torso_cm"),
        [
            (("105", "62"), {"coat_share_pct": "169.35", "verdict": "coat_long"}),
            (("80", "62"), {"coat_share_pct": "129.03", "verdict": "coat_short"}),
        ],
    ),
    (
        "winter-glove-insulation",
        ("glove_insulation_gsm", "temperature_c"),
        [(("120", "-8"), {"verdict": "gloves_warm"}), (("60", "-8"), {"verdict": "gloves_cold"})],
    ),
    (
        "winter-scarf-wraps",
        ("scarf_length_cm", "neck_cm", "wraps"),
        [
            (("200", "40", "2"), {"tail_cm": "60.0", "verdict": "scarf_tails_long"}),
            (("130", "40", "2"), {"tail_cm": "25.0", "verdict": "scarf_tails_long"}),
        ],
    ),
    (
        "winter-boot-insulation",
        ("boot_insulation_gsm", "temperature_c"),
        [(("250", "-12"), {"verdict": "boots_warm"}), (("120", "-12"), {"verdict": "boots_cold"})],
    ),
    (
        "winter-hat-coverage",
        ("hat_coverage_bp", "required_bp"),
        [
            (("9500", "9000"), {"margin_bp": 500, "verdict": "ears_covered"}),
            (("8000", "9000"), {"margin_bp": -1000, "verdict": "ears_exposed"}),
        ],
    ),
    (
        "winter-layer-count",
        ("thermal_layers", "temperature_c"),
        [
            (("3", "-15"), {"needed_layers": 3, "verdict": "layers_held"}),
            (("2", "-15"), {"needed_layers": 3, "margin": -1, "verdict": "layers_short"}),
        ],
    ),
    (
        "winter-hand-warmer",
        ("hand_warmer_hours", "required_hours"),
        [
            (("8", "6"), {"margin_hours": "2.0", "verdict": "warmer_held"}),
            (("4", "6"), {"margin_hours": "-2.0", "verdict": "warmer_fades"}),
        ],
    ),
    (
        "winter-coat-fill",
        ("coat_fill_grams", "garment_area_m2"),
        [
            (("300", "2.2"), {"grams_per_m2": "136.4", "verdict": "fill_warm"}),
            (("180", "2.2"), {"grams_per_m2": "81.8", "verdict": "fill_light"}),
        ],
    ),
)


@calc_cases(WINTER_CASES, group="production")
def test_winter_exact_outcomes() -> None:
    """Winter case table above carries the exact assertions."""


ARCHERY_CASES = calc_tables(
    (
        "archery-arm-guard",
        ("arm_guard_length_cm", "forearm_cm"),
        [
            (("22", "28"), {"coverage_pct": "78.57", "verdict": "forearm_covered"}),
            (("16", "28"), {"coverage_pct": "57.14", "verdict": "forearm_exposed"}),
        ],
    ),
    (
        "archery-chest-guard",
        ("chest_guard_coverage_bp", "required_bp"),
        [
            (("8000", "7000"), {"margin_bp": 1000, "verdict": "chest_covered"}),
            (("6000", "7000"), {"margin_bp": -1000, "verdict": "chest_exposed"}),
        ],
    ),
    (
        "archery-finger-tab",
        ("finger_tab_thickness_mm", "draw_weight_kg"),
        [
            (("3", "20"), {"mm_per_kg": "0.150", "verdict": "tab_protects"}),
            (("1.5", "20"), {"mm_per_kg": "0.075", "verdict": "tab_thin"}),
        ],
    ),
    (
        "archery-quiver-capacity",
        ("quiver_capacity", "arrows"),
        [
            (("12", "9"), {"margin": 3, "verdict": "arrows_carried"}),
            (("6", "9"), {"margin": -3, "verdict": "arrows_short"}),
        ],
    ),
    (
        "archery-sleeve-clearance",
        ("sleeve_tightness_bp", "required_bp"),
        [
            (("8500", "8000"), {"margin_bp": 500, "verdict": "sleeve_clear"}),
            (("7000", "8000"), {"margin_bp": -1000, "verdict": "sleeve_catches"}),
        ],
    ),
    (
        "archery-hat-brim",
        ("hat_brim_cm", "face_width_cm"),
        [
            (("9", "16"), {"brim_ratio": "0.562", "verdict": "brim_shades"}),
            (("6", "16"), {"brim_ratio": "0.375", "verdict": "brim_narrow"}),
        ],
    ),
    (
        "archery-stance-grip",
        ("shoe_grip", "required_grip"),
        [
            (("0.6", "0.5"), {"margin": "0.100", "verdict": "stance_held"}),
            (("0.4", "0.5"), {"margin": "-0.100", "verdict": "stance_slips"}),
        ],
    ),
    (
        "archery-bow-sling",
        ("bow_sling_length_cm", "wrist_cm"),
        [
            (("24", "18"), {"margin_cm": "6.0", "verdict": "sling_retains"}),
            (("15", "18"), {"margin_cm": "-3.0", "verdict": "sling_tight"}),
        ],
    ),
)


@calc_cases(ARCHERY_CASES, group="production")
def test_archery_exact_outcomes() -> None:
    """Archery case table above carries the exact assertions."""


FOOTBALL_CASES = calc_tables(
    (
        "football-number-height",
        ("shirt_number_height_cm", "required_cm"),
        [
            (("25", "20"), {"margin_cm": "5.0", "verdict": "number_visible"}),
            (("16", "20"), {"margin_cm": "-4.0", "verdict": "number_small"}),
        ],
    ),
    (
        "football-shorts-length",
        ("shorts_length_cm", "thigh_cm"),
        [
            (("36", "40"), {"shorts_share_pct": "90.00", "verdict": "shorts_classic"}),
            (("28", "40"), {"shorts_share_pct": "70.00", "verdict": "shorts_short"}),
        ],
    ),
    (
        "football-sock-height",
        ("sock_height_cm", "shin_cm"),
        [
            (("42", "40"), {"coverage_pct": "105.00", "verdict": "shin_covered"}),
            (("34", "40"), {"coverage_pct": "85.00", "verdict": "shin_exposed"}),
        ],
    ),
    (
        "football-shin-pad",
        ("shin_pad_length_cm", "shin_cm"),
        [
            (("32", "40"), {"coverage_pct": "80.00", "verdict": "pad_covered"}),
            (("24", "40"), {"coverage_pct": "60.00", "verdict": "pad_short"}),
        ],
    ),
    (
        "football-stud-length",
        ("boot_stud_length_mm", "pitch_hardness"),
        [
            (("16", "4"), {"verdict": "studs_matched"}),
            (("16", "8"), {"verdict": "studs_mismatched"}),
        ],
    ),
    (
        "football-goalkeeper-glove",
        ("goalkeeper_glove_size_cm", "hand_cm"),
        [
            (("24", "20"), {"ease_cm": "4.0", "verdict": "glove_fits"}),
            (("19", "20"), {"ease_cm": "-1.0", "verdict": "glove_tight"}),
        ],
    ),
    (
        "football-kit-weight",
        ("kit_weight_g", "body_weight_kg"),
        [
            (("600", "75"), {"share_pct": "0.80", "verdict": "kit_light"}),
            (("900", "75"), {"share_pct": "1.20", "verdict": "kit_heavy"}),
        ],
    ),
    (
        "football-training-bibs",
        ("training_bib_count", "squad_size"),
        [
            (("24", "22"), {"margin": 2, "verdict": "bibs_ample"}),
            (("18", "22"), {"margin": -4, "verdict": "bibs_short"}),
        ],
    ),
)


@calc_cases(FOOTBALL_CASES, group="production")
def test_football_exact_outcomes() -> None:
    """Football case table above carries the exact assertions."""


BASKETBALL_CASES = calc_tables(
    (
        "basketball-jersey-length",
        ("jersey_length_cm", "torso_cm"),
        [
            (("78", "62"), {"jersey_share_pct": "125.81", "verdict": "jersey_long"}),
            (("58", "62"), {"jersey_share_pct": "93.55", "verdict": "jersey_short"}),
        ],
    ),
    (
        "basketball-shorts-length",
        ("shorts_length_cm", "thigh_cm"),
        [
            (("44", "42"), {"shorts_share_pct": "104.76", "verdict": "shorts_classic"}),
            (("36", "42"), {"shorts_share_pct": "85.71", "verdict": "shorts_short"}),
        ],
    ),
    (
        "basketball-shoe-ankle",
        ("shoe_ankle_height_cm", "ankle_cm"),
        [
            (("16", "12"), {"margin_cm": "4.0", "verdict": "ankle_supported"}),
            (("10", "12"), {"margin_cm": "-2.0", "verdict": "ankle_low"}),
        ],
    ),
    (
        "basketball-compression-tights",
        ("compression_tights_bp", "required_bp"),
        [
            (("2000", "1500"), {"margin_bp": 500, "verdict": "compression_held"}),
            (("1000", "1500"), {"margin_bp": -500, "verdict": "compression_light"}),
        ],
    ),
    (
        "basketball-headband",
        ("headband_absorbency_ml", "sweat_ml"),
        [
            (("50", "40"), {"margin_ml": "10.0", "verdict": "headband_holds"}),
            (("30", "40"), {"margin_ml": "-10.0", "verdict": "headband_saturated"}),
        ],
    ),
    (
        "basketball-warmup-pants",
        ("warmup_pants_length_cm", "leg_cm"),
        [
            (("105", "100"), {"coverage_pct": "105.00", "verdict": "pants_full"}),
            (("92", "100"), {"coverage_pct": "92.00", "verdict": "pants_short"}),
        ],
    ),
    (
        "basketball-shooting-sleeve",
        ("shooting_sleeve_compression_bp", "required_bp"),
        [
            (("1800", "1500"), {"margin_bp": 300, "verdict": "sleeve_held"}),
            (("1200", "1500"), {"margin_bp": -300, "verdict": "sleeve_light"}),
        ],
    ),
    (
        "basketball-kit-weight",
        ("kit_weight_g", "body_weight_kg"),
        [
            (("550", "85"), {"g_per_kg": "6.47", "verdict": "kit_light"}),
            (("1000", "85"), {"g_per_kg": "11.76", "verdict": "kit_heavy"}),
        ],
    ),
)


@calc_cases(BASKETBALL_CASES, group="production")
def test_basketball_exact_outcomes() -> None:
    """Basketball case table above carries the exact assertions."""


RUGBY_CASES = calc_tables(
    (
        "rugby-jersey-tightness",
        ("jersey_tightness_bp", "required_bp"),
        [
            (("8500", "8000"), {"margin_bp": 500, "verdict": "jersey_held"}),
            (("7000", "8000"), {"margin_bp": -1000, "verdict": "jersey_grabbed"}),
        ],
    ),
    (
        "rugby-shorts-length",
        ("shorts_length_cm", "thigh_cm"),
        [
            (("36", "42"), {"shorts_share_pct": "85.71", "verdict": "shorts_classic"}),
            (("30", "42"), {"shorts_share_pct": "71.43", "verdict": "shorts_short"}),
        ],
    ),
    (
        "rugby-scrum-cap",
        ("scrum_cap_coverage_bp", "required_bp"),
        [
            (("9000", "8500"), {"margin_bp": 500, "verdict": "cap_held"}),
            (("8000", "8500"), {"margin_bp": -500, "verdict": "cap_gap"}),
        ],
    ),
    (
        "rugby-shoulder-pad",
        ("shoulder_pad_thickness_mm", "required_mm"),
        [
            (("10", "8"), {"margin_mm": "2.00", "verdict": "pad_held"}),
            (("6", "8"), {"margin_mm": "-2.00", "verdict": "pad_thin"}),
        ],
    ),
    (
        "rugby-stud-length",
        ("boot_stud_length_mm", "pitch_hardness"),
        [
            (("18", "4"), {"grip_index": "160.0", "verdict": "studs_matched"}),
            (("12", "8"), {"grip_index": "80.0", "verdict": "studs_mismatched"}),
        ],
    ),
    (
        "rugby-sock-height",
        ("sock_height_cm", "shin_cm"),
        [
            (("42", "40"), {"coverage_pct": "105.00", "verdict": "shin_covered"}),
            (("36", "40"), {"coverage_pct": "90.00", "verdict": "shin_exposed"}),
        ],
    ),
    (
        "rugby-mouthguard",
        ("mouthguard_thickness_mm", "required_mm"),
        [
            (("4", "3"), {"layer_ratio": "1.333", "verdict": "mouthguard_held"}),
            (("2", "3"), {"layer_ratio": "0.667", "verdict": "mouthguard_thin"}),
        ],
    ),
    (
        "rugby-kit-weight",
        ("kit_weight_g", "body_weight_kg"),
        [
            (("700", "95"), {"kit_share_pct": "0.74", "verdict": "kit_light"}),
            (("1300", "95"), {"kit_share_pct": "1.37", "verdict": "kit_heavy"}),
        ],
    ),
)


@calc_cases(RUGBY_CASES, group="production")
def test_rugby_exact_outcomes() -> None:
    """Rugby case table above carries the exact assertions."""


GOLF_CASES = calc_tables(
    (
        "golf-polo-length",
        ("polo_shirt_length_cm", "torso_cm"),
        [
            (("72", "62"), {"polo_share_pct": "116.13", "verdict": "polo_tucked"}),
            (("58", "62"), {"polo_share_pct": "93.55", "verdict": "polo_rides_up"}),
        ],
    ),
    (
        "golf-trouser-break",
        ("trouser_break_cm", "inseam_cm"),
        [
            (("3", "80"), {"break_share_pct": "3.75", "verdict": "break_classic"}),
            (("1", "80"), {"break_share_pct": "1.25", "verdict": "break_short"}),
        ],
    ),
    (
        "golf-spike-density",
        ("spike_count", "sole_area_cm2"),
        [
            (("14", "150"), {"spikes_per_100cm2": "9.33", "verdict": "traction_held"}),
            (("9", "150"), {"spikes_per_100cm2": "6.00", "verdict": "traction_sparse"}),
        ],
    ),
    (
        "golf-glove-thickness",
        ("glove_thickness_mm", "grip_diameter_mm"),
        [
            (("0.5", "27"), {"thickness_share_pct": "1.85", "verdict": "feel_held"}),
            (("0.9", "27"), {"thickness_share_pct": "3.33", "verdict": "feel_dulled"}),
        ],
    ),
    (
        "golf-cap-brim",
        ("cap_brim_cm", "face_width_cm"),
        [
            (("9", "16"), {"brim_ratio": "0.562", "verdict": "brim_shades"}),
            (("6", "16"), {"brim_ratio": "0.375", "verdict": "brim_narrow"}),
        ],
    ),
    (
        "golf-rain-jacket",
        ("rain_jacket_head_mm", "required_mm"),
        [
            (("15000", "10000"), {"margin_mm": "5000", "verdict": "rain_held"}),
            (("8000", "10000"), {"margin_mm": "-2000", "verdict": "rain_leaks"}),
        ],
    ),
    (
        "golf-sweater-weight",
        ("sweater_weight_g", "body_weight_kg"),
        [
            (("450", "80"), {"g_per_kg": "5.62", "verdict": "sweater_light"}),
            (("800", "80"), {"g_per_kg": "10.00", "verdict": "sweater_heavy"}),
        ],
    ),
    (
        "golf-shorts-length",
        ("shorts_length_cm", "thigh_cm"),
        [
            (("40", "42"), {"shorts_share_pct": "95.24", "verdict": "shorts_classic"}),
            (("34", "42"), {"shorts_share_pct": "80.95", "verdict": "shorts_short"}),
        ],
    ),
)


@calc_cases(GOLF_CASES, group="production")
def test_golf_exact_outcomes() -> None:
    """Golf case table above carries the exact assertions."""


BASEBALL_CASES = calc_tables(
    (
        "baseball-jersey-length",
        ("jersey_length_cm", "torso_cm"),
        [
            (("76", "62"), {"jersey_share_pct": "122.58", "verdict": "jersey_tucked"}),
            (("58", "62"), {"jersey_share_pct": "93.55", "verdict": "jersey_short"}),
        ],
    ),
    (
        "baseball-pants-length",
        ("pants_length_cm", "leg_cm"),
        [
            (("104", "100"), {"coverage_pct": "104.00", "verdict": "pants_full"}),
            (("88", "100"), {"coverage_pct": "88.00", "verdict": "pants_knicker"}),
        ],
    ),
    (
        "baseball-cap-brim",
        ("cap_brim_cm", "face_width_cm"),
        [
            (("9", "16"), {"brim_ratio": "0.562", "verdict": "brim_shades"}),
            (("6", "16"), {"brim_ratio": "0.375", "verdict": "brim_narrow"}),
        ],
    ),
    (
        "baseball-batting-glove",
        ("batting_glove_thickness_mm", "required_mm"),
        [
            (("0.8", "0.6"), {"margin_mm": "0.20", "verdict": "grip_held"}),
            (("0.4", "0.6"), {"margin_mm": "-0.20", "verdict": "grip_thin"}),
        ],
    ),
    (
        "baseball-cleat-density",
        ("cleat_count", "sole_area_cm2"),
        [
            (("12", "150"), {"cleats_per_100cm2": "8.00", "verdict": "traction_held"}),
            (("9", "150"), {"cleats_per_100cm2": "6.00", "verdict": "traction_sparse"}),
        ],
    ),
    (
        "baseball-sliding-short",
        ("sliding_short_padding_mm", "required_mm"),
        [
            (("6", "5"), {"margin_mm": "1.00", "verdict": "slide_protected"}),
            (("4", "5"), {"margin_mm": "-1.00", "verdict": "slide_exposed"}),
        ],
    ),
    (
        "baseball-undershirt-weight",
        ("undershirt_weight_g", "body_weight_kg"),
        [
            (("180", "85"), {"g_per_kg": "2.12", "verdict": "shirt_light"}),
            (("320", "85"), {"g_per_kg": "3.76", "verdict": "shirt_heavy"}),
        ],
    ),
    (
        "baseball-belt-length",
        ("belt_length_cm", "waist_cm"),
        [
            (("105", "90"), {"ease_cm": "15.0", "verdict": "belt_fits"}),
            (("95", "90"), {"ease_cm": "5.0", "verdict": "belt_short"}),
        ],
    ),
)


@calc_cases(BASEBALL_CASES, group="production")
def test_baseball_exact_outcomes() -> None:
    """Baseball case table above carries the exact assertions."""


VOLLEYBALL_CASES = calc_tables(
    (
        "volleyball-jersey-length",
        ("jersey_length_cm", "torso_cm"),
        [
            (("70", "60"), {"jersey_share_pct": "116.67", "verdict": "jersey_long"}),
            (("55", "60"), {"jersey_share_pct": "91.67", "verdict": "jersey_short"}),
        ],
    ),
    (
        "volleyball-shorts-length",
        ("shorts_length_cm", "thigh_cm"),
        [
            (("32", "40"), {"shorts_share_pct": "80.00", "verdict": "shorts_classic"}),
            (("24", "40"), {"shorts_share_pct": "60.00", "verdict": "shorts_short"}),
        ],
    ),
    (
        "volleyball-knee-pad",
        ("knee_pad_coverage_bp", "required_bp"),
        [
            (("9000", "8500"), {"margin_bp": 500, "verdict": "knee_covered"}),
            (("8000", "8500"), {"margin_bp": -500, "verdict": "knee_exposed"}),
        ],
    ),
    (
        "volleyball-shoe-grip",
        ("shoe_grip", "required_grip"),
        [
            (("0.7", "0.6"), {"margin": "0.100", "verdict": "grip_held"}),
            (("0.5", "0.6"), {"margin": "-0.100", "verdict": "grip_slips"}),
        ],
    ),
    (
        "volleyball-arm-sleeve",
        ("arm_sleeve_compression_bp", "required_bp"),
        [
            (("1800", "1500"), {"margin_bp": 300, "verdict": "compression_held"}),
            (("1200", "1500"), {"margin_bp": -300, "verdict": "compression_light"}),
        ],
    ),
    (
        "volleyball-sock-height",
        ("sock_height_cm", "ankle_cm"),
        [
            (("16", "12"), {"margin_cm": "4.0", "verdict": "ankle_covered"}),
            (("10", "12"), {"margin_cm": "-2.0", "verdict": "ankle_exposed"}),
        ],
    ),
    (
        "volleyball-kit-weight",
        ("kit_weight_g", "body_weight_kg"),
        [
            (("450", "75"), {"g_per_kg": "6.00", "verdict": "kit_light"}),
            (("750", "75"), {"g_per_kg": "10.00", "verdict": "kit_heavy"}),
        ],
    ),
    (
        "volleyball-warmup-jacket",
        ("warmup_jacket_length_cm", "torso_cm"),
        [
            (("72", "60"), {"jacket_share_pct": "120.00", "verdict": "jacket_long"}),
            (("54", "60"), {"jacket_share_pct": "90.00", "verdict": "jacket_short"}),
        ],
    ),
)


@calc_cases(VOLLEYBALL_CASES, group="production")
def test_volleyball_exact_outcomes() -> None:
    """Volleyball case table above carries the exact assertions."""


SQUASH_CASES = calc_tables(
    (
        "squash-shoe-grip",
        ("shoe_grip", "required_grip"),
        [
            (("0.7", "0.6"), {"margin": "0.100", "verdict": "grip_held"}),
            (("0.5", "0.6"), {"margin": "-0.100", "verdict": "grip_slips"}),
        ],
    ),
    (
        "squash-eye-guard",
        ("eye_guard_coverage_bp", "required_bp"),
        [
            (("9500", "9000"), {"margin_bp": 500, "verdict": "eyes_covered"}),
            (("8500", "9000"), {"margin_bp": -500, "verdict": "eyes_exposed"}),
        ],
    ),
    (
        "squash-shirt-weight",
        ("shirt_weight_g", "body_weight_kg"),
        [
            (("110", "75"), {"g_per_kg": "1.47", "verdict": "shirt_light"}),
            (("190", "75"), {"g_per_kg": "2.53", "verdict": "shirt_heavy"}),
        ],
    ),
    (
        "squash-shorts-length",
        ("shorts_length_cm", "thigh_cm"),
        [
            (("36", "42"), {"shorts_share_pct": "85.71", "verdict": "shorts_classic"}),
            (("30", "42"), {"shorts_share_pct": "71.43", "verdict": "shorts_short"}),
        ],
    ),
    (
        "squash-wristband",
        ("wristband_absorbency_ml", "sweat_ml"),
        [
            (("30", "25"), {"margin_ml": "5.0", "verdict": "wristband_holds"}),
            (("20", "25"), {"margin_ml": "-5.0", "verdict": "wristband_saturated"}),
        ],
    ),
    (
        "squash-sock-cushion",
        ("sock_cushion_mm", "court_hours"),
        [
            (("4", "2"), {"mm_per_hour": "2.00", "verdict": "cushion_held"}),
            (("2", "3"), {"mm_per_hour": "0.67", "verdict": "cushion_thin"}),
        ],
    ),
    (
        "squash-headband",
        ("headband_absorbency_ml", "sweat_ml"),
        [
            (("40", "35"), {"margin_ml": "5.0", "verdict": "headband_holds"}),
            (("28", "35"), {"margin_ml": "-7.0", "verdict": "headband_saturated"}),
        ],
    ),
    (
        "squash-kit-weight",
        ("kit_weight_g", "body_weight_kg"),
        [
            (("380", "75"), {"g_per_kg": "5.07", "verdict": "kit_light"}),
            (("600", "75"), {"g_per_kg": "8.00", "verdict": "kit_heavy"}),
        ],
    ),
)


@calc_cases(SQUASH_CASES, group="production")
def test_squash_exact_outcomes() -> None:
    """Squash case table above carries the exact assertions."""
