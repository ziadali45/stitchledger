"""Lab-testing calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

LAB_CASES = [
    (
        "formaldehyde-limit-margin",
        {"measured_mg_kg": "40", "limit_mg_kg": "75"},
        {"margin_mg_kg": "35.00", "used_pct_of_limit": "53.33", "verdict": "formaldehyde_held"},
    ),
    (
        "azo-dye-limit-margin",
        {"measured_mg_kg": "35", "limit_mg_kg": "30", "components": "4"},
        {"margin_mg_kg": "-5.00", "verdict": "azo_over"},
    ),
    (
        "nickel-release-margin",
        {"release_ug_cm2_week": "0.3", "limit_ug_cm2_week": "0.5"},
        {"margin_ug_cm2_week": "0.2000", "verdict": "nickel_held"},
    ),
    (
        "ph-extract-margin",
        {"extract_ph": "6.5", "min_ph": "4.0", "max_ph": "7.5"},
        {"margin_ph": "1.00", "verdict": "ph_held"},
    ),
    (
        "dimensional-change-warp",
        {"before_cm": "50", "after_cm": "48", "tolerance_bp": "300"},
        {"change_pct": "-4.00", "verdict": "shrinkage_over"},
    ),
    (
        "spirality-twist-percent",
        {"twist_cm": "2", "garment_length_cm": "100", "tolerance_bp": "300"},
        {"twist_pct": "2.00", "verdict": "spirality_held"},
    ),
    (
        "seam-strength-margin",
        {"measured_n": "180", "min_n": "150"},
        {"margin_n": "30.00", "margin_pct_of_min": "20.00", "verdict": "seam_held"},
    ),
    (
        "abrasion-cycle-margin",
        {"cycles": "18000", "min_cycles": "20000"},
        {"margin_cycles": -2000, "verdict": "abrasion_weak"},
    ),
    (
        "pilling-grade-margin",
        {"grade": "4", "min_grade": "3.5"},
        {"margin_grade": "0.50", "verdict": "pilling_held"},
    ),
    (
        "water-repellency-margin",
        {"measured_mm": "1200", "min_mm": "1000"},
        {"margin_mm": "200.00", "verdict": "repellency_held"},
    ),
    (
        "elastic-recovery-check",
        {"stretched_cm": "60", "original_cm": "50", "recovery_bp": "9000"},
        {"extension_pct": "20.00", "max_residual_cm": "1.00"},
    ),
    (
        "lab-first-pass-rate",
        {"tests": "200", "passed": "176", "retests": "24"},
        {"first_pass_pct": "88.00", "verdict": "lab_pass_low"},
    ),
]

LAB_REFUSALS = [
    ("ph-extract-margin", {"extract_ph": "6.5", "min_ph": "7.5", "max_ph": "4.0"}),
    ("formaldehyde-limit-margin", {"measured_mg_kg": "0", "limit_mg_kg": "75"}),
    ("lab-first-pass-rate", {"tests": "10", "passed": "12", "retests": "2"}),
]


@calc_cases(LAB_CASES, "quality")
def test_lab_testing_cases() -> None:
    pass


@calc_refusals(LAB_REFUSALS)
def test_lab_testing_refusals() -> None:
    pass
