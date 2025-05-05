"""Embellishment calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

EMBELLISHMENT_CASES = [
    (
        "embroidery-machine-output",
        {
            "heads": "12",
            "stitches_per_minute": "800",
            "stitches_per_garment": "10000",
            "efficiency_bp": "8000",
        },
        {"garments_per_hour": "46.08", "verdict": "output_held"},
    ),
    (
        "screen-setup-amortisation",
        {"setup_cost": "40.00", "garments": "500", "colours": "4"},
        {"total_setup_cents": 16000, "cents_per_garment": "32.00"},
    ),
    (
        "print-colour-count-cost",
        {"colours": "8", "ink_cost_per_colour": "0.05", "garments": "1000"},
        {"cents_per_garment": 40, "verdict": "colours_dear"},
    ),
    (
        "heat-press-cycle-output",
        {"presses": "2", "cycle_seconds": "30", "garments": "480"},
        {"garments_per_hour": "240.00", "elapsed_hours": "2.00"},
    ),
    (
        "sequin-application-rate",
        {"sequins_per_garment": "500", "rate_per_minute": "100", "garments": "200"},
        {"minutes_per_garment": "5.00", "total_sequins": 100000},
    ),
    (
        "garment-dye-variation",
        {"shade_variation_bp": "500", "tolerance_bp": "300", "garments": "1000"},
        {"excess_pct": "2.00", "garments_at_risk": 20, "verdict": "variation_over"},
    ),
    (
        "embroidery-thread-cones",
        {"thread_metres_per_garment": "80", "garments": "500", "cone_metres": "5000"},
        {"total_metres": "40000.00", "cones_required": 8},
    ),
    (
        "screen-ink-consumption",
        {"ink_kg": "10", "coverage_bp": "6000", "garments": "1000"},
        {"grams_per_garment": "10.0000", "verdict": "ink_heavy"},
    ),
    (
        "transfer-vs-print-cost",
        {"transfer_cost": "0.60", "press_cost": "0.20", "garments": "500"},
        {"cents_per_garment": 80, "run_cost_cents": 40000},
    ),
    (
        "beadwork-labour-time",
        {"beads_per_garment": "200", "minutes_per_bead": "0.1", "garments": "100"},
        {"minutes_per_garment": "20.00", "total_beads": 20000},
    ),
    (
        "applique-fabric-cost",
        {"applique_area_cm2": "400", "garment_area_cm2": "2000", "fabric_cost_per_m2": "5.00"},
        {"cost_cents_per_garment": 20, "area_share_pct": "20.00"},
    ),
    (
        "print-fade-projection",
        {"wash_cycles": "30", "fade_bp_per_cycle": "20", "tolerance_bp": "500"},
        {"total_fade_pct": "6.00", "verdict": "fade_over"},
    ),
]

EMBELLISHMENT_REFUSALS = [
    (
        "embroidery-machine-output",
        {
            "heads": "0",
            "stitches_per_minute": "800",
            "stitches_per_garment": "10000",
            "efficiency_bp": "8000",
        },
    ),
    ("heat-press-cycle-output", {"presses": "2", "cycle_seconds": "0", "garments": "480"}),
    (
        "applique-fabric-cost",
        {"applique_area_cm2": "3000", "garment_area_cm2": "2000", "fabric_cost_per_m2": "5.00"},
    ),
]


@calc_cases(EMBELLISHMENT_CASES, "production")
def test_embellishment_cases() -> None:
    pass


@calc_refusals(EMBELLISHMENT_REFUSALS)
def test_embellishment_refusals() -> None:
    pass
