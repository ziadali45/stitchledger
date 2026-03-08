"""Exact outcomes for floor-flow calculators.

Hand-derived: a 1:2:1 marker for 240/500/260 needs 260 markers and
overcuts 40 of 1,000; 180 plies at 2.5 mm under a 200 mm knife split
into three lays; a 150 m roll yields 22 lays of a 6.5 m marker.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

CUTTING_FLOW_CASES = calc_rows(
    "marker-ratio-mix-plan|s_ratio,m_ratio,l_ratio,s_qty,m_qty,l_qty",
    "1;2;1;240;500;260|markers=260;cut_m=520;overcut_pieces=40;overcut_pct=4.00;"
    "verdict=ratio_balanced",
    "1;1;1;100;100;200|markers=200;overcut_pieces=200;overcut_pct=50.00;"
    "verdict=overcut_heavy",
    "lay-height-limit|plies,ply_thickness_mm,max_height_mm,garments_per_marker",
    "180;2.5;200;12|max_plies_per_lay=80;lays_required=3;last_lay_plies=20;"
    "tallest_lay_height_mm=200.0;pieces=2160;verdict=split_lay",
    "60;2.5;200;12|lays_required=1;last_lay_plies=60;tallest_lay_height_mm=150.0;"
    "verdict=single_lay",
    "end-loss-allowance|marker_length_m,end_loss_cm,plies,garments_per_marker",
    "6.5;5;80;12|net_metres=520.00;end_loss_metres=8.00;gross_metres=528.00;"
    "loss_pct=1.52;metres_per_garment=0.5500;verdict=end_loss_held",
    "4;10;50;8|gross_metres=210.00;loss_pct=4.76;verdict=end_loss_high",
    "roll-lay-yield|roll_length_m,marker_length_m,garments_per_marker,splice_m,min_reusable_m",
    "150;6.5;12;0.1;2|lays_per_roll=22;pieces_per_roll=264;remainder_metres=4.80;"
    "utilisation_pct=95.33;verdict=remainder_reusable",
    "100;9.8;10;0.2;2|lays_per_roll=10;remainder_metres=0.00;utilisation_pct=98.00;"
    "verdict=remainder_scrap",
)

CUTTING_FLOW_REFUSALS = refusal_rows(
    "marker-ratio-mix-plan|s_ratio=0;m_ratio=2;l_ratio=1;s_qty=10;m_qty=20;l_qty=10",
    "lay-height-limit|plies=10;ply_thickness_mm=250;max_height_mm=200;"
    "garments_per_marker=12",
    "roll-lay-yield|roll_length_m=5;marker_length_m=6;garments_per_marker=12",
)


@calc_cases(CUTTING_FLOW_CASES, group="production")
def test_cutting_flow_exact_outcomes() -> None:
    """Cutting case table above carries the exact assertions."""


@calc_refusals(CUTTING_FLOW_REFUSALS)
def test_cutting_flow_refusals() -> None:
    """Cutting refusal table above carries the typed refusals."""
