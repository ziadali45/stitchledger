"""Ergonomics calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

ERGONOMICS_CASES = [
    (
        "repetition-load-per-shift",
        {"repetitions_per_minute": "20", "shift_minutes": "480"},
        {"repetitions_per_shift": 9600, "verdict": "repetition_held"},
    ),
    (
        "reach-envelope-share",
        {"reach_cm": "60", "comfortable_reach_cm": "50"},
        {"reach_share_pct": "120.00", "excess_cm": "10.00", "verdict": "reach_stretched"},
    ),
    (
        "lighting-adequacy-ratio",
        {"lux_level": "600", "target_lux": "1000"},
        {"adequacy_pct": "60.00", "shortfall_lux": "400.00", "verdict": "lighting_dim"},
    ),
    (
        "rest-break-ratio",
        {"break_minutes": "60", "shift_minutes": "480"},
        {"break_share_pct": "12.50", "work_minutes": 420},
    ),
    (
        "seated-posture-share",
        {"seated_hours": "7", "shift_hours": "8"},
        {"seated_share_pct": "87.50", "verdict": "seated_long"},
    ),
    (
        "manual-handling-load",
        {"load_kg": "15", "lifts_per_hour": "40"},
        {"kg_per_hour": "600.00", "tonnes_per_shift": "4.80"},
    ),
    (
        "noise-dose-share",
        {"noise_db": "88", "exposure_hours": "4"},
        {"dose_pct": "100.00", "allowed_hours": "4.00", "verdict": "noise_held"},
    ),
    (
        "heat-stress-index",
        {"temperature_c": "32", "humidity_bp": "8000"},
        {"heat_index_c": "36.00", "verdict": "heat_high"},
    ),
    (
        "bench-height-fit",
        {"bench_height_cm": "95", "elbow_height_cm": "105"},
        {"offset_cm": "-10.00", "verdict": "bench_misfit"},
    ),
    (
        "pedal-cycle-load",
        {"pedal_cycles_per_minute": "15", "shift_minutes": "480"},
        {"cycles_per_shift": 7200, "verdict": "pedal_held"},
    ),
    (
        "visual-distance-fit",
        {"eye_distance_cm": "30", "target_distance_cm": "40"},
        {"distance_share_pct": "75.00", "verdict": "distance_close"},
    ),
    (
        "job-rotation-coverage",
        {"rotation_stations": "4", "operators": "6", "shift_minutes": "480"},
        {"minutes_per_station": "120.00", "verdict": "rotation_held"},
    ),
]

ERGONOMICS_REFUSALS = [
    ("rest-break-ratio", {"break_minutes": "500", "shift_minutes": "480"}),
    ("seated-posture-share", {"seated_hours": "9", "shift_hours": "8"}),
]


@calc_cases(ERGONOMICS_CASES, "quality")
def test_ergonomics_cases() -> None:
    pass


@calc_refusals(ERGONOMICS_REFUSALS)
def test_ergonomics_refusals() -> None:
    pass


SPORT_CASES = (
    calc_table(
        "compression-garment-grade",
        ("limb_circumference_cm", "garment_circumference_cm"),
        [
            (("40", "32"), {"reduction_pct": "20.00", "verdict": "compression_firm"}),
            (("40", "36"), {"reduction_pct": "10.00", "verdict": "compression_light"}),
        ],
    )
    + calc_table(
        "compression-pressure-margin",
        ("pressure_mmhg", "required_mmhg"),
        [
            (("22", "20"), {"margin_mmhg": "2.0", "verdict": "pressure_held"}),
            (("15", "20"), {"margin_mmhg": "-5.0", "verdict": "pressure_low"}),
        ],
    )
    + calc_table(
        "sweat-management-capacity",
        ("sweat_rate_ml_hour", "duration_hours", "absorbency_ml"),
        [
            (("800", "2", "2000"), {"produced_ml": "1600.0", "verdict": "sweat_managed"}),
            (("800", "3", "2000"), {"headroom_ml": "-400.0", "verdict": "sweat_saturated"}),
        ],
    )
    + calc_table(
        "running-gait-pace",
        ("stride_length_m", "cadence_spm"),
        [
            (("1.4", "180"), {"speed_kmh": "15.12", "verdict": "pace_fast"}),
            (("1.0", "160"), {"speed_kmh": "9.60", "verdict": "pace_steady"}),
        ],
    )
    + calc_table(
        "joint-flexion-strain",
        ("joint_angle_degrees", "fabric_strain_bp", "limit_bp"),
        [
            (("120", "1500", "2000"), {"strain_margin_bp": 500, "verdict": "flexion_free"}),
            (("120", "2500", "2000"), {"strain_margin_bp": -500, "verdict": "flexion_restricted"}),
        ],
    )
    + calc_table(
        "thermal-layering-need",
        ("thermal_resistance", "clo_required"),
        [
            (("1.5", "1.2"), {"clo_margin": "0.30", "verdict": "thermal_covered"}),
            (("0.8", "1.2"), {"clo_margin": "-0.40", "verdict": "thermal_short"}),
        ],
    )
    + calc_table(
        "chafe-resistance-cycles",
        ("chafe_cycles", "required_cycles", "friction_coefficient"),
        [
            (("50000", "40000", "0.3"), {"cycle_margin": 10000, "verdict": "chafe_held"}),
            (("30000", "40000", "0.3"), {"cycle_margin": -10000, "verdict": "chafe_risk"}),
        ],
    )
    + calc_table(
        "night-visibility-strip",
        ("reflective_strip_m", "visibility_required_m", "strip_width_cm"),
        [
            (("2.5", "2", "5"), {"reflective_area_cm2": "1250.0", "verdict": "visible_held"}),
            (("1.5", "2", "5"), {"margin_m": "-0.50", "verdict": "visible_short"}),
        ],
    )
)


@calc_cases(SPORT_CASES, group="quality")
def test_sportswear_exact_outcomes() -> None:
    """Sportswear case table above carries the exact assertions."""


ATHLEISURE_CASES = (
    calc_table(
        "athleisure-squat-strain",
        ("squat_depth_cm", "fabric_strain_bp", "limit_bp"),
        [
            (("45", "2500", "3000"), {"strain_margin_bp": 500, "verdict": "squat_opaque"}),
            (("45", "3500", "3000"), {"strain_margin_bp": -500, "verdict": "squat_sheer"}),
        ],
    )
    + calc_table(
        "athleisure-waistband-height",
        ("waistband_height_cm", "waist_cm"),
        [
            (("12", "72"), {"band_share_pct": "16.67", "verdict": "rise_high"}),
            (("7", "72"), {"band_share_pct": "9.72", "verdict": "rise_mid"}),
        ],
    )
    + calc_table(
        "athleisure-phone-pocket",
        ("pocket_depth_cm", "phone_length_cm"),
        [
            (("18", "16"), {"margin_cm": "2.0", "verdict": "phone_fits"}),
            (("14", "16"), {"margin_cm": "-2.0", "verdict": "phone_protrudes"}),
        ],
    )
    + calc_table(
        "athleisure-compression-level",
        ("compression_bp", "required_bp"),
        [
            (("2000", "1500"), {"margin_bp": 500, "verdict": "compression_held"}),
            (("1000", "1500"), {"margin_bp": -500, "verdict": "compression_light"}),
        ],
    )
    + calc_table(
        "athleisure-seam-placement",
        ("seam_offset_cm", "chafe_zone_cm"),
        [
            (("4", "3"), {"margin_cm": "1.0", "verdict": "seam_clear"}),
            (("2", "3"), {"margin_cm": "-1.0", "verdict": "seam_in_zone"}),
        ],
    )
    + calc_table(
        "athleisure-mesh-ventilation",
        ("mesh_share_bp", "ventilation_required_bp"),
        [
            (("1500", "1000"), {"mesh_pct": "15.00", "verdict": "ventilation_held"}),
            (("500", "1000"), {"margin_bp": -500, "verdict": "ventilation_low"}),
        ],
    )
    + calc_table(
        "athleisure-hem-grip",
        ("hem_grip_cn", "required_cn"),
        [
            (("80", "60"), {"margin_cn": "20.0", "verdict": "hem_stays"}),
            (("40", "60"), {"margin_cn": "-20.0", "verdict": "hem_rides"}),
        ],
    )
    + calc_table(
        "athleisure-size-inclusivity",
        ("size_range_count", "base_sizes"),
        [
            (("12", "6"), {"extra_sizes": 6, "verdict": "range_inclusive"}),
            (("8", "6"), {"extra_sizes": 2, "verdict": "range_standard"}),
        ],
    )
)


@calc_cases(ATHLEISURE_CASES, group="quality")
def test_athleisure_exact_outcomes() -> None:
    """Athleisure case table above carries the exact assertions."""


CYCLING_CASES = (
    calc_table(
        "cycling-chamois-comfort",
        ("chamois_thickness_mm", "ride_hours"),
        [
            (("14", "5"), {"mm_per_hour": "2.80", "verdict": "chamois_endurance"}),
            (("8", "2"), {"mm_per_hour": "4.00", "verdict": "chamois_standard"}),
        ],
    )
    + calc_table(
        "cycling-jersey-pockets",
        ("jersey_pocket_count", "pocket_depth_cm"),
        [
            (("3", "15"), {"total_depth_cm": "45.0", "verdict": "pockets_ample"}),
            (("2", "12"), {"total_depth_cm": "24.0", "verdict": "pockets_limited"}),
        ],
    )
    + calc_table(
        "cycling-bib-strap",
        ("bib_strap_width_cm", "torso_cm"),
        [
            (("6", "60"), {"strap_share_pct": "10.00", "verdict": "strap_wide"}),
            (("4", "60"), {"strap_share_pct": "6.67", "verdict": "strap_narrow"}),
        ],
    )
    + calc_table(
        "cycling-leg-gripper",
        ("leg_gripper_cn", "required_cn"),
        [
            (("90", "70"), {"margin_cn": "20.0", "verdict": "gripper_holds"}),
            (("50", "70"), {"margin_cn": "-20.0", "verdict": "gripper_slips"}),
        ],
    )
    + calc_table(
        "cycling-reflective-area",
        ("reflective_area_cm2", "required_cm2"),
        [
            (("120", "100"), {"margin_cm2": "20.0", "verdict": "visible_held"}),
            (("80", "100"), {"margin_cm2": "-20.0", "verdict": "visible_low"}),
        ],
    )
    + calc_table(
        "cycling-sleeve-length",
        ("sleeve_length_cm", "arm_length_cm"),
        [
            (("52", "62"), {"sleeve_share_pct": "83.87", "verdict": "sleeve_aero"}),
            (("40", "62"), {"sleeve_share_pct": "64.52", "verdict": "sleeve_short"}),
        ],
    )
    + calc_table(
        "cycling-jersey-zip",
        ("zip_length_cm", "torso_cm"),
        [
            (("58", "62"), {"zip_share_pct": "93.55", "verdict": "zip_full"}),
            (("40", "62"), {"zip_share_pct": "64.52", "verdict": "zip_partial"}),
        ],
    )
    + calc_table(
        "cycling-shorts-inseam",
        ("shorts_inseam_cm", "thigh_cm"),
        [
            (("24", "32"), {"inseam_share_pct": "75.00", "verdict": "inseam_long"}),
            (("18", "32"), {"inseam_share_pct": "56.25", "verdict": "inseam_short"}),
        ],
    )
)


@calc_cases(CYCLING_CASES, group="quality")
def test_cycling_exact_outcomes() -> None:
    """Cycling case table above carries the exact assertions."""


YOGA_CASES = (
    calc_table(
        "yoga-mat-cushioning",
        ("mat_thickness_mm", "joint_load_kg"),
        [
            (("8", "40"), {"mm_per_kg": "0.200", "verdict": "mat_cushioned"}),
            (("4", "40"), {"mm_per_kg": "0.100", "verdict": "mat_thin"}),
        ],
    )
    + calc_table(
        "yoga-legging-stretch",
        ("legging_stretch_bp", "required_bp"),
        [
            (("7000", "6000"), {"margin_bp": 1000, "verdict": "stretch_held"}),
            (("5000", "6000"), {"margin_bp": -1000, "verdict": "stretch_restricts"}),
        ],
    )
    + calc_table(
        "yoga-strap-reach",
        ("strap_length_cm", "reach_cm"),
        [
            (("240", "180"), {"margin_cm": "60.0", "verdict": "strap_reaches"}),
            (("150", "180"), {"margin_cm": "-30.0", "verdict": "strap_short"}),
        ],
    )
    + calc_table(
        "yoga-block-support",
        ("block_height_cm", "flexibility_cm"),
        [
            (("15", "8"), {"combined_cm": "23.0", "verdict": "block_supports"}),
            (("10", "5"), {"combined_cm": "15.0", "verdict": "block_low"}),
        ],
    )
    + calc_table(
        "yoga-top-stay",
        ("top_stay_bp", "required_bp"),
        [
            (("9000", "8000"), {"margin_bp": 1000, "verdict": "top_stays"}),
            (("7000", "8000"), {"margin_bp": -1000, "verdict": "top_slides"}),
        ],
    )
    + calc_table(
        "yoga-grip-socks",
        ("grip_socks_bp", "required_bp"),
        [
            (("8500", "8000"), {"margin_bp": 500, "verdict": "grip_held"}),
            (("7000", "8000"), {"margin_bp": -1000, "verdict": "grip_slips"}),
        ],
    )
    + calc_table(
        "yoga-bolster-support",
        ("bolster_length_cm", "spine_cm"),
        [
            (("70", "65"), {"margin_cm": "5.0", "verdict": "bolster_supports"}),
            (("55", "65"), {"margin_cm": "-10.0", "verdict": "bolster_short"}),
        ],
    )
    + calc_table(
        "yoga-pose-pace",
        ("class_minutes", "poses"),
        [
            (("60", "40"), {"minutes_per_pose": "1.50", "verdict": "pace_flowing"}),
            (("60", "20"), {"minutes_per_pose": "3.00", "verdict": "pace_held"}),
        ],
    )
)


@calc_cases(YOGA_CASES, group="quality")
def test_yoga_exact_outcomes() -> None:
    """Yoga case table above carries the exact assertions."""


ROWING_CASES = (
    calc_table(
        "rowing-unisuit-stretch",
        ("unisuit_stretch_bp", "required_bp"),
        [
            (("6000", "5000"), {"margin_bp": 1000, "verdict": "stroke_free"}),
            (("4000", "5000"), {"margin_bp": -1000, "verdict": "stroke_restricted"}),
        ],
    )
    + calc_table(
        "rowing-seat-pad",
        ("seat_pad_thickness_mm", "rowing_minutes"),
        [
            (("12", "90"), {"mm_per_hour": "8.00", "verdict": "seat_cushioned"}),
            (("6", "90"), {"mm_per_hour": "4.00", "verdict": "seat_hard"}),
        ],
    )
    + calc_table(
        "rowing-splash-top",
        ("splash_top_head_mm", "required_mm"),
        [
            (("10000", "8000"), {"margin_mm": 2000, "verdict": "splash_held"}),
            (("6000", "8000"), {"margin_mm": -2000, "verdict": "splash_leaks"}),
        ],
    )
    + calc_table(
        "rowing-oar-grip",
        ("glove_grip_cn", "oar_tension_cn"),
        [
            (("70", "55"), {"margin_cn": "15.0", "verdict": "oar_held"}),
            (("40", "55"), {"margin_cn": "-15.0", "verdict": "oar_slips"}),
        ],
    )
    + calc_table(
        "rowing-visor-shade",
        ("visor_brim_cm", "face_width_cm"),
        [
            (("9", "16"), {"brim_ratio": "0.562", "verdict": "visor_shades"}),
            (("6", "16"), {"brim_ratio": "0.375", "verdict": "visor_narrow"}),
        ],
    )
    + calc_table(
        "rowing-thermal-top",
        ("thermal_top_gsm", "air_temp_c"),
        [(("220", "8"), {"verdict": "thermal_held"}), (("150", "8"), {"verdict": "thermal_cold"})],
    )
    + calc_table(
        "rowing-shorts-inseam",
        ("shorts_inseam_cm", "thigh_cm"),
        [
            (("24", "32"), {"inseam_share_pct": "75.00", "verdict": "inseam_long"}),
            (("18", "32"), {"inseam_share_pct": "56.25", "verdict": "inseam_short"}),
        ],
    )
    + calc_table(
        "rowing-stroke-volume",
        ("stroke_rate_spm", "outing_minutes"),
        [
            (("28", "90"), {"total_strokes": 2520, "verdict": "volume_high"}),
            (("24", "60"), {"total_strokes": 1440, "verdict": "volume_standard"}),
        ],
    )
)


@calc_cases(ROWING_CASES, group="quality")
def test_rowing_exact_outcomes() -> None:
    """Rowing case table above carries the exact assertions."""


TRIATHLON_CASES = (
    calc_table(
        "triathlon-wetsuit-thickness",
        ("wetsuit_thickness_mm", "water_temp_c"),
        [(("5", "16"), {"verdict": "wetsuit_warm"}), (("3", "16"), {"verdict": "wetsuit_cold"})],
    )
    + calc_table(
        "triathlon-gel-pockets",
        ("trisuit_pocket_count", "gels"),
        [
            (("4", "3"), {"margin": 1, "verdict": "gels_carried"}),
            (("2", "3"), {"margin": -1, "verdict": "gels_short"}),
        ],
    )
    + calc_table(
        "triathlon-transition-time",
        ("transition_seconds", "allowed_seconds"),
        [
            (("90", "120"), {"margin_seconds": 30, "verdict": "transition_fast"}),
            (("150", "120"), {"margin_seconds": -30, "verdict": "transition_slow"}),
        ],
    )
    + calc_table(
        "triathlon-race-belt",
        ("race_belt_length_cm", "waist_cm"),
        [
            (("95", "86"), {"ease_cm": "9.0", "verdict": "belt_fits"}),
            (("82", "86"), {"ease_cm": "-4.0", "verdict": "belt_tight"}),
        ],
    )
    + calc_table(
        "triathlon-elastic-laces",
        ("shoe_elastic_laces", "transition_saving_seconds"),
        [
            (("2", "20"), {"saving_seconds": 20, "verdict": "laces_fitted"}),
            (("0", "0"), {"saving_seconds": 0, "verdict": "laces_standard"}),
        ],
    )
    + calc_table(
        "triathlon-swim-cap",
        ("swim_cap_circumference_cm", "head_circumference_cm"),
        [
            (("54", "57"), {"margin_cm": "3.0", "verdict": "cap_grips"}),
            (("59", "57"), {"margin_cm": "-2.0", "verdict": "cap_slips"}),
        ],
    )
    + calc_table(
        "triathlon-aero-helmet",
        ("aero_helmet_tail_cm", "head_length_cm"),
        [
            (("28", "24"), {"tail_ratio": "1.167", "verdict": "helmet_aero"}),
            (("20", "24"), {"tail_ratio": "0.833", "verdict": "helmet_standard"}),
        ],
    )
    + calc_table(
        "triathlon-nutrition-rate",
        ("nutrition_gels", "race_hours"),
        [
            (("10", "4"), {"gels_per_hour": "2.50", "verdict": "nutrition_ample"}),
            (("6", "4"), {"gels_per_hour": "1.50", "verdict": "nutrition_light"}),
        ],
    )
)


@calc_cases(TRIATHLON_CASES, group="quality")
def test_triathlon_exact_outcomes() -> None:
    """Triathlon case table above carries the exact assertions."""


RUNNING_CASES = (
    calc_table(
        "running-shoe-drop",
        ("shoe_drop_mm", "required_drop_mm"),
        [
            (("8", "8"), {"margin_mm": "0.00", "verdict": "drop_matched"}),
            (("4", "10"), {"margin_mm": "-6.00", "verdict": "drop_off"}),
        ],
    )
    + calc_table(
        "running-shorts-split",
        ("shorts_split_cm", "thigh_cm"),
        [
            (("10", "40"), {"split_share_pct": "25.00", "verdict": "split_ample"}),
            (("5", "40"), {"split_share_pct": "12.50", "verdict": "split_limited"}),
        ],
    )
    + calc_table(
        "running-singlet-weight",
        ("singlet_weight_g", "body_weight_kg"),
        [
            (("90", "70"), {"share_pct": "0.13", "verdict": "singlet_light"}),
            (("200", "70"), {"share_pct": "0.29", "verdict": "singlet_heavy"}),
        ],
    )
    + calc_table(
        "running-sock-cushion",
        ("sock_cushion_mm", "distance_km"),
        [
            (("4", "42"), {"mm_per_10km": "0.95", "verdict": "cushion_held"}),
            (("2", "42"), {"mm_per_10km": "0.48", "verdict": "cushion_thin"}),
        ],
    )
    + calc_table(
        "running-cap-brim",
        ("cap_brim_cm", "face_width_cm"),
        [
            (("9", "16"), {"brim_ratio": "0.562", "verdict": "brim_shades"}),
            (("6", "16"), {"brim_ratio": "0.375", "verdict": "brim_narrow"}),
        ],
    )
    + calc_table(
        "running-arm-sleeve",
        ("arm_sleeve_compression_bp", "required_bp"),
        [
            (("2000", "1500"), {"margin_bp": 500, "verdict": "compression_held"}),
            (("1000", "1500"), {"margin_bp": -500, "verdict": "compression_light"}),
        ],
    )
    + calc_table(
        "running-gel-belt",
        ("belt_pocket_count", "gels"),
        [
            (("6", "5"), {"margin": 1, "verdict": "gels_carried"}),
            (("4", "5"), {"margin": -1, "verdict": "gels_short"}),
        ],
    )
    + calc_table(
        "running-reflective-area",
        ("reflective_area_cm2", "required_cm2"),
        [
            (("150", "100"), {"margin_cm2": "50.0", "verdict": "visible_held"}),
            (("80", "100"), {"margin_cm2": "-20.0", "verdict": "visible_low"}),
        ],
    )
)


@calc_cases(RUNNING_CASES, group="quality")
def test_running_exact_outcomes() -> None:
    """Running case table above carries the exact assertions."""


BADMINTON_CASES = (
    calc_table(
        "badminton-shoe-grip",
        ("shoe_grip", "required_grip"),
        [
            (("0.7", "0.6"), {"margin": "0.100", "verdict": "grip_held"}),
            (("0.5", "0.6"), {"margin": "-0.100", "verdict": "grip_slips"}),
        ],
    )
    + calc_table(
        "badminton-shirt-weight",
        ("shirt_weight_g", "body_weight_kg"),
        [
            (("110", "70"), {"g_per_kg": "1.57", "verdict": "shirt_light"}),
            (("180", "70"), {"g_per_kg": "2.57", "verdict": "shirt_heavy"}),
        ],
    )
    + calc_table(
        "badminton-shorts-length",
        ("shorts_length_cm", "thigh_cm"),
        [
            (("36", "40"), {"shorts_share_pct": "90.00", "verdict": "shorts_classic"}),
            (("28", "40"), {"shorts_share_pct": "70.00", "verdict": "shorts_short"}),
        ],
    )
    + calc_table(
        "badminton-wristband",
        ("wristband_absorbency_ml", "sweat_ml"),
        [
            (("30", "25"), {"margin_ml": "5.0", "verdict": "wristband_holds"}),
            (("20", "25"), {"margin_ml": "-5.0", "verdict": "wristband_saturated"}),
        ],
    )
    + calc_table(
        "badminton-sock-cushion",
        ("sock_cushion_mm", "court_hours"),
        [
            (("4", "3"), {"mm_per_hour": "1.33", "verdict": "cushion_held"}),
            (("2", "3"), {"mm_per_hour": "0.67", "verdict": "cushion_thin"}),
        ],
    )
    + calc_table(
        "badminton-skirt-length",
        ("skirt_length_cm", "thigh_cm"),
        [
            (("34", "40"), {"skirt_share_pct": "85.00", "verdict": "skirt_classic"}),
            (("28", "40"), {"skirt_share_pct": "70.00", "verdict": "skirt_short"}),
        ],
    )
    + calc_table(
        "badminton-headband",
        ("headband_absorbency_ml", "sweat_ml"),
        [
            (("40", "35"), {"margin_ml": "5.0", "verdict": "headband_holds"}),
            (("28", "35"), {"margin_ml": "-7.0", "verdict": "headband_saturated"}),
        ],
    )
    + calc_table(
        "badminton-kit-weight",
        ("kit_weight_g", "body_weight_kg"),
        [
            (("350", "70"), {"g_per_kg": "5.00", "verdict": "kit_light"}),
            (("560", "70"), {"g_per_kg": "8.00", "verdict": "kit_heavy"}),
        ],
    )
)


@calc_cases(BADMINTON_CASES, group="quality")
def test_badminton_exact_outcomes() -> None:
    """Badminton case table above carries the exact assertions."""
