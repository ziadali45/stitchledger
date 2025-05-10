"""Exact outcomes for dyehouse calculators.

Pins derive from the stated bases by hand: dye percent on weight of
fabric, salt/alkali grams per litre of bath (fabric x liquor ratio),
steam from 4.186 kJ per litre-degree over 2.257 MJ/kg latent heat.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

DYEING_CASES = (
    calc_table(
        "dye-recipe-scale",
        ("fabric_kg", "dye_pct_owf", "salt_g_per_litre", "alkali_g_per_litre", "liquor_ratio"),
        [
            (
                ("500", "2", "50", "15", "8"),
                {
                    "bath_litres": "4000.0",
                    "dye_kg": "10.000",
                    "salt_kg": "200.000",
                    "alkali_kg": "60.000",
                    "chemical_kg_per_kg_fabric": "0.5400",
                },
            )
        ],
    )
    + calc_table(
        "salt-dosing-plan",
        ("bath_litres", "target_g_per_litre", "additions"),
        [
            (
                ("4000", "50", "4"),
                {
                    "total_salt_kg": "200.000",
                    "per_addition_kg": "50.000",
                    "dosing_span_minutes": "30.0",
                    "verdict": "gradual",
                },
            ),
            (
                ("4000", "50", "1"),
                {
                    "per_addition_kg": "200.000",
                    "dosing_span_minutes": "0.0",
                    "verdict": "strike_risk",
                },
            ),
        ],
    )
    + calc_table(
        "alkali-fixation-plan",
        ("fabric_kg", "liquor_ratio", "soda_ash_g_per_litre", "fixation_minutes", "temp_c"),
        [
            (
                ("500", "8", "15", "60", "60"),
                {
                    "soda_ash_kg": "60.000",
                    "soda_ash_g_per_kg_fabric": "120.0",
                    "verdict": "fixation_window",
                },
            ),
            (("500", "8", "15", "30", "60"), {"verdict": "fixation_too_short"}),
            (("500", "8", "15", "60", "80"), {"verdict": "temperature_outside_window"}),
        ],
    )
    + calc_table(
        "colour-strength-adjust",
        ("standard_strength_bp", "batch_strength_bp", "recipe_dye_kg"),
        [
            (
                ("10000", "9500", "10"),
                {
                    "adjusted_dye_kg": "10.526",
                    "change_pct": "5.26",
                    "batch_strength_pct": "95.00",
                    "verdict": "increase_dye",
                },
            ),
            (
                ("10000", "9900", "10"),
                {"adjusted_dye_kg": "10.101", "change_pct": "1.01", "verdict": "matched"},
            ),
        ],
    )
    + calc_table(
        "shade-correction-addition",
        ("delta_e", "sensitivity_pct_per_unit", "dye_kg"),
        [
            (
                ("1.8", "10", "10"),
                {
                    "excess_delta_e": "0.800",
                    "addition_pct": "8.00",
                    "addition_kg": "0.800",
                    "verdict": "addition_needed",
                },
            ),
            (("0.8", "10", "10"), {"addition_kg": "0.000", "verdict": "within_tolerance"}),
            (("3.5", "10", "10"), {"verdict": "strip_and_redye"}),
        ],
    )
    + calc_table(
        "wash-off-water",
        ("fabric_kg", "liquor_ratio", "rinses"),
        [
            (
                ("500", "8", "4"),
                {
                    "hot_wash_litres": "3000.0",
                    "rinse_litres": "16000.0",
                    "total_litres": "19000.0",
                    "litres_per_kg": "38.00",
                    "verdict": "efficient",
                },
            ),
            (("500", "12", "6"), {"litres_per_kg": "78.00", "verdict": "water_heavy"}),
        ],
    )
    + calc_table(
        "fixation-yield",
        ("dye_kg", "exhaustion_bp", "fixation_bp"),
        [
            (
                ("10", "8500", "8000"),
                {
                    "fixed_dye_kg": "6.800",
                    "unfixed_dye_kg": "3.200",
                    "yield_pct": "68.00",
                    "hydrolysed_kg": "1.700",
                    "bath_residual_kg": "1.500",
                    "verdict": "standard",
                },
            )
        ],
    )
    + calc_table(
        "bath-reuse-saving",
        ("bath_litres", "reuse_cycles", "salt_g_per_litre"),
        [
            (
                ("4000", "3", "50"),
                {
                    "water_saved_litres": "12000.0",
                    "salt_saved_kg": "600.000",
                    "heating_saved_kwh": "840.0",
                    "fills_avoided": 3,
                },
            )
        ],
    )
    + calc_table(
        "dyeing-cycle-time",
        (
            "start_temp_c",
            "target_temp_c",
            "heat_rate_c_per_minute",
            "hold_minutes",
            "cool_rate_c_per_minute",
        ),
        [
            (
                ("30", "60", "1.5", "60", "2"),
                {
                    "heating_minutes": "20.0",
                    "cooling_minutes": "10.0",
                    "total_minutes": "100.0",
                    "cycles_per_shift": "4.80",
                },
            )
        ],
    )
    + calc_table(
        "steam-for-dye-bath",
        ("bath_litres", "start_temp_c", "target_temp_c"),
        [
            (
                ("4000", "30", "60"),
                {
                    "energy_mj": "502.3",
                    "energy_kwh": "139.5",
                    "steam_kg": "261.8",
                    "steam_kg_per_1000_litres": "65.5",
                },
            )
        ],
    )
    + calc_table(
        "chemical-cost-per-kg-fabric",
        (
            "fabric_kg",
            "dye_kg",
            "dye_price_cents_per_kg",
            "salt_kg",
            "salt_price_cents_per_kg",
            "alkali_kg",
            "alkali_price_cents_per_kg",
        ),
        [
            (
                ("500", "10", "800.00", "200", "0.20", "60", "0.50"),
                {
                    "dye_cents": 800000,
                    "salt_cents": 4000,
                    "alkali_cents": 3000,
                    "total_cents": 807000,
                    "cents_per_kg_fabric": "1614.00",
                    "dye_share_pct": "99.13",
                },
            )
        ],
    )
    + calc_table(
        "ph-adjustment-dose",
        ("bath_litres", "current_ph", "target_ph"),
        [
            (
                ("4000", "6.5", "10.5"),
                {
                    "ph_delta": "4.00",
                    "dose_ml": "8000.0",
                    "dose_litres": "8.000",
                    "verdict": "add_alkali",
                },
            ),
            (
                ("4000", "11", "10.5"),
                {"ph_delta": "-0.50", "dose_litres": "1.000", "verdict": "add_acid"},
            ),
            (("4000", "10.4", "10.5"), {"verdict": "no_dose"}),
        ],
    )
    + calc_table(
        "water-hardness-softening",
        ("bath_litres", "hardness_mg_per_litre"),
        [
            (
                ("4000", "200"),
                {"hardness_load_kg": "0.800", "sequestrant_kg": "0.400", "verdict": "hard"},
            ),
            (("4000", "40"), {"sequestrant_kg": "0.080", "verdict": "soft"}),
        ],
    )
    + calc_table(
        "dye-machine-load-plan",
        ("machine_capacity_kg", "fabric_kg", "liquor_ratio"),
        [
            (
                ("600", "500", "8"),
                {
                    "load_pct": "83.33",
                    "bath_litres": "4000.0",
                    "headroom_kg": "100.0",
                    "verdict": "optimal",
                },
            ),
            (("600", "300", "8"), {"load_pct": "50.00", "verdict": "underloaded"}),
            (
                ("600", "660", "8"),
                {"load_pct": "110.00", "headroom_kg": "-60.0", "verdict": "overloaded"},
            ),
        ],
    )
)


@calc_cases(DYEING_CASES, group="production")
def test_dyeing_calculator_exact_outcomes() -> None:
    """Case table above carries the assertions."""


DYEING_REFUSALS = [
    (
        "dye-recipe-scale",
        {
            "fabric_kg": "0",
            "dye_pct_owf": "2",
            "salt_g_per_litre": "50",
            "alkali_g_per_litre": "15",
            "liquor_ratio": "8",
        },
    ),
    (
        "colour-strength-adjust",
        {"standard_strength_bp": "10000", "batch_strength_bp": "0", "recipe_dye_kg": "10"},
    ),
    (
        "fixation-yield",
        {"dye_kg": "10", "exhaustion_bp": "10000", "fixation_bp": "10000", "extra": "1"},
        "unknown_param",
    ),
    ("steam-for-dye-bath", {"bath_litres": "4000", "start_temp_c": "60", "target_temp_c": "30"}),
    ("ph-adjustment-dose", {"bath_litres": "4000", "current_ph": "15", "target_ph": "10"}),
    (
        "dye-machine-load-plan",
        {"machine_capacity_kg": "0", "fabric_kg": "500", "liquor_ratio": "8"},
    ),
]


@calc_refusals(DYEING_REFUSALS)
def test_dyeing_calculator_refusals() -> None:
    """Refusal table above carries the assertions."""
