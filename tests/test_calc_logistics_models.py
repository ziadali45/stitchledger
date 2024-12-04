"""Exact outcomes for logistics-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_port_storage_tariff_tier_split() -> None:
    storage_case = {
        "containers": "6",
        "days": "18",
        "free_days": "7",
        "tier1_days": "7",
        "tier1_rate_cents_per_day": "4500",
        "tier2_rate_cents_per_day": "9000",
    }
    storage_outcome = run_calc("port-storage-tariff", storage_case)
    assert storage_outcome["chargeable_days"] == 11
    assert storage_outcome["tier1_days_used"] == 7
    assert storage_outcome["tier2_days_used"] == 4
    assert storage_outcome["tier1_charge_cents"] == 189000
    assert storage_outcome["tier2_charge_cents"] == 216000
    assert storage_outcome["total_charge_cents"] == 405000
    assert storage_outcome["verdict"] == "storage_penalty"
    inside_free = run_calc("port-storage-tariff", {**storage_case, "days": "7"})
    assert inside_free["total_charge_cents"] == 0
    assert inside_free["verdict"] == "storage_normal"


def test_customs_bond_utilisation_after_releases() -> None:
    bond_case = {
        "bond_cents": "5000000",
        "entry_values_cents": "20000000,15000000,10000000",
        "duty_bp": "1200",
        "released_bp": "2500",
    }
    bond_outcome = run_calc("customs-bond-utilisation", bond_case)
    assert bond_outcome["entries"] == 3
    assert bond_outcome["entered_value_cents"] == 45000000
    assert bond_outcome["gross_exposure_cents"] == 5400000
    assert bond_outcome["open_exposure_cents"] == 4050000
    assert str(bond_outcome["utilisation_pct"]) == "81.00"
    assert bond_outcome["headroom_cents"] == 950000
    assert bond_outcome["verdict"] == "bond_adequate"
    unreleased = run_calc("customs-bond-utilisation", {**bond_case, "released_bp": "0"})
    assert unreleased["verdict"] == "bond_exceeded"
    assert unreleased["headroom_cents"] == -400000


def test_warehouse_slotting_velocity_density_rank() -> None:
    slotting_case = {"picks": "900,600,300,100", "cube_m3": "2,3,1,4", "golden_zone_slots": "2"}
    slotting_outcome = run_calc("warehouse-slotting-velocity", slotting_case)
    # Densities 450, 200, 300, 25: golden slots take SKUs 1 and 3.
    assert slotting_outcome["golden_picks"] == 1200
    assert str(slotting_outcome["golden_pick_share_pct"]) == "63.16"
    assert str(slotting_outcome["golden_cube_m3"]) == "3.0000"
    assert str(slotting_outcome["total_cube_m3"]) == "10.0000"
    assert str(slotting_outcome["best_velocity_density"]) == "450.00"
    assert slotting_outcome["verdict"] == "slotting_diffuse"
    wider = run_calc("warehouse-slotting-velocity", {**slotting_case, "golden_zone_slots": "3"})
    assert wider["golden_picks"] == 1800
    assert wider["verdict"] == "slotting_effective"
    assert_calc_refusal(
        "warehouse-slotting-velocity", {**slotting_case, "golden_zone_slots": "5"}, "out_of_range"
    )


def test_crossdock_door_schedule_waits() -> None:
    dock_case = {"arrivals_minutes": "0,10,20,30", "service_minutes": "45,40,50,35", "doors": "2"}
    dock_outcome = run_calc("crossdock-door-schedule", dock_case)
    # Doors free at 45/50 for trucks 3/4 arriving 20/30: waits 25/20.
    assert str(dock_outcome["average_wait_minutes"]) == "11.25"
    assert str(dock_outcome["max_wait_minutes"]) == "25.00"
    assert str(dock_outcome["makespan_minutes"]) == "95.00"
    assert str(dock_outcome["door_utilisation_pct"]) == "89.47"
    assert dock_outcome["verdict"] == "dock_flowing"
    single_door = run_calc("crossdock-door-schedule", {**dock_case, "doors": "1"})
    assert single_door["verdict"] == "dock_congested"
    mismatch_case = {**dock_case, "service_minutes": "45,40"}
    assert_calc_refusal("crossdock-door-schedule", mismatch_case, "length_mismatch")


def test_pallet_load_plan_first_fit_decreasing() -> None:
    pallet_case = {"carton_weights_kg": "420,380,350,300,260,240", "pallet_limit_kg": "1000"}
    pallet_outcome = run_calc("pallet-load-plan", pallet_case)
    assert pallet_outcome["cartons"] == 6
    assert pallet_outcome["pallets"] == 3
    assert str(pallet_outcome["total_carton_kg"]) == "1950.00"
    assert str(pallet_outcome["heaviest_pallet_kg"]) == "935.00"
    assert str(pallet_outcome["lightest_pallet_kg"]) == "265.00"
    assert str(pallet_outcome["average_pallet_kg"]) == "675.00"
    assert pallet_outcome["verdict"] == "pallets_unbalanced"
    assert_calc_refusal(
        "pallet-load-plan", {**pallet_case, "carton_weights_kg": "1200"}, "out_of_range"
    )


def test_milk_run_savings_against_direct_trips() -> None:
    route_case = {
        "direct_distances_km": "40,55,30,65",
        "loop_distance_km": "210",
        "cost_cents_per_km": "85",
        "stops": "4",
    }
    route_outcome = run_calc("milk-run-savings", route_case)
    assert str(route_outcome["direct_total_km"]) == "380.00"
    assert str(route_outcome["saved_km"]) == "170.00"
    assert str(route_outcome["saved_pct"]) == "44.74"
    assert route_outcome["direct_cost_cents"] == 32300
    assert route_outcome["loop_cost_cents"] == 17850
    assert route_outcome["saving_cents"] == 14450
    assert route_outcome["verdict"] == "milk_run_saves"
    long_loop = run_calc("milk-run-savings", {**route_case, "loop_distance_km": "400"})
    assert long_loop["verdict"] == "direct_trips_better"


def test_cold_chain_excursion_degree_hours() -> None:
    cold_case = {"readings_c": "4,5,9,11,7,5", "threshold_c": "8", "interval_minutes": "60"}
    cold_outcome = run_calc("cold-chain-excursion", cold_case)
    assert cold_outcome["excursion_readings"] == 2
    assert str(cold_outcome["excursion_hours"]) == "2.00"
    assert str(cold_outcome["peak_c"]) == "11.00"
    assert str(cold_outcome["degree_hours"]) == "4.0000"
    assert cold_outcome["verdict"] == "cold_chain_breached"
    intact_outcome = run_calc("cold-chain-excursion", {**cold_case, "readings_c": "4,5,6,5"})
    assert intact_outcome["verdict"] == "cold_chain_intact"
    assert str(intact_outcome["degree_hours"]) == "0.0000"


def test_air_freight_chargeable_weight_volumetric_basis() -> None:
    air_case = {
        "pieces": "40",
        "length_cm": "60",
        "width_cm": "40",
        "height_cm": "40",
        "actual_kg_per_piece": "11",
        "rate_cents_per_kg": "420",
    }
    air_outcome = run_calc("air-freight-chargeable-weight", air_case)
    assert str(air_outcome["volumetric_kg_per_piece"]) == "16.0000"
    assert str(air_outcome["chargeable_kg_per_piece"]) == "16.0000"
    assert str(air_outcome["chargeable_total_kg"]) == "640.0000"
    assert air_outcome["freight_charge_cents"] == 268800
    assert air_outcome["basis"] == "volumetric"
    assert air_outcome["verdict"] == "repack_worthwhile"
    dense_outcome = run_calc(
        "air-freight-chargeable-weight", {**air_case, "actual_kg_per_piece": "20"}
    )
    assert dense_outcome["basis"] == "actual"
    assert dense_outcome["verdict"] == "packing_density_ok"
