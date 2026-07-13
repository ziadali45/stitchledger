"""Exact outcomes for logistics-model calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

LOGISTICS_CASES = calc_rows(
    "port-storage-tariff|containers,days,free_days,tier1_days,tier1_rate_cents_per_day,"
    "tier2_rate_cents_per_day",
    "6;18;7;7;4500;9000|chargeable_days=11;tier1_days_used=7;tier2_days_used=4;"
    "tier1_charge_cents=189000;tier2_charge_cents=216000;total_charge_cents=405000;"
    "verdict=storage_penalty",
    "6;7;7;7;4500;9000|total_charge_cents=0;verdict=storage_normal",
    "customs-bond-utilisation|bond_cents,entry_values_cents,duty_bp,released_bp",
    "5000000;20000000,15000000,10000000;1200;2500|entries=3;entered_value_cents=45000000;"
    "gross_exposure_cents=5400000;open_exposure_cents=4050000;utilisation_pct=81.00;"
    "headroom_cents=950000;verdict=bond_adequate",
    "5000000;20000000,15000000,10000000;1200;0|verdict=bond_exceeded;headroom_cents=-400000",
    # Densities 450, 200, 300, 25: golden slots take SKUs 1 and 3.
    "warehouse-slotting-velocity|picks,cube_m3,golden_zone_slots",
    "900,600,300,100;2,3,1,4;2|golden_picks=1200;golden_pick_share_pct=63.16;"
    "golden_cube_m3=3.0000;total_cube_m3=10.0000;best_velocity_density=450.00;"
    "verdict=slotting_diffuse",
    "900,600,300,100;2,3,1,4;3|golden_picks=1800;verdict=slotting_effective",
    # Doors free at 45/50 for trucks 3/4 arriving 20/30: waits 25/20.
    "crossdock-door-schedule|arrivals_minutes,service_minutes,doors",
    "0,10,20,30;45,40,50,35;2|average_wait_minutes=11.25;max_wait_minutes=25.00;"
    "makespan_minutes=95.00;door_utilisation_pct=89.47;verdict=dock_flowing",
    "0,10,20,30;45,40,50,35;1|verdict=dock_congested",
    "pallet-load-plan|carton_weights_kg,pallet_limit_kg",
    "420,380,350,300,260,240;1000|cartons=6;pallets=3;total_carton_kg=1950.00;"
    "heaviest_pallet_kg=935.00;lightest_pallet_kg=265.00;average_pallet_kg=675.00;"
    "verdict=pallets_unbalanced",
    "milk-run-savings|direct_distances_km,loop_distance_km,cost_cents_per_km,stops",
    "40,55,30,65;210;85;4|direct_total_km=380.00;saved_km=170.00;saved_pct=44.74;"
    "direct_cost_cents=32300;loop_cost_cents=17850;saving_cents=14450;verdict=milk_run_saves",
    "40,55,30,65;400;85;4|verdict=direct_trips_better",
    "cold-chain-excursion|readings_c,threshold_c,interval_minutes",
    "4,5,9,11,7,5;8;60|excursion_readings=2;excursion_hours=2.00;peak_c=11.00;degree_hours=4.0000;"
    "verdict=cold_chain_breached",
    "4,5,6,5;8;60|verdict=cold_chain_intact;degree_hours=0.0000",
    "air-freight-chargeable-weight|pieces,length_cm,width_cm,height_cm,actual_kg_per_piece,"
    "rate_cents_per_kg",
    "40;60;40;40;11;420|volumetric_kg_per_piece=16.0000;chargeable_kg_per_piece=16.0000;"
    "chargeable_total_kg=640.0000;freight_charge_cents=268800;basis=volumetric;"
    "verdict=repack_worthwhile",
    "40;60;40;40;20;420|basis=actual;verdict=packing_density_ok",
)

LOGISTICS_REFUSALS = refusal_rows(
    "warehouse-slotting-velocity|picks=900,600,300,100;cube_m3=2,3,1,4;golden_zone_slots=5",
    "crossdock-door-schedule|arrivals_minutes=0,10,20,30;service_minutes=45,40;doors=2|"
    "length_mismatch",
    "pallet-load-plan|carton_weights_kg=1200;pallet_limit_kg=1000",
)


@calc_cases(LOGISTICS_CASES, group="planning")
def test_logistics_model_cases() -> None:
    pass


@calc_refusals(LOGISTICS_REFUSALS)
def test_logistics_model_refusals() -> None:
    pass
