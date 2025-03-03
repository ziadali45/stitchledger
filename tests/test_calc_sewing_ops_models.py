"""Exact outcomes for sewing-operation calculators.

Hand-derived: 5 stitches/cm over 40 cm is 200 stitches at 2.00 mm;
grin index 300/100*0.8/1 = 2.40; bobbin 90 m at 3.15 m a garment
runs 28 garments; heat index 5000*4/(80*100) = 2.50.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

SEWING_OPS_CASES = [
    (
        "stitch-length-strength",
        {"stitches_per_cm": "5", "thread_strength_n": "12", "seam_length_cm": "40"},
        {"stitches_in_seam": 200, "thread_load_capacity_n": "60.00", "stitch_length_mm": "2.00"},
    ),
    (
        "stitch-length-strength",
        {"stitches_per_cm": "7", "thread_strength_n": "10", "seam_length_cm": "30"},
        {"stitches_in_seam": 210, "verdict": "dense_stitch"},
    ),
    (
        "seam-grin-risk",
        {"seam_allowance_cm": "1", "fabric_weight_gsm": "300", "tension_bp": "8000"},
        {"grin_index": "2.4000", "allowance_mm": "10.00", "verdict": "grin_risk"},
    ),
    (
        "seam-grin-risk",
        {"seam_allowance_cm": "1.5", "fabric_weight_gsm": "150", "tension_bp": "5000"},
        {"grin_index": "0.5000", "verdict": "seam_closed"},
    ),
    (
        "bobbin-capacity-plan",
        {"bobbin_thread_m": "90", "seam_length_m": "3", "garments": "500"},
        {"garments_per_bobbin": 28, "bobbins_for_order": 18, "thread_per_garment_m": "3.15"},
    ),
    (
        "bobbin-capacity-plan",
        {"bobbin_thread_m": "30", "seam_length_m": "4", "garments": "100", "waste_bp": "0"},
        {"garments_per_bobbin": 7, "verdict": "frequent_changes"},
    ),
    (
        "needle-heat-risk",
        {"speed_spm": "5000", "fabric_layers": "4", "needle_size_nm": "80"},
        {"heat_index": "2.5000", "stitches_per_second": "83.33", "verdict": "cool_running"},
    ),
    (
        "needle-heat-risk",
        {"speed_spm": "7000", "fabric_layers": "12", "needle_size_nm": "65"},
        {"heat_index": "12.9231", "verdict": "melt_risk"},
    ),
    (
        "thread-tension-balance",
        {"needle_tension_cn": "120", "bobbin_tension_cn": "60"},
        {"tension_ratio": "2.0000", "total_tension_cn": "180.00", "verdict": "balanced_lock"},
    ),
    (
        "thread-tension-balance",
        {"needle_tension_cn": "180", "bobbin_tension_cn": "60"},
        {"tension_ratio": "3.0000", "verdict": "needle_tight"},
    ),
    (
        "presser-foot-pressure",
        {"spring_force_n": "30", "foot_area_cm2": "6", "fabric_layers": "2"},
        {"foot_pressure_n_cm2": "5.0000", "pressure_per_layer": "2.5000", "verdict": "feeding"},
    ),
    (
        "presser-foot-pressure",
        {"spring_force_n": "6", "foot_area_cm2": "6", "fabric_layers": "2"},
        {"foot_pressure_n_cm2": "1.0000", "verdict": "ply_creep"},
    ),
    (
        "seam-pucker-index",
        {"stitches_per_cm": "6", "thread_tension_cn": "150", "fabric_gsm": "100"},
        {"pucker_index": "9.0000", "verdict": "pucker_risk"},
    ),
    (
        "seam-pucker-index",
        {"stitches_per_cm": "4", "thread_tension_cn": "80", "fabric_gsm": "250"},
        {"pucker_index": "1.2800", "verdict": "flat_seam"},
    ),
    (
        "bartack-density-strength",
        {"bartack_stitches": "42", "thread_strength_n": "12", "bartack_length_mm": "10"},
        {"holding_strength_n": "352.80", "stitches_per_mm": "4.20", "verdict": "anchor_strong"},
    ),
    (
        "snap-pull-margin",
        {"snap_pull_n": "90", "required_pull_n": "70", "snaps": "5"},
        {"pull_margin_n": "20.00", "margin_pct": "28.57", "garment_pull_total_n": "450.00"},
    ),
    (
        "snap-pull-margin",
        {"snap_pull_n": "60", "required_pull_n": "70", "snaps": "5"},
        {"pull_margin_n": "-10.00", "verdict": "snap_weak"},
    ),
    (
        "eyelet-spacing-load",
        {"eyelet_spacing_cm": "2.5", "load_per_eyelet_n": "40", "eyelets": "9"},
        {"total_load_n": "360.00", "edge_length_cm": "20.00", "load_per_cm_n": "16.00"},
    ),
    (
        "eyelet-spacing-load",
        {"eyelet_spacing_cm": "1.5", "load_per_eyelet_n": "40", "eyelets": "9"},
        {"load_per_cm_n": "26.67", "verdict": "tear_out_risk"},
    ),
]

SEWING_OPS_REFUSALS = [
    ("bobbin-capacity-plan", {"bobbin_thread_m": "2", "seam_length_m": "3", "garments": "10"})
]


@calc_cases(SEWING_OPS_CASES, group="production")
def test_sewing_ops_exact_outcomes() -> None:
    """Sewing-operation case table above carries the exact assertions."""


@calc_refusals(SEWING_OPS_REFUSALS)
def test_sewing_ops_refusals() -> None:
    """Sewing-operation refusal table above carries the typed codes."""
