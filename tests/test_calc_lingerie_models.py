"""Exact outcomes for lingerie construction arithmetic calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_tables

CASES = calc_tables(
    (
        "lingerie-underwire-length",
        ("cup_arc_cm", "wire_allowance_cm"),
        [
            (
                ("24", "1.5"),
                {"wire_length_cm": "27.0", "arc_share_pct": "88.89", "verdict": "wire_standard"},
            )
        ],
    ),
    (
        "lingerie-band-stretch",
        ("band_rest_cm", "band_stretched_cm"),
        [
            (
                ("68", "82"),
                {"band_stretch_pct": "20.59", "extension_cm": "14.0", "verdict": "band_firm"},
            )
        ],
    ),
    (
        "lingerie-strap-load",
        ("bust_weight_kg", "strap_width_mm"),
        [
            (
                ("1.6", "15"),
                {
                    "load_per_strap_kg": "0.800",
                    "grams_per_mm": "53.3",
                    "verdict": "strap_comfortable",
                },
            )
        ],
    ),
    (
        "lingerie-cup-volume",
        ("cup_depth_cm", "cup_width_cm", "cup_height_cm"),
        [
            (
                ("9", "14", "13"),
                {"cup_volume_ml": "857.7", "depth_share_pct": "64.29", "verdict": "cup_full"},
            )
        ],
    ),
    (
        "lingerie-elastic-tension",
        ("elastic_width_mm", "extension_bp", "force_n"),
        [
            (
                ("12", "3000", "3.6"),
                {"tension_n_per_mm": "0.300", "modulus_n": "12.00", "verdict": "elastic_gentle"},
            )
        ],
    ),
    (
        "lingerie-lace-consumption",
        ("lace_length_m", "garments", "waste_bp"),
        [
            (
                ("180", "100", "500"),
                {"net_lace_m": "1.800", "gross_lace_m": "1.890", "verdict": "lace_lean_use"},
            )
        ],
    ),
    (
        "lingerie-hook-eye-rows",
        ("rows", "hook_spacing_mm", "band_depth_mm"),
        [
            (
                ("3", "13", "45"),
                {
                    "column_depth_mm": "39.0",
                    "band_share_pct": "86.67",
                    "verdict": "closure_shallow",
                },
            )
        ],
    ),
    (
        "lingerie-moulded-cup-yield",
        ("foam_sheets", "cups_per_sheet", "reject_bp"),
        [
            (
                ("50", "24", "300"),
                {"gross_cups": "1200", "good_cups": "1164", "verdict": "moulding_efficient"},
            )
        ],
    ),
    (
        "lingerie-seam-bulk",
        ("layers", "layer_thickness_mm"),
        [(("6", "0.4"), {"seam_bulk_mm": "2.400", "layer_count": "6", "verdict": "seam_flat"})],
    ),
    (
        "lingerie-powernet-modulus",
        ("force_n", "extension_cm", "width_cm"),
        [
            (
                ("18", "6", "10"),
                {
                    "modulus_n_per_cm": "3.000",
                    "force_per_cm_width": "1.800",
                    "verdict": "powernet_firm",
                },
            )
        ],
    ),
    (
        "lingerie-apex-position",
        ("apex_height_cm", "cup_height_cm"),
        [
            (
                ("7.2", "13"),
                {"apex_share_pct": "55.38", "apex_height_cm": "7.2", "verdict": "apex_centred"},
            )
        ],
    ),
    (
        "lingerie-gore-width",
        ("gore_cm", "bust_spacing_cm"),
        [
            (
                ("2.2", "18"),
                {"gore_share_pct": "12.22", "gore_width_cm": "2.2", "verdict": "gore_narrow"},
            )
        ],
    ),
    (
        "lingerie-wire-channel",
        ("channel_width_mm", "wire_diameter_mm"),
        [
            (
                ("6", "2.2"),
                {
                    "clearance_mm": "3.800",
                    "clearance_share_pct": "172.73",
                    "verdict": "channel_loose",
                },
            )
        ],
    ),
    (
        "lingerie-brief-leg-elastic",
        ("leg_opening_cm", "elastic_rest_cm"),
        [
            (
                ("58", "50"),
                {
                    "negative_ease_pct": "-13.79",
                    "elastic_length_cm": "50.0",
                    "verdict": "leg_relaxed",
                },
            )
        ],
    ),
    (
        "lingerie-adjuster-slip",
        ("strap_load_n", "friction_bp"),
        [
            (
                ("12", "6500"),
                {"holding_force_n": "7.800", "slip_force_n": "4.200", "verdict": "adjuster_holds"},
            )
        ],
    ),
    (
        "lingerie-size-ratio",
        ("units_by_size", "total_units"),
        [
            (
                ("320", "2000"),
                {"size_share_pct": "16.00", "other_units": "1680", "verdict": "size_core"},
            )
        ],
    ),
)


@calc_cases(CASES, group="production")
def test_lingerie_models_exact_outcomes() -> None:
    """Case table above carries the exact assertions."""


REFUSALS = [
    ("lingerie-underwire-length", {"cup_arc_cm": "0", "wire_allowance_cm": "1.5"}),
    ("lingerie-band-stretch", {"band_rest_cm": "0", "band_stretched_cm": "82"}),
    ("lingerie-strap-load", {"bust_weight_kg": "0", "strap_width_mm": "15"}),
    ("lingerie-cup-volume", {"cup_depth_cm": "0", "cup_width_cm": "14", "cup_height_cm": "13"}),
    (
        "lingerie-elastic-tension",
        {"elastic_width_mm": "0", "extension_bp": "3000", "force_n": "3.6"},
    ),
    ("lingerie-lace-consumption", {"lace_length_m": "0", "garments": "100", "waste_bp": "500"}),
    ("lingerie-hook-eye-rows", {"rows": "0", "hook_spacing_mm": "13", "band_depth_mm": "45"}),
    (
        "lingerie-moulded-cup-yield",
        {"foam_sheets": "0", "cups_per_sheet": "24", "reject_bp": "300"},
    ),
    ("lingerie-seam-bulk", {"layers": "0", "layer_thickness_mm": "0.4"}),
    ("lingerie-powernet-modulus", {"force_n": "0", "extension_cm": "6", "width_cm": "10"}),
    ("lingerie-apex-position", {"apex_height_cm": "0", "cup_height_cm": "13"}),
    ("lingerie-gore-width", {"gore_cm": "0", "bust_spacing_cm": "18"}),
    ("lingerie-wire-channel", {"channel_width_mm": "0", "wire_diameter_mm": "2.2"}),
    ("lingerie-brief-leg-elastic", {"leg_opening_cm": "0", "elastic_rest_cm": "50"}),
    ("lingerie-adjuster-slip", {"strap_load_n": "0", "friction_bp": "6500"}),
    ("lingerie-size-ratio", {"units_by_size": "0", "total_units": "2000"}),
]


@calc_refusals(REFUSALS)
def test_lingerie_models_refusals() -> None:
    """Zero on a positive parameter refuses with a typed code."""
