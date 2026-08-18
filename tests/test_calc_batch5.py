"""Fifth calculator batch: exact values and refusals."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

BATCH5_CASES = calc_rows(
    "marker-loss-cost|consumption_m_per_garment,actual_efficiency_bp,achievable_efficiency_bp,"
    "fabric_cents_per_m,quantity",
    "1.2;8000;8500;200;1000|ideal_consumption_m=1.1294;waste_cost_cents=14118",
    "bundle-size-tradeoff|handling_minutes_per_bundle,minutes_per_piece,bundle_size",
    "6;2;20|handling_minutes_per_piece=0.30;average_wait_minutes=20.00;optimal_bundle_size=3",
    "breakdown-impact|breakdowns,mean_repair_minutes,bottleneck_pieces_per_hour",
    "3;40;100|lost_pieces=200;availability_pct=75.00;verdict=critical",
    "learning-payback|training_cost_cents,pieces_per_week,efficiency_gain_bp,"
    "contribution_cents_per_piece",
    "50000;1000;1000;50|extra_pieces_per_week=100;payback_weeks=10.00",
    "np-chart-limits|subgroup_size,total_defectives,subgroups",
    "100;60;10|centre_line=6.00;upper_limit=13.12;lower_limit=0.00",
    "u-chart-limits|total_defects,total_units,sample_units",
    "90;1000;50|defects_per_unit=0.0900;upper_limit=0.2173",
    "cusum-signal|observed_rate_pct,target_rate_pct,allowance_pct,prior_cusum,decision_interval",
    "3;2;0.5;4;4|cusum=4.50;verdict=signal",
    "measurement-bias|reference_value,mean_reading,range_reading,tolerance",
    "100;100.4;0.6;2|bias=0.4000;range_pct_of_tolerance=30.00;verdict=recalibrate",
    "cash-conversion-cycle|inventory_days,receivable_days,payable_days,daily_cost_cents",
    "45;60;30;10000|cycle_days=75;cash_trapped_cents=750000;verdict=cash_hungry",
    "price-volume-mix|old_price_cents,new_price_cents,old_quantity,new_quantity",
    "500;550;1000;1200|price_effect_cents=50000;volume_effect_cents=100000;mix_effect_cents=10000;"
    "total_change_cents=160000",
    "rebate-tier|quantity,price_cents,tier_quantity,rebate_bp,next_tier_quantity,next_rebate_bp",
    "12000;600;10000;200;15000;300|rebate_cents=144000;pieces_to_next_tier=3000",
    "hedging-cost|exposure_cents,forward_premium_bp,adverse_move_bp",
    "1000000;100;300|premium_cents=10000;saving_if_adverse_cents=20000;verdict=hedge_pays",
    "warehouse-space|cartons,cartons_per_pallet,stack_levels",
    "1000;40;3|pallets=25;floor_positions=9;gross_positions_with_aisles=13",
    "truck-fill|cartons,carton_cbm,carton_kg,truck_cbm,truck_kg",
    "500;0.06;12;30;5000|trucks=2;binding=weight;last_truck_fill_pct=50.00",
    "port-cutoff-slack|ready_in_hours,transit_hours,buffer_hours,cutoff_in_hours",
    "10;6;2;17|slack_hours=-1.00;rollover_days=7;verdict=misses_cutoff",
    "inventory-turns|annual_cogs_cents,average_inventory_cents,target_turns",
    "12000000;2000000;8|turns=6.00;days_of_stock=60.83;excess_cents=500000;verdict=overstocked",
)


@calc_cases(BATCH5_CASES)
def test_batch5_cases() -> None:
    pass


BATCH5_REFUSALS = refusal_rows(
    "marker-loss-cost|consumption_m_per_garment=1.2;actual_efficiency_bp=9000;"
    "achievable_efficiency_bp=8500;fabric_cents_per_m=200;quantity=1000|out_of_range",
)


@calc_refusals(BATCH5_REFUSALS)
def test_batch5_refusals() -> None:
    pass
