"""Exact outcomes for cloth-finishing calculators.

Hand-derived: 8% shrinkage reduced 75% leaves 2.00% (200 bp);
50 kN over 1.6 m is 31.25 kN/m; pile 2 mm at 500 fibres/cm2 is
10.00 gsm; a 50 h blade at 600 m/h runs 30,000 m.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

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
