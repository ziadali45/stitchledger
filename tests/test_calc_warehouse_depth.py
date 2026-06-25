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
