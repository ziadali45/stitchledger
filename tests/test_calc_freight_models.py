"""Freight calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

FREIGHT_CASES = calc_rows(
    "sea-freight-cbm-cost|cbm,rate_per_cbm,cartons",
    "28;120.00;400|total_cents=336000;cents_per_carton=840.00",
    "air-freight-premium|kg,air_rate_per_kg,sea_rate_per_kg",
    "1000;4.50;0.60|premium_cents=390000;multiple=7.50;verdict=premium_steep",
    "container-turnaround|containers,cycle_days,trips_per_month",
    "10;45;8|required_containers=12;verdict=fleet_short",
    "port-storage-cost|containers,free_days,storage_days,rate_per_day",
    "3;7;12;40.00|chargeable_days=5;total_cents=60000;verdict=storage_charged",
    "last-mile-cost|route_km,cost_per_km,cartons",
    "120;1.20;60|total_cents=14400;cents_per_carton=240.00",
    "cross-dock-throughput|cartons,dock_doors,hours",
    "960;4;8|cartons_per_door_hour=30.00;verdict=dock_held",
    "pallet-capacity-plan|cartons,cartons_per_pallet,pallets",
    "400;48;8|required_pallets=9;cartons_on_last_pallet=16;verdict=pallets_short",
    "landed-cost-buildup|value,duty_bp,freight",
    "10000.00;1200;800.00|duty_cents=120000;landed_cents=1200000;uplift_pct=20.00",
    "transit-time-estimate|distance_km,speed_kmh,handling_hours",
    "9600;40;48|transit_days=12.00;verdict=transit_standard",
    "volumetric-weight-check|kg,volume_m3,divisor",
    "800;6;6000|volumetric_kg=1000.00;chargeable_kg=1000.00;verdict=volumetric_charged",
    "carrier-reliability-score|shipments,on_time,late_days",
    "50;40;4|on_time_pct=80.00;verdict=carrier_unreliable",
    "transit-damage-cost|cartons,damage_bp,carton_value",
    "400;50;300.00|expected_damaged_cartons=2.00;expected_cost_cents=60000",
)

FREIGHT_REFUSALS = refusal_rows(
    "sea-freight-cbm-cost|cbm=0;rate_per_cbm=120.00;cartons=400",
    "cross-dock-throughput|cartons=960;dock_doors=0;hours=8",
    "carrier-reliability-score|shipments=10;on_time=12;late_days=4",
)


@calc_cases(FREIGHT_CASES, "planning")
def test_freight_cases() -> None:
    pass


@calc_refusals(FREIGHT_REFUSALS)
def test_freight_refusals() -> None:
    pass
