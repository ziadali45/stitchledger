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
