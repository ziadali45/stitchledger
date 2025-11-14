"""Exact outcomes for packing calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

PACKING_CASES = calc_rows(
    "mixed-carton-solver|size_a,size_b,size_c,ratio_a,ratio_b,ratio_c,pieces_per_carton",
    "250;500;250;1;2;1;24|ratio_cartons=38;total_cartons=42;solid_only_cartons=43;"
    "cartons_saved=1;part_cartons=3;fill_pct=99.21",
    "100;100;100;1;1;1;30|ratio_cartons=10;total_cartons=10;cartons_saved=2;fill_pct=100.00",
    "carton-weight-check|pieces,garment_weight_kg",
    "24;0.4|gross_weight_kg=10.100;headroom_kg=14.900;max_pieces_at_limit=61;verdict=within_limit",
    "72;0.4|gross_weight_kg=29.300;headroom_kg=-4.300;verdict=overweight",
    "container-stowage|cartons,carton_cbm,container_cbm,carton_kg,max_payload_kg",
    "1000;0.06;67;10;28000|cartons_per_container_by_volume=1116;"
    "cartons_per_container_by_weight=2800;limiting_factor=volume;containers=1;"
    "last_container_cartons=1000;last_container_fill_pct=89.61",
    "100;0.06;67;400;28000|cartons_per_container_by_weight=70;limiting_factor=weight;"
    "containers=2;last_container_cartons=30;last_container_fill_pct=42.86",
    "freight-mode-split|pieces,air_cents_per_piece,sea_cents_per_piece,air_share_bp",
    "1000;300;40;2000|air_pieces=200;sea_pieces=800;blended_cost_cents=92000;"
    "all_air_cost_cents=300000;saving_vs_all_air_cents=208000;blended_cents_per_piece=92.00",
    "333;300;40;1000|air_pieces=34;sea_pieces=299;blended_cost_cents=22160",
    "packing-labour|cartons,minutes_per_carton,packers",
    "42;6;2|total_packing_minutes=252.00;cartons_per_packer_day=80.00;elapsed_days=0.26;"
    "whole_days=1",
    "500;6;2|total_packing_minutes=3000.00;elapsed_days=3.12;whole_days=4",
    "shipment-volume-weight|pieces,pieces_per_carton,carton_cbm,garment_weight_kg",
    "1000;24;0.06;0.4|cartons=42;last_carton_pieces=16;total_cbm=2.520;net_weight_kg=400.000;"
    "density_kg_per_cbm=158.73",
)


@calc_cases(PACKING_CASES, "planning")
def test_packing_calculator_exact_outcomes() -> None:
    pass


PACKING_REFUSALS = refusal_rows(
    "mixed-carton-solver|size_a=10;size_b=10;size_c=10;ratio_a=0;ratio_b=0;ratio_c=0;"
    "pieces_per_carton=24|bad_ratio",
    "container-stowage|cartons=10;carton_cbm=100;container_cbm=67;carton_kg=10;"
    "max_payload_kg=28000|carton_exceeds_container",
    "carton-weight-check|pieces=0;garment_weight_kg=0.4",
)


@calc_refusals(PACKING_REFUSALS)
def test_packing_calculator_refusals() -> None:
    pass
