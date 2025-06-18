"""Exact outcomes for compliance-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal, calc_cases, calc_table

from stitchledger.engine import run_calc


def test_needle_control_missing_fragment_fails() -> None:
    needle_case = {
        "issued": "120",
        "intact_returned": "112",
        "broken_complete": "7",
        "broken_missing_fragment": "1",
    }
    needle_outcome = run_calc("needle-control-reconciliation", needle_case)
    assert needle_outcome["accounted"] == 120
    assert needle_outcome["unaccounted"] == 0
    assert needle_outcome["missing_fragments"] == 1
    assert str(needle_outcome["reconciled_pct"]) == "100.00"
    assert needle_outcome["verdict"] == "needle_control_failed"
    clean_case = {**needle_case, "intact_returned": "113", "broken_missing_fragment": "0"}
    clean_outcome = run_calc("needle-control-reconciliation", clean_case)
    assert clean_outcome["verdict"] == "needle_control_passed"
    over_case = {**needle_case, "intact_returned": "120"}
    assert_calc_refusal("needle-control-reconciliation", over_case)


def test_metal_detector_weakest_channel_named() -> None:
    detector_case = {
        "ferrous_mm": "1.2",
        "ferrous_limit_mm": "1.5",
        "nonferrous_mm": "1.8",
        "nonferrous_limit_mm": "2.0",
        "stainless_mm": "2.6",
        "stainless_limit_mm": "2.5",
    }
    detector_outcome = run_calc("metal-detector-sensitivity", detector_case)
    assert str(detector_outcome["ferrous_margin_mm"]) == "0.30"
    assert str(detector_outcome["nonferrous_margin_mm"]) == "0.20"
    assert str(detector_outcome["stainless_margin_mm"]) == "-0.10"
    assert detector_outcome["weakest_channel"] == "stainless"
    assert detector_outcome["verdict"] == "detector_failed"
    passing_case = {**detector_case, "stainless_mm": "2.4"}
    passing_outcome = run_calc("metal-detector-sensitivity", passing_case)
    assert passing_outcome["verdict"] == "detector_passed"
    assert passing_outcome["weakest_channel"] == "stainless"


def test_wastewater_discharge_load_and_breach() -> None:
    effluent_case = {
        "flow_m3_per_day": "800",
        "cod_mg_per_litre": "250",
        "bod_mg_per_litre": "80",
        "tss_mg_per_litre": "60",
        "cod_limit_mg_per_litre": "200",
        "bod_limit_mg_per_litre": "100",
        "tss_limit_mg_per_litre": "100",
    }
    effluent_outcome = run_calc("wastewater-discharge-load", effluent_case)
    assert str(effluent_outcome["cod_kg_per_day"]) == "200.0000"
    assert str(effluent_outcome["bod_kg_per_day"]) == "64.0000"
    assert str(effluent_outcome["tss_kg_per_day"]) == "48.0000"
    assert str(effluent_outcome["total_load_kg_per_day"]) == "312.0000"
    assert effluent_outcome["exceedances"] == "cod"
    assert effluent_outcome["verdict"] == "discharge_breach"
    compliant_case = {**effluent_case, "cod_mg_per_litre": "180"}
    compliant_outcome = run_calc("wastewater-discharge-load", compliant_case)
    assert compliant_outcome["verdict"] == "discharge_compliant"
    assert compliant_outcome["exceedances"] == ""


def test_noise_exposure_dose_exchange_rate() -> None:
    noise_case = {"levels_dba": "95,85", "hours": "4,4"}
    noise_outcome = run_calc("noise-exposure-dose", noise_case)
    # 95 dBA allows 4 hours (100% dose); 85 dBA allows 16 (25%).
    assert str(noise_outcome["total_hours"]) == "8.00"
    assert str(noise_outcome["dose_pct"]) == "125.00"
    assert str(noise_outcome["twa_dba"]) == "91.61"
    assert str(noise_outcome["loudest_dba"]) == "95.00"
    assert noise_outcome["verdict"] == "noise_over_limit"
    quiet_outcome = run_calc("noise-exposure-dose", {"levels_dba": "85", "hours": "8"})
    assert str(quiet_outcome["dose_pct"]) == "50.00"
    assert quiet_outcome["verdict"] == "noise_within_limit"
    assert_calc_refusal("noise-exposure-dose", {"levels_dba": "90,90", "hours": "20,20"})


def test_heat_stress_wbgt_workload_limit() -> None:
    heat_case = {
        "natural_wet_bulb_c": "26",
        "globe_c": "34",
        "dry_bulb_c": "33",
        "metabolic_watts": "250",
    }
    heat_outcome = run_calc("heat-stress-wbgt", heat_case)
    assert str(heat_outcome["wbgt_c"]) == "28.40"
    assert heat_outcome["workload"] == "moderate"
    assert str(heat_outcome["limit_c"]) == "28.00"
    assert str(heat_outcome["margin_c"]) == "-0.40"
    assert heat_outcome["verdict"] == "heat_stress_risk"
    light_outcome = run_calc("heat-stress-wbgt", {**heat_case, "metabolic_watts": "150"})
    assert light_outcome["workload"] == "light"
    assert light_outcome["verdict"] == "heat_within_limit"
    solar_outcome = run_calc("heat-stress-wbgt", {**heat_case, "solar": "1"})
    assert str(solar_outcome["wbgt_c"]) == "28.30"
    assert_calc_refusal("heat-stress-wbgt", {**heat_case, "solar": "2"})


def test_ergonomic_lift_index_geometry_factors() -> None:
    lift_case = {
        "load_kg": "18",
        "horizontal_cm": "40",
        "vertical_cm": "60",
        "travel_cm": "50",
        "asymmetry_deg": "30",
        "frequency_multiplier": "0.85",
        "coupling_multiplier": "0.95",
    }
    lift_outcome = run_calc("ergonomic-lift-index", lift_case)
    assert str(lift_outcome["horizontal_factor"]) == "0.6250"
    assert str(lift_outcome["vertical_factor"]) == "0.9550"
    assert str(lift_outcome["distance_factor"]) == "0.9100"
    assert str(lift_outcome["asymmetry_factor"]) == "0.9040"
    assert str(lift_outcome["recommended_limit_kg"]) == "9.1193"
    assert str(lift_outcome["lift_index"]) == "1.9738"
    assert lift_outcome["verdict"] == "lift_unsafe"
    light_outcome = run_calc("ergonomic-lift-index", {**lift_case, "load_kg": "8"})
    assert light_outcome["verdict"] == "lift_acceptable"
    assert_calc_refusal("ergonomic-lift-index", {**lift_case, "frequency_multiplier": "1.2"})


def test_fire_exit_capacity_width_and_travel() -> None:
    egress_case = {"occupants": "400", "exit_widths_m": "1.2,1.0,0.9", "travel_distance_m": "38"}
    egress_outcome = run_calc("fire-exit-capacity", egress_case)
    assert egress_outcome["exits"] == 3
    assert str(egress_outcome["required_width_m"]) == "2.0000"
    assert str(egress_outcome["provided_width_m"]) == "3.1000"
    assert str(egress_outcome["width_margin_m"]) == "1.1000"
    assert str(egress_outcome["widest_exit_share_pct"]) == "38.71"
    assert egress_outcome["verdict"] == "egress_adequate"
    single_outcome = run_calc("fire-exit-capacity", {**egress_case, "exit_widths_m": "2.5,0.5"})
    assert single_outcome["verdict"] == "egress_inadequate"
    far_outcome = run_calc("fire-exit-capacity", {**egress_case, "travel_distance_m": "60"})
    assert far_outcome["verdict"] == "egress_inadequate"


def test_chemical_storage_risk_bund_sizing() -> None:
    storage_case = {
        "quantities_kg": "500,200,50",
        "hazard_weights": "2,5,10",
        "largest_container_litres": "205",
        "bund_capacity_litres": "200",
    }
    storage_outcome = run_calc("chemical-storage-risk", storage_case)
    assert storage_outcome["chemicals"] == 3
    assert str(storage_outcome["total_quantity_kg"]) == "750.00"
    assert str(storage_outcome["hazard_weighted_score"]) == "2500.00"
    assert str(storage_outcome["required_bund_litres"]) == "225.50"
    assert str(storage_outcome["bund_margin_litres"]) == "-25.50"
    assert storage_outcome["verdict"] == "bund_undersized"
    contained_outcome = run_calc(
        "chemical-storage-risk", {**storage_case, "bund_capacity_litres": "230"}
    )
    assert contained_outcome["verdict"] == "storage_contained"
    mismatch_case = {**storage_case, "hazard_weights": "2,5"}
    assert_calc_refusal("chemical-storage-risk", mismatch_case, "length_mismatch")


CHILD_CASES = (
    calc_table(
        "child-cord-length",
        ("cord_length_cm", "age_years", "limit_cm"),
        [
            (("7.5", "5", "7.5"), {"margin_cm": "0.0", "verdict": "cord_held"}),
            (("12", "5", "7.5"), {"margin_cm": "-4.5", "verdict": "cord_too_long"}),
        ],
    )
    + calc_table(
        "small-parts-assessment",
        ("part_diameter_mm", "cylinder_diameter_mm", "part_length_mm"),
        [
            (("35", "31.7", "40"), {"diameter_margin_mm": "3.30", "verdict": "part_safe"}),
            (("20", "31.7", "40"), {"diameter_margin_mm": "-11.70", "verdict": "part_choke_risk"}),
        ],
    )
    + calc_table(
        "child-button-pull",
        ("pull_force_n", "required_force_n", "hold_seconds"),
        [
            (("90", "70", "10"), {"margin_n": "20.0", "verdict": "button_held"}),
            (("90", "70", "5"), {"verdict": "button_weak"}),
        ],
    )
    + calc_table(
        "lead-content-assessment",
        ("lead_ppm", "limit_ppm", "sample_mass_g"),
        [
            (("60", "90", "2"), {"lead_micrograms": "120.0", "verdict": "lead_held"}),
            (("120", "90", "2"), {"margin_ppm": "-30.0", "verdict": "lead_over"}),
        ],
    )
    + calc_table(
        "phthalate-content",
        ("phthalate_bp", "limit_bp"),
        [
            (("500", "1000"), {"content_pct": "5.00", "verdict": "phthalate_held"}),
            (("1500", "1000"), {"margin_bp": -500, "verdict": "phthalate_over"}),
        ],
    )
    + calc_table(
        "child-sleepwear-flame",
        ("flame_spread_seconds", "specimen_length_cm", "required_seconds"),
        [
            (("12", "25", "10"), {"spread_cm_per_second": "2.08", "verdict": "sleepwear_held"}),
            (("6", "25", "10"), {"margin_seconds": -4, "verdict": "sleepwear_burns_fast"}),
        ],
    )
    + calc_table(
        "drawstring-toggle-fit",
        ("toggle_diameter_mm", "cord_diameter_mm"),
        [
            (("6", "5"), {"bore_ratio": "1.200", "verdict": "toggle_grips"}),
            (("10", "5"), {"bore_ratio": "2.000", "verdict": "toggle_slips"}),
        ],
    )
    + calc_table(
        "child-seam-strength",
        ("seam_force_n", "required_force_n", "stitches_per_cm"),
        [
            (("120", "100", "5"), {"force_per_stitch_n": "24.00", "verdict": "seam_held"}),
            (("80", "100", "5"), {"margin_n": "-20.0", "verdict": "seam_weak"}),
        ],
    )
)


@calc_cases(CHILD_CASES, group="quality")
def test_childrenswear_exact_outcomes() -> None:
    """Childrenswear case table above carries the exact assertions."""


CLEANROOM_CASES = (
    calc_table(
        "cleanroom-particle-count",
        ("particles", "limit", "particle_size_um"),
        [
            (("3000", "3520", "0.5"), {"margin": 520, "verdict": "class_held"}),
            (("5000", "3520", "0.5"), {"margin": -1480, "verdict": "class_breached"}),
        ],
    )
    + calc_table(
        "cleanroom-lint-shedding",
        ("lint_particles", "limit"),
        [
            (("800", "1000"), {"share_of_limit_pct": "80.00", "verdict": "lint_held"}),
            (("1500", "1000"), {"margin": -500, "verdict": "lint_sheds"}),
        ],
    )
    + calc_table(
        "cleanroom-garment-life",
        ("wash_cycles", "rated_cycles"),
        [
            (("40", "50"), {"life_used_pct": "80.00", "verdict": "garment_in_life"}),
            (("60", "50"), {"cycles_remaining": -10, "verdict": "garment_expired"}),
        ],
    )
    + calc_table(
        "cleanroom-sterilisation",
        ("sterilisation_cycles", "required_cycles"),
        [
            (("30", "25"), {"margin": 5, "verdict": "sterile_held"}),
            (("20", "25"), {"margin": -5, "verdict": "sterile_short"}),
        ],
    )
    + calc_table(
        "cleanroom-hood-coverage",
        ("hood_coverage_bp", "required_bp"),
        [
            (("9800", "9500"), {"margin_bp": 300, "verdict": "coverage_held"}),
            (("9000", "9500"), {"margin_bp": -500, "verdict": "coverage_gap"}),
        ],
    )
    + calc_table(
        "cleanroom-seam-sealing",
        ("seam_tape_share_bp", "required_bp"),
        [
            (("10000", "9000"), {"share_pct": "100.00", "verdict": "seams_sealed"}),
            (("7000", "9000"), {"margin_bp": -2000, "verdict": "seams_open"}),
        ],
    )
    + calc_table(
        "cleanroom-gowning-time",
        ("gowning_minutes", "allowed_minutes"),
        [
            (("12", "15"), {"margin_minutes": 3, "verdict": "gowning_on_time"}),
            (("20", "15"), {"margin_minutes": -5, "verdict": "gowning_slow"}),
        ],
    )
    + calc_table(
        "cleanroom-bioburden",
        ("bioburden_cfu", "limit_cfu"),
        [
            (("40", "100"), {"margin_cfu": 60, "verdict": "bioburden_held"}),
            (("150", "100"), {"margin_cfu": -50, "verdict": "bioburden_over"}),
        ],
    )
)


@calc_cases(CLEANROOM_CASES, group="quality")
def test_cleanroom_exact_outcomes() -> None:
    """Cleanroom case table above carries the exact assertions."""
