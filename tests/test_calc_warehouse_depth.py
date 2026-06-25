"""Warehouse, logistics and dispatch depth: exact list outcomes."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

WAREHOUSE_CASES = calc_rows( "bin-slot-utilisation|slot_capacities,slot_used",
    "100,50,80,40;90,50,20,0|slots=4;capacity_units=270;used_units=160;"
    "free_units=110;fill_pct=59.26;full_slots=1;empty_slots=1;"
    "largest_free_slot=60;verdict=slots_roomy",
    "100,100;95,90|fill_pct=92.50;full_slots=0;verdict=slots_saturated",
    "pick-face-days-cover|pick_quantities,daily_picks,min_cover_days",
    "100,30,200;20,20,25;2|faces=3;total_pick_quantity=330;"
    "shortest_cover_days=1.50;mean_cover_days=4.83;faces_below_minimum=1;"
    "aggregate_cover_days=5.08;verdict=pick_faces_short",
    "200,300;20,25;2|shortest_cover_days=10.00;faces_below_minimum=0;"
    "verdict=pick_faces_covered",
    "putaway-backlog-age|backlog_units,backlog_age_days,putaway_per_day",
    "100,50,200;1,5,2;120|lots=3;backlog_units=350;weighted_age_days=2.14;"
    "oldest_lot_age_days=5;units_aged_3_days=50;aged_share_pct=14.29;"
    "days_to_clear=2.92;verdict=putaway_backlog_building",
    "100;0;200|weighted_age_days=0.00;days_to_clear=0.50;"
    "verdict=putaway_backlog_current",
    "cycle-count-variance|counted_quantities,book_quantities",
    "100,48,200,75;100,50,190,75|skus=4;net_variance_units=8;"
    "gross_variance_units=12;gross_variance_pct=2.89;exact_match_skus=2;"
    "record_accuracy_pct=50.00;over_count_skus=1;under_count_skus=1;"
    "verdict=count_unreliable",
    "100,50;100,50|gross_variance_units=0;record_accuracy_pct=100.00;"
    "verdict=count_accurate",
    "rack-bay-load-profile|bay_loads_kg,bay_limit_kg",
    "800,1200,950,600;1000|bays=4;total_load_kg=3550.00;"
    "mean_load_kg=887.50;heaviest_bay_kg=1200.00;overloaded_bays=1;"
    "overload_kg=200.00;thinnest_headroom_kg=-200.00;"
    "mean_utilisation_pct=88.75;verdict=bays_overloaded",
    "500,600;1000|overloaded_bays=0;thinnest_headroom_kg=400.00;"
    "verdict=bays_within_limit",
    "trim-bin-replenishment-wave|bin_levels,reorder_points,pack_sizes",
    "10,100,0,45;50,80,30,45;25,10,20,15|bins=4;bins_below_reorder=2;"
    "shortfall_units=70;packs_to_order=4;ordered_units=90;"
    "pack_rounding_units=20;empty_bins=1;verdict=replenishment_wave_large",
    "100,90;50,80;25,10|bins_below_reorder=0;packs_to_order=0;"
    "verdict=replenishment_none_due",
)

WAREHOUSE_REFUSALS = refusal_rows(
    "bin-slot-utilisation|slot_capacities=100,50;slot_used=90|length_mismatch",
    "bin-slot-utilisation|slot_capacities=100;slot_used=120",
    "pick-face-days-cover|pick_quantities=100;daily_picks=0;min_cover_days=2",
    "putaway-backlog-age|backlog_units=0;backlog_age_days=1;putaway_per_day=10",
    "cycle-count-variance|counted_quantities=0;book_quantities=0",
    "rack-bay-load-profile|bay_loads_kg=800;bay_limit_kg=0",
    "trim-bin-replenishment-wave|bin_levels=10;reorder_points=50;pack_sizes=0",
)


@calc_cases(WAREHOUSE_CASES, group="planning")
def test_warehouse_depth_cases() -> None:
    pass


@calc_refusals(WAREHOUSE_REFUSALS)
def test_warehouse_depth_refusals() -> None:
    pass

WAREHOUSE_MORE_CASES = calc_rows(
    "carton-staging-dwell|carton_quantities,dwell_days,dwell_limit_days",
    "40,30,50;2,9,4;7|lots=3;staged_cartons=120;weighted_dwell_days=4.58;"
    "longest_dwell_days=9;cartons_past_limit=30;past_limit_share_pct=25.00;"
    "carton_days=550;verdict=staging_blocked",
    "40,30;1,3;7|cartons_past_limit=0;verdict=staging_flowing",
    "finished-goods-dwell|finished_quantities,finished_age_days",
    "1000,500,300;2,20,10|lots=3;finished_pieces=1800;"
    "weighted_age_days=8.33;oldest_lot_age_days=20;pieces_over_14_days=500;"
    "over_14_share_pct=27.78;fresh_pieces=1000;verdict=finished_stock_ageing",
    "1000;2|pieces_over_14_days=0;verdict=finished_stock_fresh",
    "warehouse-door-queue|arrivals_per_hour,doors,service_minutes_per_vehicle",
    "4,9,12,6;3;20|hours=4;total_vehicles=31;"
    "capacity_vehicles_per_hour=9.00;peak_hour_vehicles=12;peak_hour=3;"
    "peak_utilisation_pct=133.33;mean_utilisation_pct=86.11;"
    "hours_over_capacity=1;verdict=doors_queued",
    "2,3;3;20|peak_utilisation_pct=33.33;verdict=doors_clear",
    "stock-location-fragmentation|sku_locations",
    "1,3,1,4,2,1|skus=6;total_locations=12;mean_locations_per_sku=2.00;"
    "fragmented_skus=3;fragmented_share_pct=50.00;extra_locations=6;"
    "most_locations_one_sku=4;verdict=locations_fragmented",
    "1,1,1|fragmented_skus=0;extra_locations=0;verdict=locations_single",
    "roll-pick-travel-distance|aisle_positions",
    "10,40,15,35,20|picks=5;stated_travel_positions=90;"
    "sorted_travel_positions=30;saving_positions=60;saving_pct=66.67;"
    "direction_changes=3;verdict=pick_order_wasteful",
    "10,15,20,35|stated_travel_positions=25;saving_positions=0;"
    "verdict=pick_order_sequenced",
    "remnant-bin-consolidation|remnant_metres,bin_capacity_m",
    "12,3,8,2,15;20|remnants=5;total_metres=40.00;"
    "bins_at_perfect_packing=2;bin_fill_pct=100.00;small_remnants=2;"
    "small_remnant_metres=5.00;small_share_pct=12.50;largest_remnant_m=15.00;"
    "verdict=remnants_consolidatable",
    "18,19;20|bins_at_perfect_packing=2;small_remnants=0;"
    "verdict=remnants_bin_sized",
)

WAREHOUSE_MORE_REFUSALS = refusal_rows(
    "carton-staging-dwell|carton_quantities=0;dwell_days=2;dwell_limit_days=7",
    "finished-goods-dwell|finished_quantities=100;finished_age_days=2,3"
    "|length_mismatch",
    "warehouse-door-queue|arrivals_per_hour=4;doors=0;service_minutes_per_vehicle=20",
    "stock-location-fragmentation|sku_locations=1,0",
    "roll-pick-travel-distance|aisle_positions=10",
    "remnant-bin-consolidation|remnant_metres=12;bin_capacity_m=0",
)


@calc_cases(WAREHOUSE_MORE_CASES, group="planning")
def test_warehouse_depth_more_cases() -> None:
    pass


@calc_refusals(WAREHOUSE_MORE_REFUSALS)
def test_warehouse_depth_more_refusals() -> None:
    pass
