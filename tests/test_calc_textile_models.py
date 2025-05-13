"""Exact outcomes for textile construction calculators.

Expected values are derived from the stated constants by hand:
tex = 590.54/Ne, GSM factor 23.25 x density/count with crimp,
Peirce cover K = K1 + K2 - K1*K2/28, picks per metre = ppi x
39.3701. A change to any constant must change these pins openly.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

TEXTILE_CASES = (
    calc_table(
        "yarn-count-convert",
        ("ne",),
        [
            (
                ("30",),
                {
                    "tex": "19.68",
                    "denier": "177.16",
                    "dtex": "196.85",
                    "nm": "50.80",
                    "verdict": "medium",
                },
            ),
            (("60",), {"tex": "9.84", "denier": "88.58", "nm": "101.60", "verdict": "fine"}),
            (("10",), {"tex": "59.05", "verdict": "coarse"}),
        ],
    )
    + calc_table(
        "fabric-gsm-construction",
        ("epi", "ppi", "warp_ne", "weft_ne", "crimp_bp"),
        [
            (
                ("100", "80", "30", "30", None),
                {
                    "gsm": "146.48",
                    "warp_gsm": "81.38",
                    "weft_gsm": "65.10",
                    "warp_share_pct": "55.56",
                    "verdict": "medium",
                },
            ),
            (("60", "50", "40", "40", "0"), {"gsm": "63.94", "verdict": "light"}),
        ],
    )
    + calc_table(
        "cover-factor",
        ("epi", "ppi", "warp_ne", "weft_ne"),
        [
            (
                ("100", "80", "30", "30"),
                {
                    "warp_cover": "18.26",
                    "weft_cover": "14.61",
                    "cover_factor": "23.34",
                    "cover_pct": "83.36",
                    "verdict": "balanced",
                },
            ),
            (("50", "40", "30", "30"), {"cover_factor": "14.05", "verdict": "open"}),
        ],
    )
    + calc_table(
        "twist-multiplier",
        ("tpi", "ne"),
        [
            (
                ("20", "30"),
                {
                    "twist_multiplier": "3.651",
                    "turns_per_metre": "787.4",
                    "helix_turns_per_cm": "7.874",
                    "verdict": "standard",
                },
            ),
            (("12", "30"), {"twist_multiplier": "2.191", "verdict": "soft"}),
        ],
    )
    + calc_table(
        "yarn-diameter",
        ("ne", "packing_bp"),
        [
            (
                ("30", None),
                {
                    "tex": "19.68",
                    "area_mm2": "0.0216",
                    "diameter_mm": "0.166",
                    "diameter_inch": "0.0065",
                },
            ),
            (("30", "4000"), {"diameter_mm": "0.203"}),
        ],
    )
    + calc_table(
        "warp-length-required",
        ("fabric_length_m", "crimp_bp"),
        [
            (
                ("1000", "800"),
                {
                    "crimped_length_m": "1080.00",
                    "beam_length_m": "1101.60",
                    "extra_m": "101.60",
                    "extra_pct": "10.16",
                },
            )
        ],
    )
    + calc_table(
        "weft-consumption",
        ("ppi", "width_cm", "length_m", "weft_ne"),
        [
            (
                ("80", "150", "1000", "30"),
                {
                    "picks_total": 3149608,
                    "weft_km": "4724.412",
                    "weft_kg": "92.998",
                    "weft_kg_per_m": "0.0930",
                },
            )
        ],
    )
    + calc_table(
        "fabric-roll-weight",
        ("length_m", "width_cm", "gsm"),
        [
            (
                ("100", "150", "180"),
                {
                    "roll_weight_kg": "27.000",
                    "kg_per_metre": "0.2700",
                    "metres_per_kg": "3.70",
                    "area_m2": "150.00",
                    "verdict": "medium",
                },
            )
        ],
    )
    + calc_table(
        "seam-allowance-consumption",
        ("net_width_cm", "allowance_cm", "pieces", "length_m"),
        [
            (
                ("40", "1", "1000", "0.7"),
                {
                    "gross_width_cm": "42.00",
                    "net_area_m2": "280.00",
                    "extra_area_m2": "14.00",
                    "extra_pct": "5.00",
                },
            )
        ],
    )
    + calc_table(
        "stripe-repeat-waste",
        ("repeat_cm", "garment_length_cm", "garments"),
        [
            (
                ("8", "70", "1000"),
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
                ("10", "70", "500"),
                {"repeats_per_garment": 7, "waste_per_garment_cm": "0.00", "verdict": "matched"},
            ),
            (
                ("16", "70", "100"),
                {"repeats_per_garment": 5, "waste_pct": "12.50", "verdict": "costly"},
            ),
        ],
    )
    + calc_table(
        "fabric-thickness",
        ("gsm",),
        [
            (
                ("180",),
                {"solid_thickness_mm": "0.120", "thickness_mm": "0.400", "bulk_cm3_per_g": "2.222"},
            )
        ],
    )
    + calc_table(
        "yarn-breaking-force",
        ("ne", "tenacity_cn_per_tex"),
        [
            (
                ("30", "15"),
                {
                    "tex": "19.68",
                    "breaking_force_cn": "295.3",
                    "breaking_force_kgf": "0.301",
                    "verdict": "standard",
                },
            ),
            (("20", "10"), {"breaking_force_cn": "295.3", "verdict": "weak"}),
        ],
    )
    + calc_table(
        "loom-production",
        ("rpm", "ppi", "efficiency_bp"),
        [
            (
                ("600", "80", "9000"),
                {
                    "picks_per_hour": 32400,
                    "theoretical_m_per_hour": "11.43",
                    "metres_per_hour": "10.29",
                    "metres_per_shift": "82.30",
                    "efficiency_loss_m": "9.14",
                },
            )
        ],
    )
    + calc_table(
        "knitting-production",
        ("feeders", "rpm", "courses_per_cm", "efficiency_bp"),
        [
            (
                ("96", "25", "20", "8500"),
                {
                    "courses_per_hour": 122400,
                    "metres_per_hour": "61.20",
                    "metres_per_shift": "489.60",
                    "kg_per_shift": "158.6",
                },
            )
        ],
    )
)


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
