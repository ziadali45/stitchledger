"""Exact outcomes for cut-order planning calculators.

Hand-derived: 5,000 pieces at 600 a lay is 9 lays with a 200-piece
final lay; pattern 12 m2 in a 10 m by 1.6 m marker is 75.00%;
spreading 8 m by 50 plies at 20 m/min plus ends is 30.00 minutes.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

CUT_ORDER_CASES = [
    (
        "cut-order-plan",
        {"order_pieces": "5000", "pieces_per_lay": "600", "plies": "50"},
        {"lays_needed": 9, "total_plies": 450, "final_lay_pieces": 200},
    ),
    (
        "cut-order-plan",
        {"order_pieces": "4800", "pieces_per_lay": "600", "plies": "50"},
        {"lays_needed": 8, "final_lay_pieces": 600, "verdict": "lays_balanced"},
    ),
    (
        "marker-nesting-gap",
        {"marker_length_m": "10", "pattern_area_m2": "12", "fabric_width_m": "1.6"},
        {"marker_efficiency_pct": "75.00", "gap_area_m2": "4.00", "verdict": "marker_wasteful"},
    ),
    (
        "spreader-speed-plan",
        {"lay_length_m": "8", "plies": "50", "spreader_speed_m_per_minute": "20"},
        {"spread_metres": "400.00", "spread_minutes": "30.00", "verdict": "spreading_quick"},
    ),
    (
        "cutting-blade-life",
        {"blade_life_plies": "2000", "plies_per_day": "500", "blade_cost_cents": "12.00"},
        {"changes_per_week": "1.50", "days_per_blade": "4.00", "blade_cents_per_1000_plies": 600},
    ),
    (
        "drum-buffer-rope",
        {"bottleneck_pieces_per_day": "800", "buffer_days": "1.5", "rope_days": "3"},
        {"buffer_pieces": 1200, "wip_cap_pieces": 3600, "verdict": "bottleneck_protected"},
    ),
    (
        "wip-cap-check",
        {"wip_pieces": "6000", "throughput_pieces_per_day": "800", "max_lead_days": "5"},
        {"wip_cap_pieces": "4000", "implied_lead_days": "7.50", "verdict": "wip_over_cap"},
    ),
    (
        "wip-cap-check",
        {"wip_pieces": "3200", "throughput_pieces_per_day": "800", "max_lead_days": "5"},
        {"implied_lead_days": "4.00", "excess_pieces": "0", "verdict": "flow_capped"},
    ),
    (
        "yamazumi-balance",
        {"total_smv_minutes": "12", "operators": "20", "target_output": "800"},
        {"takt_minutes": "0.6000", "load_per_operator_minutes": "0.6000"},
    ),
    (
        "yamazumi-balance",
        {"total_smv_minutes": "15", "operators": "20", "target_output": "800"},
        {"load_per_operator_minutes": "0.7500", "verdict": "operator_overloaded"},
    ),
    (
        "operator-assignment-cost",
        {
            "operators": "20",
            "wage_per_hour": "1.50",
            "shift_hours": "8",
            "output_pieces": "800",
        },
        {"labour_cost_cents": 24000, "cost_per_piece_cents": "30.00"},
    ),
    (
        "size-ratio-fit",
        {"order_pieces": "5000", "size_share_bp": "2000", "marker_pieces": "4"},
        {"size_demand_pieces": "1000", "markers_for_size": "250.00", "verdict": "ratio_fits"},
    ),
    (
        "colourway-break-even",
        {"setup_cost": "500.00", "margin_per_piece": "0.50", "minimum_pieces": "800"},
        {"break_even_pieces": 1000, "verdict": "colourway_unviable"},
    ),
    (
        "bundle-launch-rhythm",
        {"bundles_per_day": "48", "bundle_pieces": "20"},
        {"launch_interval_minutes": "10.00", "pieces_per_day": 960, "verdict": "launch_even"},
    ),
    (
        "line-changeover-plan",
        {"changeover_minutes": "45", "changeovers": "2", "output_pieces": "800"},
        {"lost_minutes": 90, "lost_share_pct": "18.75", "pieces_forgone": 150},
    ),
]

CUT_ORDER_REFUSALS = [
    (
        "marker-nesting-gap",
        {"marker_length_m": "10", "pattern_area_m2": "20", "fabric_width_m": "1.6"},
    )
]


@calc_cases(CUT_ORDER_CASES, group="planning")
def test_cut_order_exact_outcomes() -> None:
    """Cut-order case table above carries the exact assertions."""


@calc_refusals(CUT_ORDER_REFUSALS)
def test_cut_order_refusals() -> None:
    """Cut-order refusal table above carries the typed codes."""
