"""Exact outcomes for circular-economy calculators.

Hand-derived: 100,000 litres at 25% reuse over 2,000 garments is
37.50 fresh litres each; 400 kg recycled of 1,000 kg is 40.00%
against a 50% claim; sludge 1,000 kg at 15% solids trucks 850 kg
of water.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, refusal_rows

CIRCULAR_CASES = [
    (
        "water-footprint-garment",
        {"water_litres": "100000", "garments": "2000", "reuse_bp": "2500"},
        {"fresh_water_litres": "75000.00", "litres_per_garment": "37.50"},
    ),
    (
        "microfibre-shedding",
        {"fabric_kg": "500", "shed_mg_per_kg": "80", "washes": "10"},
        {"shed_mg_total": "400000", "shed_grams_total": "400.00", "verdict": "shedding_low"},
    ),
    (
        "recycled-mass-balance",
        {"recycled_kg": "400", "total_kg": "1000", "claimed_bp": "5000"},
        {"actual_recycled_pct": "40.00", "claim_gap_pct": "-10.00", "verdict": "claim_unsupported"},
    ),
    (
        "recycled-mass-balance",
        {"recycled_kg": "600", "total_kg": "1000", "claimed_bp": "5000"},
        {"actual_recycled_pct": "60.00", "verdict": "claim_covered"},
    ),
    (
        "organic-premium-cost",
        {"organic_premium_bp": "1500", "fabric_cost": "2.00", "garments": "5000"},
        {"premium_cents_per_garment": 30, "order_premium_cents": 150000},
    ),
    (
        "sludge-disposal-cost",
        {"sludge_kg": "1000", "disposal_cost_per_kg": "0.20", "dry_solids_bp": "1500"},
        {"disposal_cost_cents": 20000, "dry_solids_kg": "150.00", "water_trucked_kg": "850.00"},
    ),
    (
        "packaging-epr-fee",
        {"packaging_kg": "200", "fee_per_kg": "0.50", "garments": "5000"},
        {"total_fee_cents": 10000, "packaging_grams_per_garment": "40.00"},
    ),
    (
        "repair-service-margin",
        {"repair_price": "15.00", "repair_cost": "9.00", "garments": "200"},
        {"margin_cents_per_repair": 600, "margin_pct": "40.00", "total_margin_cents": 120000},
    ),
    (
        "resale-takeback-value",
        {"resale_price": "40.00", "takeback_credit": "10.00", "refurb_cost": "8.00"},
        {"net_value_cents": 2200, "recovery_pct_of_resale": "55.00", "verdict": "takeback_pays"},
    ),
    (
        "rental-utilisation",
        {"rental_days": "180", "available_days": "300", "rental_fee": "5.00"},
        {"utilisation_pct": "60.00", "revenue_cents": 90000, "verdict": "pool_working"},
    ),
    (
        "chemical-hazard-index",
        {"chemical_kg": "200", "hazard_score": "8", "inventory_kg": "1000"},
        {"hazard_index": "1.6000", "chemical_share_pct": "20.00", "verdict": "hazard_dilute"},
    ),
    (
        "scope3-freight-cost",
        {"freight_kg": "10000", "distance_km": "5000", "emission_g_per_tonne_km": "20"},
        {"tonne_km": "50000.00", "emissions_kg_co2e": "1000.00"},
    ),
    (
        "textile-landfill-cost",
        {"waste_kg": "1000", "landfill_fee_per_kg": "0.30", "diversion_bp": "6000"},
        {"landfilled_kg": "400.00", "landfill_cost_cents": 12000, "fee_avoided_cents": 18000},
    ),
]

CIRCULAR_REFUSALS = refusal_rows(
    "recycled-mass-balance|recycled_kg=1200;total_kg=1000;claimed_bp=5000",
)


@calc_cases(CIRCULAR_CASES, group="planning")
def test_circular_exact_outcomes() -> None:
    """Circular-economy case table above carries the exact assertions."""


@calc_refusals(CIRCULAR_REFUSALS)
def test_circular_refusals() -> None:
    """Circular-economy refusal table above carries the typed codes."""
