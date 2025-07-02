"""Exact outcomes for cloth-finishing calculators.

Hand-derived: 8% shrinkage reduced 75% leaves 2.00% (200 bp);
50 kN over 1.6 m is 31.25 kN/m; pile 2 mm at 500 fibres/cm2 is
10.00 gsm; a 50 h blade at 600 m/h runs 30,000 m.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

CLOTH_FINISHING_CASES = [
    (
        "sanforize-residual-shrinkage",
        {"initial_shrinkage_bp": "800", "sanforize_reduction_bp": "7500"},
        {"residual_shrinkage_bp": "200", "residual_shrinkage_pct": "2.00"},
    ),
    (
        "sanforize-residual-shrinkage",
        {"initial_shrinkage_bp": "1000", "sanforize_reduction_bp": "5000"},
        {"residual_shrinkage_pct": "5.00", "verdict": "shrinkage_claim_risk"},
    ),
    (
        "calender-pressure-gloss",
        {"nip_force_kn": "50", "roll_width_m": "1.6", "gloss_target_gu": "70"},
        {"nip_pressure_kn_per_m": "31.25", "verdict": "high_gloss"},
    ),
    (
        "raising-pile-density",
        {"pile_height_mm": "2", "fibres_per_cm2": "500", "fabric_gsm": "200"},
        {"pile_gsm": "10.00", "pile_share_pct": "5.00", "total_gsm": "210.00"},
    ),
    (
        "raising-pile-density",
        {"pile_height_mm": "6", "fibres_per_cm2": "1000", "fabric_gsm": "200"},
        {"pile_gsm": "60.00", "verdict": "fleece_pile"},
    ),
    (
        "shearing-blade-life",
        {"blade_hours": "50", "cloth_metres_per_hour": "600", "regrind_cost_cents": "30.00"},
        {"metres_per_blade": "30000", "regrind_cents_per_1000m": 100},
    ),
    (
        "singeing-gas-use",
        {
            "cloth_kg": "1000",
            "gas_mj_per_kg": "2.5",
            "fabric_width_m": "1.6",
            "speed_m_per_minute": "80",
        },
        {"total_gas_mj": "2500.00", "verdict": "gas_lean"},
    ),
    (
        "mercerize-caustic-recovery",
        {"caustic_kg": "200", "recovery_bp": "7500", "cloth_kg": "1000"},
        {"recovered_caustic_kg": "150.00", "net_caustic_kg": "50.00"},
    ),
    (
        "mercerize-caustic-recovery",
        {"caustic_kg": "200", "recovery_bp": "4000", "cloth_kg": "1000"},
        {"net_caustic_per_kg_cloth": "0.1200", "verdict": "caustic_lost"},
    ),
    (
        "compacting-overfeed",
        {"input_length_m": "110", "overfeed_bp": "1000", "target_shrinkage_bp": "800"},
        {"output_length_m": "100.00", "length_packed_m": "10.00", "verdict": "compacted"},
    ),
    (
        "stentering-width-set",
        {"grey_width_cm": "140", "finished_width_cm": "154", "stretch_bp": "1500"},
        {"width_stretch_pct": "10.00", "width_gain_cm": "14.00", "verdict": "width_set"},
    ),
    (
        "stentering-width-set",
        {"grey_width_cm": "140", "finished_width_cm": "168", "stretch_bp": "1500"},
        {"width_stretch_pct": "20.00", "verdict": "over_stretched"},
    ),
    (
        "heat-setting-dwell",
        {"oven_length_m": "30", "speed_m_per_minute": "20", "target_dwell_seconds": "60"},
        {"dwell_seconds": "90.00", "max_speed_for_target": "30.00", "verdict": "heat_set"},
    ),
    (
        "heat-setting-dwell",
        {"oven_length_m": "30", "speed_m_per_minute": "40", "target_dwell_seconds": "60"},
        {"dwell_seconds": "45.00", "verdict": "under_set"},
    ),
    (
        "coating-add-on",
        {"coating_gsm": "30", "fabric_gsm": "150", "solids_bp": "5000"},
        {"wet_paste_gsm": "60.00", "water_to_dry_gsm": "30.00", "coated_gsm": "180.00"},
    ),
    (
        "lamination-bond-strength",
        {"bond_strength_n_per_cm": "12", "required_n_per_cm": "10", "width_cm": "150"},
        {"bond_margin_n_per_cm": "2.00", "margin_pct": "20.00", "verdict": "bond_holds"},
    ),
    (
        "crease-recovery-angle",
        {"recovery_angle_degrees": "144"},
        {"recovery_pct": "80.00", "unrecovered_degrees": "36.00", "verdict": "easy_care"},
    ),
    (
        "crease-recovery-angle",
        {"recovery_angle_degrees": "90"},
        {"recovery_pct": "50.00", "verdict": "creases"},
    ),
    (
        "down-fill-weight",
        {"fill_power": "700", "garment_volume_litres": "60"},
        {"cubic_inches": "3661.4", "fill_grams": "148.3", "verdict": "fill_standard"},
    ),
    (
        "down-fill-weight",
        {"fill_power": "550", "garment_volume_litres": "120"},
        {"fill_grams": "377.5", "verdict": "fill_standard"},
    ),
    (
        "insulation-clo-value",
        {"thickness_mm": "25", "conductivity_w_mk": "0.04"},
        {"thermal_resistance": "0.625", "clo": "4.03", "verdict": "insulation_warm"},
    ),
    (
        "insulation-clo-value",
        {"thickness_mm": "8", "conductivity_w_mk": "0.04"},
        {"clo": "1.29", "verdict": "insulation_light"},
    ),
    (
        "baffle-chamber-fill",
        {"chambers": "20", "fill_grams_total": "300", "tolerance_bp": "500"},
        {"grams_per_chamber": "15.0", "low_grams": "14.2", "high_grams": "15.8"},
    ),
    (
        "baffle-chamber-fill",
        {"chambers": "30", "fill_grams_total": "300", "tolerance_bp": "1000"},
        {"grams_per_chamber": "10.0", "verdict": "chambers_many"},
    ),
    (
        "shell-fabric-weight",
        {"shell_area_m2": "1.8", "shell_gsm": "90", "waste_bp": "1000"},
        {"net_grams": "162.0", "gross_grams": "178.2", "verdict": "shell_light"},
    ),
    (
        "shell-fabric-weight",
        {"shell_area_m2": "2.5", "shell_gsm": "140", "waste_bp": "1000"},
        {"gross_grams": "385.0", "verdict": "shell_heavy"},
    ),
    (
        "seam-tape-requirement",
        {
            "seam_metres_per_garment": "6",
            "garments": "1000",
            "waste_bp": "500",
            "roll_length_m": "50",
        },
        {"gross_metres": "6300.0", "rolls": 126, "verdict": "tape_large_order"},
    ),
    (
        "seam-tape-requirement",
        {"seam_metres_per_garment": "4", "garments": "200", "waste_bp": "0", "roll_length_m": "50"},
        {"rolls": 16, "verdict": "tape_standard"},
    ),
    (
        "waterproof-head-grade",
        {"hydrostatic_head_mm": "15000", "required_head_mm": "10000"},
        {"margin_mm": 5000, "margin_pct": "50.00", "verdict": "waterproof_held"},
    ),
    (
        "waterproof-head-grade",
        {"hydrostatic_head_mm": "8000", "required_head_mm": "10000"},
        {"margin_mm": -2000, "verdict": "waterproof_short"},
    ),
    (
        "breathability-mvtr-grade",
        {"mvtr_g_m2_day": "12000", "required_mvtr": "10000"},
        {"mvtr_ratio": "1.200", "surplus_pct": "20.00", "verdict": "breathable"},
    ),
    (
        "breathability-mvtr-grade",
        {"mvtr_g_m2_day": "6000", "required_mvtr": "10000"},
        {"mvtr_ratio": "0.600", "verdict": "clammy"},
    ),
    (
        "waterproof-zip-cost",
        {"zip_length_cm": "70", "rate_cents_per_cm": "0.04", "garments": "1000"},
        {"cents_per_garment": 280, "order_cost_cents": 280000, "verdict": "zip_standard"},
    ),
    (
        "waterproof-zip-cost",
        {"zip_length_cm": "90", "rate_cents_per_cm": "0.05", "garments": "500"},
        {"cents_per_garment": 450, "verdict": "zip_dear"},
    ),
]

CLOTH_FINISHING_REFUSALS = [
    (
        "calender-pressure-gloss",
        {"nip_force_kn": "0", "roll_width_m": "1.6", "gloss_target_gu": "70"},
    )
]


@calc_cases(CLOTH_FINISHING_CASES, group="production")
def test_cloth_finishing_exact_outcomes() -> None:
    """Cloth-finishing case table above carries the exact assertions."""


@calc_refusals(CLOTH_FINISHING_REFUSALS)
def test_cloth_finishing_refusals() -> None:
    """Cloth-finishing refusal table above carries the typed codes."""


BRIDAL_CASES = (
    calc_table(
        "bridal-train-proportion",
        ("train_length_m", "skirt_length_m"),
        [
            (("2.5", "1.2"), {"train_ratio": "2.083", "verdict": "train_cathedral"}),
            (("0.8", "1.2"), {"train_ratio": "0.667", "verdict": "train_chapel"}),
        ],
    )
    + calc_table(
        "bridal-veil-length",
        ("veil_length_cm", "bride_height_cm"),
        [
            (("300", "170"), {"veil_share_pct": "176.47", "verdict": "veil_floor"}),
            (("110", "170"), {"veil_share_pct": "64.71", "verdict": "veil_fingertip"}),
        ],
    )
    + calc_table(
        "bridal-beading-rate",
        ("beading_hours", "bead_count"),
        [
            (("40", "30000"), {"beads_per_hour": "750.0", "verdict": "beading_dense"}),
            (("40", "12000"), {"beads_per_hour": "300.0", "verdict": "beading_standard"}),
        ],
    )
    + calc_table(
        "bridal-lace-applique",
        ("lace_metres", "applique_count", "motif_length_cm"),
        [
            (("5", "40", "10"), {"needed_metres": "4.00", "verdict": "lace_sufficient"}),
            (("3", "40", "10"), {"margin_metres": "-1.00", "verdict": "lace_short"}),
        ],
    )
    + calc_table(
        "bridal-corsetry-boning",
        ("corsetry_bones", "bone_length_cm"),
        [
            (("16", "30"), {"total_boning_cm": "480.0", "verdict": "corsetry_structured"}),
            (("8", "30"), {"total_boning_cm": "240.0", "verdict": "corsetry_light"}),
        ],
    )
    + calc_table(
        "bridal-bustle-load",
        ("bustle_points", "train_weight_kg"),
        [
            (("5", "2"), {"kg_per_point": "0.400", "verdict": "bustle_secure"}),
            (("3", "2"), {"kg_per_point": "0.667", "verdict": "bustle_strained"}),
        ],
    )
    + calc_table(
        "bridal-fitting-schedule",
        ("fitting_count", "alteration_hours"),
        [
            (("4", "12"), {"hours_per_fitting": "3.00", "verdict": "fittings_intensive"}),
            (("2", "12"), {"hours_per_fitting": "6.00", "verdict": "fittings_standard"}),
        ],
    )
    + calc_table(
        "bridal-satin-weight",
        ("satin_gsm", "required_gsm"),
        [
            (("220", "200"), {"margin_gsm": 20, "verdict": "satin_structured"}),
            (("180", "200"), {"margin_gsm": -20, "verdict": "satin_fluid"}),
        ],
    )
)


@calc_cases(BRIDAL_CASES, group="production")
def test_bridal_exact_outcomes() -> None:
    """Bridal case table above carries the exact assertions."""


TAILORING_CASES = (
    calc_table(
        "tailoring-chest-ease",
        ("chest_cm", "jacket_chest_cm", "ease_cm"),
        [
            (("100", "108", "6"), {"actual_ease_cm": "8.0", "verdict": "chest_ease_held"}),
            (("100", "104", "6"), {"actual_ease_cm": "4.0", "verdict": "chest_tight"}),
        ],
    )
    + calc_table(
        "tailoring-shoulder-line",
        ("shoulder_cm", "jacket_shoulder_cm"),
        [
            (("46", "48"), {"extension_cm": "2.0", "verdict": "shoulder_extended"}),
            (("46", "46"), {"extension_cm": "0.0", "verdict": "shoulder_natural"}),
        ],
    )
    + calc_table(
        "tailoring-cuff-show",
        ("sleeve_length_cm", "shirt_cuff_cm"),
        [
            (("64", "65.5"), {"show_cm": "1.5", "verdict": "cuff_shows"}),
            (("64", "64"), {"show_cm": "0.0", "verdict": "cuff_hidden"}),
        ],
    )
    + calc_table(
        "tailoring-lapel-proportion",
        ("lapel_width_cm", "chest_cm"),
        [
            (("9.5", "100"), {"lapel_share_pct": "9.50", "verdict": "lapel_wide"}),
            (("8", "100"), {"lapel_share_pct": "8.00", "verdict": "lapel_standard"}),
        ],
    )
    + calc_table(
        "tailoring-button-stance",
        ("button_stance_cm", "torso_cm"),
        [
            (("28", "62"), {"stance_share_pct": "45.16", "verdict": "stance_high"}),
            (("34", "62"), {"stance_share_pct": "54.84", "verdict": "stance_low"}),
        ],
    )
    + calc_table(
        "tailoring-trouser-break",
        ("trouser_break_cm", "shoe_height_cm"),
        [
            (("4", "8"), {"break_ratio": "0.500", "verdict": "break_full"}),
            (("2", "8"), {"break_ratio": "0.250", "verdict": "break_no_break"}),
        ],
    )
    + calc_table(
        "tailoring-canvas-structure",
        ("canvas_layers", "chest_cm"),
        [
            (("3", "100"), {"layers": 3, "verdict": "canvas_full"}),
            (("2", "100"), {"layers": 2, "verdict": "canvas_half"}),
        ],
    )
    + calc_table(
        "tailoring-vent-length",
        ("vent_length_cm", "jacket_length_cm"),
        [
            (("20", "74"), {"vent_share_pct": "27.03", "verdict": "vent_long"}),
            (("15", "74"), {"vent_share_pct": "20.27", "verdict": "vent_short"}),
        ],
    )
)


@calc_cases(TAILORING_CASES, group="production")
def test_tailoring_exact_outcomes() -> None:
    """Tailoring case table above carries the exact assertions."""


SKI_CASES = (
    calc_table(
        "ski-insulation-rating",
        ("insulation_gsm", "temperature_c"),
        [
            (("120", "-15"), {"gsm_per_degree": "8.00", "verdict": "ski_warm"}),
            (("60", "-5"), {"gsm_per_degree": "12.00", "verdict": "ski_standard"}),
        ],
    )
    + calc_table(
        "ski-powder-skirt",
        ("powder_skirt_cm", "waist_cm"),
        [
            (("92", "86"), {"ease_cm": "6.0", "verdict": "powder_sealed"}),
            (("82", "86"), {"ease_cm": "-4.0", "verdict": "powder_open"}),
        ],
    )
    + calc_table(
        "ski-pit-zip-ventilation",
        ("pit_zip_cm", "torso_cm"),
        [
            (("35", "62"), {"zip_share_pct": "56.45", "verdict": "vent_ample"}),
            (("20", "62"), {"zip_share_pct": "32.26", "verdict": "vent_limited"}),
        ],
    )
    + calc_table(
        "ski-helmet-hood-fit",
        ("helmet_circumference_cm", "hood_circumference_cm"),
        [
            (("62", "68"), {"clearance_cm": "6.0", "verdict": "hood_fits_helmet"}),
            (("62", "60"), {"clearance_cm": "-2.0", "verdict": "hood_tight"}),
        ],
    )
    + calc_table(
        "ski-boot-gaiter",
        ("gaiter_height_cm", "boot_height_cm"),
        [
            (("22", "20"), {"margin_cm": "2.0", "verdict": "gaiter_seals"}),
            (("16", "20"), {"margin_cm": "-4.0", "verdict": "gaiter_short"}),
        ],
    )
    + calc_table(
        "ski-pass-pocket",
        ("pocket_count", "pass_pocket_cm"),
        [
            (("6", "10"), {"margin_cm": "1.0", "verdict": "pass_ready"}),
            (("4", "8"), {"margin_cm": "-1.0", "verdict": "pass_tight"}),
        ],
    )
    + calc_table(
        "ski-cuff-adjustment",
        ("cuff_adjustment_cm", "wrist_cm"),
        [
            (("8", "24"), {"adjustment_share_pct": "33.33", "verdict": "cuff_adjusts"}),
            (("4", "24"), {"adjustment_share_pct": "16.67", "verdict": "cuff_fixed"}),
        ],
    )
    + calc_table(
        "ski-bib-height",
        ("bib_height_cm", "torso_cm"),
        [
            (("34", "62"), {"bib_share_pct": "54.84", "verdict": "bib_high"}),
            (("26", "62"), {"bib_share_pct": "41.94", "verdict": "bib_low"}),
        ],
    )
)


@calc_cases(SKI_CASES, group="production")
def test_ski_exact_outcomes() -> None:
    """Ski case table above carries the exact assertions."""
