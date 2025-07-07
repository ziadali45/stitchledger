"""Exact outcomes for sewing-operation calculators.

Hand-derived: 5 stitches/cm over 40 cm is 200 stitches at 2.00 mm;
grin index 300/100*0.8/1 = 2.40; bobbin 90 m at 3.15 m a garment
runs 28 garments; heat index 5000*4/(80*100) = 2.50.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

SEWING_OPS_CASES = (
    calc_table(
        "stitch-length-strength",
        ("stitches_per_cm", "thread_strength_n", "seam_length_cm"),
        [
            (
                ("5", "12", "40"),
                {
                    "stitches_in_seam": 200,
                    "thread_load_capacity_n": "60.00",
                    "stitch_length_mm": "2.00",
                },
            ),
            (("7", "10", "30"), {"stitches_in_seam": 210, "verdict": "dense_stitch"}),
        ],
    )
    + calc_table(
        "seam-grin-risk",
        ("seam_allowance_cm", "fabric_weight_gsm", "tension_bp"),
        [
            (
                ("1", "300", "8000"),
                {"grin_index": "2.4000", "allowance_mm": "10.00", "verdict": "grin_risk"},
            ),
            (("1.5", "150", "5000"), {"grin_index": "0.5000", "verdict": "seam_closed"}),
        ],
    )
    + calc_table(
        "bobbin-capacity-plan",
        ("bobbin_thread_m", "seam_length_m", "garments", "waste_bp"),
        [
            (
                ("90", "3", "500", None),
                {
                    "garments_per_bobbin": 28,
                    "bobbins_for_order": 18,
                    "thread_per_garment_m": "3.15",
                },
            ),
            (("30", "4", "100", "0"), {"garments_per_bobbin": 7, "verdict": "frequent_changes"}),
        ],
    )
    + calc_table(
        "needle-heat-risk",
        ("speed_spm", "fabric_layers", "needle_size_nm"),
        [
            (
                ("5000", "4", "80"),
                {"heat_index": "2.5000", "stitches_per_second": "83.33", "verdict": "cool_running"},
            ),
            (("7000", "12", "65"), {"heat_index": "12.9231", "verdict": "melt_risk"}),
        ],
    )
    + calc_table(
        "thread-tension-balance",
        ("needle_tension_cn", "bobbin_tension_cn"),
        [
            (
                ("120", "60"),
                {
                    "tension_ratio": "2.0000",
                    "total_tension_cn": "180.00",
                    "verdict": "balanced_lock",
                },
            ),
            (("180", "60"), {"tension_ratio": "3.0000", "verdict": "needle_tight"}),
        ],
    )
    + calc_table(
        "presser-foot-pressure",
        ("spring_force_n", "foot_area_cm2", "fabric_layers"),
        [
            (
                ("30", "6", "2"),
                {
                    "foot_pressure_n_cm2": "5.0000",
                    "pressure_per_layer": "2.5000",
                    "verdict": "feeding",
                },
            ),
            (("6", "6", "2"), {"foot_pressure_n_cm2": "1.0000", "verdict": "ply_creep"}),
        ],
    )
    + calc_table(
        "seam-pucker-index",
        ("stitches_per_cm", "thread_tension_cn", "fabric_gsm"),
        [
            (("6", "150", "100"), {"pucker_index": "9.0000", "verdict": "pucker_risk"}),
            (("4", "80", "250"), {"pucker_index": "1.2800", "verdict": "flat_seam"}),
        ],
    )
    + calc_table(
        "bartack-density-strength",
        ("bartack_stitches", "thread_strength_n", "bartack_length_mm"),
        [
            (
                ("42", "12", "10"),
                {
                    "holding_strength_n": "352.80",
                    "stitches_per_mm": "4.20",
                    "verdict": "anchor_strong",
                },
            )
        ],
    )
    + calc_table(
        "snap-pull-margin",
        ("snap_pull_n", "required_pull_n", "snaps"),
        [
            (
                ("90", "70", "5"),
                {"pull_margin_n": "20.00", "margin_pct": "28.57", "garment_pull_total_n": "450.00"},
            ),
            (("60", "70", "5"), {"pull_margin_n": "-10.00", "verdict": "snap_weak"}),
        ],
    )
    + calc_table(
        "eyelet-spacing-load",
        ("eyelet_spacing_cm", "load_per_eyelet_n", "eyelets"),
        [
            (
                ("2.5", "40", "9"),
                {"total_load_n": "360.00", "edge_length_cm": "20.00", "load_per_cm_n": "16.00"},
            ),
            (("1.5", "40", "9"), {"load_per_cm_n": "26.67", "verdict": "tear_out_risk"}),
        ],
    )
    + calc_table(
        "knit-panel-stitch-count",
        ("courses_per_cm", "wales_per_cm", "panel_width_cm", "panel_length_cm"),
        [
            (
                ("4", "3", "50", "60"),
                {
                    "course_rows": "240",
                    "needle_wales": "150",
                    "total_loops": "36000",
                    "verdict": "panel_standard",
                },
            ),
            (
                ("6", "5", "60", "80"),
                {"total_loops": "144000", "loops_per_cm2": "30.00", "verdict": "panel_standard"},
            ),
        ],
    )
    + calc_table(
        "knit-yarn-consumption",
        ("total_loops", "loop_length_mm", "yarn_tex"),
        [
            (
                ("108000", "5", "30"),
                {"yarn_metres": "540.0", "yarn_grams": "16.2", "verdict": "yarn_standard"},
            ),
            (
                ("900000", "6", "120"),
                {"yarn_metres": "5400.0", "yarn_grams": "648.0", "verdict": "yarn_heavy"},
            ),
        ],
    )
    + calc_table(
        "knit-shrinkage-allowance",
        ("finished_length_cm", "shrinkage_bp"),
        [
            (
                ("60", "500"),
                {"knit_length_cm": "63.16", "allowance_cm": "3.16", "verdict": "shrinkage_held"},
            ),
            (("60", "1200"), {"knit_length_cm": "68.18", "verdict": "shrinkage_high"}),
        ],
    )
    + calc_table(
        "knit-rib-recovery",
        ("original_cm", "stretched_cm", "recovered_cm"),
        [
            (
                ("10", "15", "10.5"),
                {"recovery_pct": "90.00", "residual_growth_cm": "0.50", "verdict": "rib_recovers"},
            ),
            (("10", "15", "12"), {"recovery_pct": "60.00", "verdict": "rib_baggy"}),
        ],
    )
    + calc_table(
        "knit-panel-weight",
        ("panel_width_cm", "panel_length_cm", "gsm"),
        [
            (
                ("50", "60", "220"),
                {"area_m2": "0.3000", "panel_grams": "66.0", "verdict": "panel_light"},
            ),
            (("80", "100", "600"), {"panel_grams": "480.0", "verdict": "panel_heavy"}),
        ],
    )
    + calc_table(
        "knit-machine-needle-count",
        ("gauge", "bed_width_inches"),
        [
            (("14", "52"), {"pitch_mm": "1.814", "needle_count": "728", "verdict": "fine_gauge"}),
            (("7", "48"), {"pitch_mm": "3.629", "needle_count": "336", "verdict": "coarse_gauge"}),
        ],
    )
    + calc_table(
        "knit-stitch-time",
        ("total_loops", "machine_speed_spm", "efficiency_bp"),
        [
            (("108000", "1200", "8000"), {"planned_minutes": "112.50", "verdict": "panel_slow"}),
            (
                ("36000", "1500", "9000"),
                {"raw_minutes": "24.00", "planned_minutes": "26.67", "verdict": "panel_quick"},
            ),
        ],
    )
    + calc_table(
        "knit-linking-capacity",
        ("panels", "linking_minutes_each", "operators"),
        [
            (("240", "6", "4"), {"elapsed_minutes": "360.0", "verdict": "linking_held"}),
            (("480", "8", "4"), {"elapsed_minutes": "960.0", "verdict": "linking_bottleneck"}),
        ],
    )
)

SEWING_OPS_REFUSALS = [
    ("bobbin-capacity-plan", {"bobbin_thread_m": "2", "seam_length_m": "3", "garments": "10"}),
    ("knit-rib-recovery", {"original_cm": "10", "stretched_cm": "9", "recovered_cm": "10"}),
    ("knit-shrinkage-allowance", {"finished_length_cm": "60", "shrinkage_bp": "10000"}),
]


@calc_cases(SEWING_OPS_CASES, group="production")
def test_sewing_ops_exact_outcomes() -> None:
    """Sewing-operation case table above carries the exact assertions."""


@calc_refusals(SEWING_OPS_REFUSALS)
def test_sewing_ops_refusals() -> None:
    """Sewing-operation refusal table above carries the typed codes."""


HOSIERY_CASES = (
    calc_table(
        "hosiery-denier-per-filament",
        ("denier", "filaments"),
        [
            (("20", "34"), {"denier_per_filament": "0.588", "verdict": "microfibre"}),
            (("70", "34"), {"denier_per_filament": "2.059", "verdict": "standard_filament"}),
        ],
    )
    + calc_table(
        "hosiery-knit-time",
        ("courses", "machine_speed_rpm", "feeders"),
        [
            (
                ("1200", "400", "2"),
                {"minutes_per_sock": "1.50", "pairs_per_hour": "20.0", "verdict": "knit_fast"},
            ),
            (("2400", "300", "1"), {"minutes_per_sock": "8.00", "verdict": "knit_slow"}),
        ],
    )
    + calc_table(
        "hosiery-size-grading",
        ("leg_length_cm", "foot_length_cm", "size_step_cm"),
        [
            (("42", "25", "2"), {"leg_foot_ratio": "1.680", "verdict": "proportion_standard"}),
            (("20", "25", "2"), {"leg_foot_ratio": "0.800", "verdict": "proportion_short_leg"}),
        ],
    )
    + calc_table(
        "hosiery-welt-grip",
        ("elastic_power_cn", "required_cn"),
        [
            (("180", "150"), {"margin_cn": "30.0", "verdict": "welt_holds"}),
            (("120", "150"), {"margin_cn": "-30.0", "verdict": "welt_slips"}),
        ],
    )
    + calc_table(
        "hosiery-toe-seam",
        ("toe_seam_mm", "thickness_limit_mm"),
        [
            (("1.2", "1.5"), {"margin_mm": "0.30", "verdict": "toe_flat"}),
            (("2", "1.5"), {"margin_mm": "-0.50", "verdict": "toe_ridge"}),
        ],
    )
    + calc_table(
        "hosiery-boarding-length",
        ("boarded_length_cm", "spec_length_cm", "tolerance_cm"),
        [
            (("42.5", "42", "1"), {"deviation_cm": "0.5", "verdict": "boarding_held"}),
            (("44", "42", "1"), {"deviation_cm": "2.0", "verdict": "boarding_off"}),
        ],
    )
    + calc_table(
        "hosiery-dye-liquor",
        ("pairs", "dye_liquor_litres_per_pair"),
        [
            (("5000", "0.4"), {"total_litres": "2000.0", "verdict": "dye_bulk"}),
            (("1000", "0.4"), {"total_litres": "400.0", "verdict": "dye_standard"}),
        ],
    )
    + calc_table(
        "hosiery-defect-rate",
        ("defects", "inspected_pairs", "limit_bp"),
        [
            (("15", "1000", "200"), {"defect_rate_bp": 150, "verdict": "hosiery_held"}),
            (("30", "1000", "200"), {"defect_rate_bp": 300, "verdict": "hosiery_rejected"}),
        ],
    )
)


@calc_cases(HOSIERY_CASES, group="production")
def test_hosiery_exact_outcomes() -> None:
    """Hosiery case table above carries the exact assertions."""


SLEEPWEAR_CASES = (
    calc_table(
        "sleepwear-warmth-weight",
        ("fabric_gsm", "tog_rating"),
        [
            (("180", "2.2"), {"tog_per_100gsm": "1.22", "verdict": "sleep_warm"}),
            (("140", "1.2"), {"tog_per_100gsm": "0.86", "verdict": "sleep_light"}),
        ],
    )
    + calc_table(
        "sleepwear-waistband-pressure",
        ("waistband_pressure_cn", "limit_cn"),
        [
            (("120", "150"), {"margin_cn": "30.0", "verdict": "waistband_comfortable"}),
            (("180", "150"), {"margin_cn": "-30.0", "verdict": "waistband_tight"}),
        ],
    )
    + calc_table(
        "sleepwear-button-spacing",
        ("button_spacing_cm", "placket_length_cm"),
        [
            (("9", "63"), {"buttons": 8, "verdict": "buttons_standard"}),
            (("7", "63"), {"buttons": 10, "verdict": "buttons_dense"}),
        ],
    )
    + calc_table(
        "sleepwear-piping-share",
        ("piping_metres", "garment_metres"),
        [
            (("3", "2.5"), {"piping_share_pct": "120.00", "verdict": "piping_trimmed"}),
            (("0", "2.5"), {"piping_share_pct": "0.00", "verdict": "piping_plain"}),
        ],
    )
    + calc_table(
        "sleepwear-cuff-rib",
        ("cuff_rib_cm", "sleeve_length_cm"),
        [
            (("9", "60"), {"rib_share_pct": "15.00", "verdict": "cuff_long"}),
            (("6", "60"), {"rib_share_pct": "10.00", "verdict": "cuff_standard"}),
        ],
    )
    + calc_table(
        "sleepwear-drawcord",
        ("drawcord_length_cm", "waist_cm"),
        [
            (("120", "84"), {"tail_cm": "18.0", "verdict": "cord_tails_long"}),
            (("100", "84"), {"tail_cm": "8.0", "verdict": "cord_tails_short"}),
        ],
    )
    + calc_table(
        "sleepwear-flame-spread",
        ("flame_spread_seconds", "required_seconds"),
        [
            (("14", "10"), {"margin_seconds": 4, "verdict": "flame_held"}),
            (("7", "10"), {"margin_seconds": -3, "verdict": "flame_fast"}),
        ],
    )
    + calc_table(
        "sleepwear-set-completeness",
        ("set_pieces", "garments"),
        [
            (("2", "500"), {"sets": 250, "remainder": 0, "verdict": "set_complete"}),
            (("3", "500"), {"sets": 166, "remainder": 2, "verdict": "set_incomplete"}),
        ],
    )
)


@calc_cases(SLEEPWEAR_CASES, group="production")
def test_sleepwear_exact_outcomes() -> None:
    """Sleepwear case table above carries the exact assertions."""


DANCE_CASES = (
    calc_table(
        "dance-tutu-layers",
        ("tutu_layers", "layer_length_cm"),
        [
            (("10", "35"), {"total_tulle_cm": "350.0", "verdict": "tutu_full"}),
            (("5", "35"), {"total_tulle_cm": "175.0", "verdict": "tutu_light"}),
        ],
    )
    + calc_table(
        "dance-leotard-stretch",
        ("leotard_stretch_bp", "required_bp"),
        [
            (("6000", "5000"), {"margin_bp": 1000, "verdict": "stretch_held"}),
            (("4000", "5000"), {"margin_bp": -1000, "verdict": "stretch_restricts"}),
        ],
    )
    + calc_table(
        "dance-pointe-ribbon",
        ("pointe_ribbon_cm", "ankle_cm", "wraps"),
        [
            (("200", "24", "4"), {"tail_cm": "52.0", "verdict": "ribbon_tails_long"}),
            (("110", "24", "4"), {"tail_cm": "7.0", "verdict": "ribbon_tails_short"}),
        ],
    )
    + calc_table(
        "dance-skirt-sweep",
        ("skirt_sweep_cm", "waist_cm"),
        [
            (("280", "68"), {"sweep_ratio": "4.118", "verdict": "skirt_flared"}),
            (("150", "68"), {"sweep_ratio": "2.206", "verdict": "skirt_straight"}),
        ],
    )
    + calc_table(
        "dance-warmup-weight",
        ("warmup_weight_g", "body_weight_kg"),
        [
            (("600", "55"), {"share_pct": "1.09", "verdict": "warmup_light"}),
            (("1500", "55"), {"share_pct": "2.73", "verdict": "warmup_heavy"}),
        ],
    )
    + calc_table(
        "dance-tights-denier",
        ("tights_denier", "required_denier"),
        [
            (("70", "60"), {"margin_denier": 10, "verdict": "tights_durable"}),
            (("40", "60"), {"margin_denier": -20, "verdict": "tights_fragile"}),
        ],
    )
    + calc_table(
        "dance-quick-change",
        ("costume_change_seconds", "allowed_seconds"),
        [
            (("45", "60"), {"margin_seconds": 15, "verdict": "change_made"}),
            (("75", "60"), {"margin_seconds": -15, "verdict": "change_missed"}),
        ],
    )
    + calc_table(
        "dance-seam-strain",
        ("seam_strain_bp", "limit_bp"),
        [
            (("3000", "4000"), {"margin_bp": 1000, "verdict": "seam_holds"}),
            (("5000", "4000"), {"margin_bp": -1000, "verdict": "seam_strains"}),
        ],
    )
)


@calc_cases(DANCE_CASES, group="production")
def test_dance_exact_outcomes() -> None:
    """Dance case table above carries the exact assertions."""
