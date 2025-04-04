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
]

LAB_REFUSALS = [
    ("ph-extract-margin", {"extract_ph": "6.5", "min_ph": "7.5", "max_ph": "4.0"}),
    ("formaldehyde-limit-margin", {"measured_mg_kg": "0", "limit_mg_kg": "75"}),
]


@calc_cases(LAB_CASES, "quality")
def test_lab_testing_cases() -> None:
    pass


@calc_refusals(LAB_REFUSALS)
def test_lab_testing_refusals() -> None:
    pass
