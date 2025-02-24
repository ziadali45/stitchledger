"""Exact outcomes for textile construction calculators.

Expected values are derived from the stated constants by hand:
tex = 590.54/Ne, GSM factor 23.25 x density/count with crimp,
Peirce cover K = K1 + K2 - K1*K2/28, picks per metre = ppi x
39.3701. A change to any constant must change these pins openly.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

TEXTILE_CASES = [
    (
        "yarn-count-convert",
        {"ne": "30"},
        {"tex": "19.68", "denier": "177.16", "dtex": "196.85", "nm": "50.80", "verdict": "medium"},
    ),
    (
        "yarn-count-convert",
        {"ne": "60"},
        {"tex": "9.84", "denier": "88.58", "nm": "101.60", "verdict": "fine"},
    ),
    ("yarn-count-convert", {"ne": "10"}, {"tex": "59.05", "verdict": "coarse"}),
    (
        "fabric-gsm-construction",
        {"epi": "100", "ppi": "80", "warp_ne": "30", "weft_ne": "30"},
        {
            "gsm": "146.48",
            "warp_gsm": "81.38",
            "weft_gsm": "65.10",
            "warp_share_pct": "55.56",
            "verdict": "medium",
        },
    ),
    (
        "fabric-gsm-construction",
        {"epi": "60", "ppi": "50", "warp_ne": "40", "weft_ne": "40", "crimp_bp": "0"},
        {"gsm": "63.94", "verdict": "light"},
    ),
    (
        "cover-factor",
        {"epi": "100", "ppi": "80", "warp_ne": "30", "weft_ne": "30"},
        {
            "warp_cover": "18.26",
            "weft_cover": "14.61",
            "cover_factor": "23.34",
            "cover_pct": "83.36",
            "verdict": "balanced",
        },
    ),
    (
        "cover-factor",
        {"epi": "50", "ppi": "40", "warp_ne": "30", "weft_ne": "30"},
        {"cover_factor": "14.05", "verdict": "open"},
    ),
    (
        "twist-multiplier",
        {"tpi": "20", "ne": "30"},
        {
            "twist_multiplier": "3.651",
            "turns_per_metre": "787.4",
            "helix_turns_per_cm": "7.874",
            "verdict": "standard",
        },
    ),
    (
        "twist-multiplier",
        {"tpi": "12", "ne": "30"},
        {"twist_multiplier": "2.191", "verdict": "soft"},
    ),
    (
        "yarn-diameter",
        {"ne": "30"},
        {"tex": "19.68", "area_mm2": "0.0216", "diameter_mm": "0.166", "diameter_inch": "0.0065"},
    ),
    ("yarn-diameter", {"ne": "30", "packing_bp": "4000"}, {"diameter_mm": "0.203"}),
    (
        "warp-length-required",
        {"fabric_length_m": "1000", "crimp_bp": "800"},
        {
            "crimped_length_m": "1080.00",
            "beam_length_m": "1101.60",
            "extra_m": "101.60",
            "extra_pct": "10.16",
        },
    ),
    (
        "weft-consumption",
        {"ppi": "80", "width_cm": "150", "length_m": "1000", "weft_ne": "30"},
        {
            "picks_total": 3149608,
            "weft_km": "4724.412",
            "weft_kg": "92.998",
            "weft_kg_per_m": "0.0930",
        },
    ),
    (
        "fabric-roll-weight",
        {"length_m": "100", "width_cm": "150", "gsm": "180"},
        {
            "roll_weight_kg": "27.000",
            "kg_per_metre": "0.2700",
            "metres_per_kg": "3.70",
            "area_m2": "150.00",
            "verdict": "medium",
        },
    ),
    (
        "seam-allowance-consumption",
        {"net_width_cm": "40", "allowance_cm": "1", "pieces": "1000", "length_m": "0.7"},
        {
            "gross_width_cm": "42.00",
            "net_area_m2": "280.00",
            "extra_area_m2": "14.00",
            "extra_pct": "5.00",
        },
    ),
    (
        "stripe-repeat-waste",
        {"repeat_cm": "8", "garment_length_cm": "70", "garments": "1000"},
        {
            "repeats_per_garment": 9,
            "cut_length_cm": "72.00",
            "waste_per_garment_cm": "2.00",
            "waste_pct": "2.78",
            "run_waste_m": "20.00",
            "verdict": "minor",
        },
    ),
    (
        "stripe-repeat-waste",
        {"repeat_cm": "10", "garment_length_cm": "70", "garments": "500"},
        {"repeats_per_garment": 7, "waste_per_garment_cm": "0.00", "verdict": "matched"},
    ),
    (
        "stripe-repeat-waste",
        {"repeat_cm": "16", "garment_length_cm": "70", "garments": "100"},
        {"repeats_per_garment": 5, "waste_pct": "12.50", "verdict": "costly"},
    ),
    (
        "fabric-thickness",
        {"gsm": "180"},
        {"solid_thickness_mm": "0.120", "thickness_mm": "0.400", "bulk_cm3_per_g": "2.222"},
    ),
    (
        "yarn-breaking-force",
        {"ne": "30", "tenacity_cn_per_tex": "15"},
        {
            "tex": "19.68",
            "breaking_force_cn": "295.3",
            "breaking_force_kgf": "0.301",
            "verdict": "standard",
        },
    ),
    (
        "yarn-breaking-force",
        {"ne": "20", "tenacity_cn_per_tex": "10"},
        {"breaking_force_cn": "295.3", "verdict": "weak"},
    ),
    (
        "loom-production",
        {"rpm": "600", "ppi": "80", "efficiency_bp": "9000"},
        {
            "picks_per_hour": 32400,
            "theoretical_m_per_hour": "11.43",
            "metres_per_hour": "10.29",
            "metres_per_shift": "82.30",
            "efficiency_loss_m": "9.14",
        },
    ),
    (
        "knitting-production",
        {"feeders": "96", "rpm": "25", "courses_per_cm": "20", "efficiency_bp": "8500"},
        {
            "courses_per_hour": 122400,
            "metres_per_hour": "61.20",
            "metres_per_shift": "489.60",
            "kg_per_shift": "158.6",
        },
    ),
]


@calc_cases(TEXTILE_CASES, group="production")
def test_textile_calculator_exact_outcomes() -> None:
    """Case table above carries the assertions."""


TEXTILE_REFUSALS = [
    ("yarn-count-convert", {"ne": "0"}),
    ("fabric-gsm-construction", {"epi": "0", "ppi": "80", "warp_ne": "30", "weft_ne": "30"}),
    ("cover-factor", {"epi": "100", "ppi": "80", "warp_ne": "0", "weft_ne": "30"}),
    ("yarn-diameter", {"ne": "30", "packing_bp": "0"}),
    ("fabric-thickness", {"gsm": "180", "porosity_bp": "10000"}),
    ("loom-production", {"rpm": "600", "ppi": "80", "efficiency_bp": "0"}),
    (
        "knitting-production",
        {"feeders": "0", "rpm": "25", "courses_per_cm": "20", "efficiency_bp": "8500"},
    ),
    ("stripe-repeat-waste", {"repeat_cm": "0", "garment_length_cm": "70", "garments": "10"}),
]


@calc_refusals(TEXTILE_REFUSALS)
def test_textile_calculator_refusals() -> None:
    """Refusal table above carries the assertions."""
