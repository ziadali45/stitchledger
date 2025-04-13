"""Exact outcomes for warehouse calculators.

Pins derive from the stated bases: usable slots at utilisation,
derated crush strength over carton weight, exact cent rent and
variance legs, dimensional weight by divisor, and trailer cube
against payload as the binding limit.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

WAREHOUSE_CASES = [
    (
        "rack-slot-capacity",
        {"bays": "20", "levels": "5", "positions_per_level": "3"},
        {
            "nominal_slots": 300,
            "usable_slots": 255,
            "honeycomb_loss_slots": 45,
            "slots_per_bay": 15,
            "verdict": "workable",
        },
    ),
    (
        "rack-slot-capacity",
        {"bays": "20", "levels": "5", "positions_per_level": "3", "utilisation_bp": "9500"},
        {"usable_slots": 285, "verdict": "congested"},
    ),
    (
        "pick-face-replenishment",
        {"daily_picks": "2000", "pick_face_capacity": "250", "lead_hours": "2"},
        {
            "replenishments_per_day": 8,
            "picks_per_hour": "250.00",
            "safety_stock_units": 500,
            "replenishment_labour_minutes": "120.0",
            "face_cover_hours": "1.00",
        },
    ),
    (
        "dock-door-throughput",
        {"doors": "6", "unload_minutes": "45"},
        {
            "theoretical_trailers_per_day": "64.00",
            "planned_trailers_per_day": "54.40",
            "whole_trailers_per_day": 54,
            "buffer_trailers": "9.60",
        },
    ),
    (
        "forklift-fleet-size",
        {"moves_per_hour": "90", "cycle_minutes": "4"},
        {
            "moves_per_truck_hour": "12.00",
            "exact_trucks": "7.500",
            "fleet_trucks": 8,
            "spare_moves_per_hour": "6.00",
            "moves_per_shift": "720.0",
        },
    ),
    (
        "carton-stack-crush",
        {"carton_gross_kg": "12", "crush_strength_kg": "180"},
        {
            "derated_strength_kg": "60.00",
            "layers_above_bottom": 5,
            "max_stack_layers": 6,
            "bottom_load_kg": "60.00",
            "verdict": "stackable",
        },
    ),
    (
        "carton-stack-crush",
        {"carton_gross_kg": "25", "crush_strength_kg": "60"},
        {"max_stack_layers": 1, "verdict": "do_not_stack"},
    ),
    (
        "warehouse-space-cost",
        {
            "area_m2": "5000",
            "rent_cents_per_m2_month": "4.50",
            "pallet_positions": "2000",
            "cartons_per_month": "30000",
        },
        {
            "monthly_rent_cents": 2250000,
            "annual_rent_cents": 27000000,
            "cents_per_pallet_position_month": "1125.00",
            "cents_per_carton": "75.00",
            "m2_per_pallet_position": "2.50",
        },
    ),
    (
        "inventory-accuracy-adjustment",
        {"book_quantity": "10000", "counted_quantity": "9850", "unit_cost_cents": "2.50"},
        {
            "variance_units": -150,
            "variance_pct": "1.50",
            "adjustment_cents": -37500,
            "accuracy_pct": "98.50",
            "verdict": "shrinkage",
        },
    ),
    (
        "inventory-accuracy-adjustment",
        {"book_quantity": "10000", "counted_quantity": "9995", "unit_cost_cents": "2.50"},
        {"variance_units": -5, "adjustment_cents": -1250, "verdict": "within_tolerance"},
    ),
    (
        "inventory-accuracy-adjustment",
        {"book_quantity": "10000", "counted_quantity": "10200", "unit_cost_cents": "2.50"},
        {"variance_units": 200, "adjustment_cents": 50000, "verdict": "overage"},
    ),
    (
        "cycle-count-plan",
        {"skus": "5000", "counts_per_day": "50"},
        {
            "a_skus": 1000,
            "other_skus": 4000,
            "annual_counts": 8000,
            "counter_days_per_year": "160.00",
            "days_to_count_all_once": "100.00",
            "counts_per_working_day": "32.00",
        },
    ),
    (
        "putaway-travel-distance",
        {"avg_travel_m": "60", "putaways_per_day": "200"},
        {
            "travel_km_per_day": "24.000",
            "driving_minutes": "200.0",
            "handling_minutes": "200.0",
            "total_minutes": "400.0",
            "driving_share_pct": "50.00",
        },
    ),
    (
        "order-picking-wave",
        {
            "orders": "500",
            "lines_per_order": "2.4",
            "picks_per_hour_per_picker": "60",
            "pickers": "10",
        },
        {
            "total_lines": "1200.0",
            "picker_hours": "20.00",
            "wave_hours": "2.00",
            "lines_per_hour_team": 600,
            "orders_per_picker_hour": "25.00",
        },
    ),
    (
        "carton-dim-weight-compare",
        {"length_cm": "60", "width_cm": "40", "height_cm": "40", "actual_kg": "12"},
        {
            "volume_cm3": "96000.0",
            "dim_weight_a_kg": "19.200",
            "dim_weight_b_kg": "16.000",
            "chargeable_a_kg": "19.200",
            "saving_kg_per_carton": "3.200",
            "verdict": "dimensional",
        },
    ),
    (
        "carton-dim-weight-compare",
        {"length_cm": "30", "width_cm": "20", "height_cm": "20", "actual_kg": "12"},
        {"dim_weight_a_kg": "2.400", "chargeable_a_kg": "12.000", "verdict": "actual_weight"},
    ),
    (
        "pallet-layer-orientation",
        {
            "pallet_length_cm": "120",
            "pallet_width_cm": "100",
            "carton_length_cm": "60",
            "carton_width_cm": "40",
        },
        {
            "straight_per_layer": 4,
            "rotated_per_layer": 3,
            "best_per_layer": 4,
            "area_utilisation_pct": "80.00",
            "verdict": "straight",
        },
    ),
    (
        "pallet-layer-orientation",
        {
            "pallet_length_cm": "120",
            "pallet_width_cm": "100",
            "carton_length_cm": "70",
            "carton_width_cm": "40",
        },
        {
            "straight_per_layer": 2,
            "rotated_per_layer": 3,
            "best_per_layer": 3,
            "verdict": "rotated",
        },
    ),
    (
        "trailer-cube-utilisation",
        {
            "trailer_cbm": "67.7",
            "carton_cbm": "0.096",
            "cartons": "600",
            "carton_kg": "12",
            "payload_kg": "24000",
        },
        {
            "load_cbm": "57.600",
            "cube_utilisation_pct": "85.08",
            "weight_utilisation_pct": "30.00",
            "cartons_by_cube": 705,
            "cartons_by_weight": 2000,
            "verdict": "cube_limited",
        },
    ),
    (
        "trailer-cube-utilisation",
        {
            "trailer_cbm": "67.7",
            "carton_cbm": "0.096",
            "cartons": "800",
            "carton_kg": "12",
            "payload_kg": "24000",
        },
        {"cube_utilisation_pct": "113.44", "verdict": "overloaded"},
    ),
    (
        "returns-processing-capacity",
        {"returns_per_day": "300", "inspection_minutes": "6", "staff": "4"},
        {
            "capacity_per_day": 320,
            "backlog_per_day": 0,
            "staff_required": 4,
            "resellable_units_per_day": "210.0",
            "verdict": "capacity_sufficient",
        },
    ),
    (
        "returns-processing-capacity",
        {"returns_per_day": "300", "inspection_minutes": "6", "staff": "3"},
        {
            "capacity_per_day": 240,
            "backlog_per_day": 60,
            "staff_required": 4,
            "verdict": "backlog_growing",
        },
    ),
]


@calc_cases(WAREHOUSE_CASES, group="planning")
def test_warehouse_calculator_exact_outcomes() -> None:
    """Case table above carries the assertions."""


WAREHOUSE_REFUSALS = [
    ("rack-slot-capacity", {"bays": "0", "levels": "5", "positions_per_level": "3"}),
    ("forklift-fleet-size", {"moves_per_hour": "90", "cycle_minutes": "0"}),
    ("carton-stack-crush", {"carton_gross_kg": "0", "crush_strength_kg": "180"}),
    (
        "inventory-accuracy-adjustment",
        {"book_quantity": "0", "counted_quantity": "10", "unit_cost_cents": "2.50"},
    ),
    (
        "pallet-layer-orientation",
        {
            "pallet_length_cm": "100",
            "pallet_width_cm": "80",
            "carton_length_cm": "120",
            "carton_width_cm": "90",
        },
    ),
    (
        "returns-processing-capacity",
        {"returns_per_day": "300", "inspection_minutes": "0", "staff": "3"},
    ),
]


@calc_refusals(WAREHOUSE_REFUSALS)
def test_warehouse_calculator_refusals() -> None:
    """Refusal table above carries the assertions."""


WAREHOUSE_MODEL_CASES = [
    (
        "racking-bay-capacity",
        {"bays": "20", "levels": "4", "pallets_per_level": "3"},
        {"pallet_positions": 240, "positions_per_bay": 12},
    ),
    (
        "picking-accuracy-rate",
        {"picks": "10000", "errors": "80"},
        {"accuracy_pct": "99.2000", "errors_per_thousand": "8.00", "verdict": "picking_sloppy"},
    ),
    (
        "putaway-cycle-time",
        {"pallets": "120", "forklifts": "3", "minutes_per_pallet": "6"},
        {"elapsed_minutes": "240.00", "elapsed_hours": "4.00", "verdict": "putaway_held"},
    ),
    (
        "inventory-shrinkage-rate",
        {"book_value": "500000.00", "counted_value": "492500.00"},
        {"shrinkage_cents": 750000, "shrinkage_pct": "1.5000", "verdict": "shrinkage_heavy"},
    ),
    (
        "dock-to-stock-time",
        {"receipt_hours": "8", "putaway_hours": "16", "qc_hours": "24"},
        {"total_hours": "48.00", "total_days": "2.00", "verdict": "dock_held"},
    ),
    (
        "warehouse-labour-productivity",
        {"cartons": "960", "labour_hours": "40", "workers": "5"},
        {"cartons_per_labour_hour": "24.00", "verdict": "productivity_held"},
    ),
    (
        "aisle-space-share",
        {"aisle_m": "3", "bay_m": "2.7", "bays": "10"},
        {"aisle_share_pct": "52.63", "verdict": "aisles_wide"},
    ),
    (
        "order-picking-labour",
        {"orders": "100", "lines_per_order": "5", "pick_minutes_per_line": "2"},
        {"labour_minutes": "1000.00", "verdict": "wave_heavy"},
    ),
    (
        "floor-stack-load",
        {"pallets": "4", "stack_height_m": "4", "floor_load_kg_m2": "500", "pallet_kg": "600"},
        {"load_kg_m2": "416.67", "verdict": "floor_held"},
    ),
    (
        "returns-inspection-capacity",
        {"returns": "300", "inspection_minutes": "5", "staff": "3"},
        {"elapsed_minutes": "500.00", "verdict": "returns_backlog"},
    ),
    (
        "cycle-count-coverage",
        {"skus": "5000", "counts_per_day": "50"},
        {"cycle_days": "100.00", "verdict": "count_cycle_long"},
    ),
    (
        "warehouse-energy-cost",
        {"energy_kwh": "10000", "area_m2": "2000", "rate_per_kwh": "0.15"},
        {"total_cents": 150000, "cents_per_m2": "75.00", "verdict": "energy_dear"},
    ),
]

WAREHOUSE_MODEL_REFUSALS = [
    ("picking-accuracy-rate", {"picks": "100", "errors": "120"}),
    ("racking-bay-capacity", {"bays": "0", "levels": "4", "pallets_per_level": "3"}),
]


@calc_cases(WAREHOUSE_MODEL_CASES, "planning")
def test_warehouse_model_cases() -> None:
    pass


@calc_refusals(WAREHOUSE_MODEL_REFUSALS)
def test_warehouse_model_refusals() -> None:
    pass
