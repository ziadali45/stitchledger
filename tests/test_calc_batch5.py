"""Fifth calculator batch: exact values and refusals."""

from __future__ import annotations

from decimal import Decimal

import pytest

from stitchledger.engine import list_calcs, run_calc
from stitchledger.errors import StitchError


def test_registry_totals() -> None:
    assert list_calcs()["total"] == 140
    for group, total in (("production", 42), ("quality", 30), ("finance", 32), ("planning", 36)):
        assert list_calcs(group)["total"] == total


def test_production_batch() -> None:
    marker = run_calc(
        "marker-loss-cost",
        {
            "consumption_m_per_garment": "1.2",
            "actual_efficiency_bp": 8000,
            "achievable_efficiency_bp": 8500,
            "fabric_cents_per_m": 200,
            "quantity": 1000,
        },
    )
    assert marker["ideal_consumption_m"] == Decimal("1.1294")
    assert marker["waste_cost_cents"] == 14118
    bundle = run_calc(
        "bundle-size-tradeoff",
        {"handling_minutes_per_bundle": "6", "minutes_per_piece": "2", "bundle_size": 20},
    )
    assert bundle["handling_minutes_per_piece"] == Decimal("0.30")
    assert bundle["average_wait_minutes"] == Decimal("20.00")
    assert bundle["optimal_bundle_size"] == 3
    breakdown = run_calc(
        "breakdown-impact",
        {"breakdowns": 3, "mean_repair_minutes": "40", "bottleneck_pieces_per_hour": "100"},
    )
    assert breakdown["lost_pieces"] == 200
    assert breakdown["availability_pct"] == Decimal("75.00")
    assert breakdown["verdict"] == "critical"
    payback = run_calc(
        "learning-payback",
        {
            "training_cost_cents": 50000,
            "pieces_per_week": 1000,
            "efficiency_gain_bp": 1000,
            "contribution_cents_per_piece": 50,
        },
    )
    assert payback["extra_pieces_per_week"] == 100
    assert payback["payback_weeks"] == Decimal("10.00")
    with pytest.raises(StitchError):
        run_calc(
            "marker-loss-cost",
            {
                "consumption_m_per_garment": "1.2",
                "actual_efficiency_bp": 9000,
                "achievable_efficiency_bp": 8500,
                "fabric_cents_per_m": 200,
                "quantity": 1000,
            },
        )


def test_quality_batch() -> None:
    np_chart = run_calc(
        "np-chart-limits", {"subgroup_size": 100, "total_defectives": 60, "subgroups": 10}
    )
    assert np_chart["centre_line"] == Decimal("6.00")
    assert np_chart["upper_limit"] == Decimal("13.12")
    assert np_chart["lower_limit"] == Decimal("0.00")
    u_chart = run_calc(
        "u-chart-limits", {"total_defects": 90, "total_units": 1000, "sample_units": 50}
    )
    assert u_chart["defects_per_unit"] == Decimal("0.0900")
    assert u_chart["upper_limit"] == Decimal("0.2173")
    cusum = run_calc(
        "cusum-signal",
        {
            "observed_rate_pct": "3",
            "target_rate_pct": "2",
            "allowance_pct": "0.5",
            "prior_cusum": "4",
            "decision_interval": "4",
        },
    )
    assert cusum["cusum"] == Decimal("4.50")
    assert cusum["verdict"] == "signal"
    bias = run_calc(
        "measurement-bias",
        {
            "reference_value": "100",
            "mean_reading": "100.4",
            "range_reading": "0.6",
            "tolerance": "2",
        },
    )
    assert bias["bias"] == Decimal("0.4000")
    assert bias["range_pct_of_tolerance"] == Decimal("30.00")
    assert bias["verdict"] == "recalibrate"


def test_finance_batch() -> None:
    cycle = run_calc(
        "cash-conversion-cycle",
        {
            "inventory_days": 45,
            "receivable_days": 60,
            "payable_days": 30,
            "daily_cost_cents": 10000,
        },
    )
    assert cycle["cycle_days"] == 75
    assert cycle["cash_trapped_cents"] == 750000
    assert cycle["verdict"] == "cash_hungry"
    bridge = run_calc(
        "price-volume-mix",
        {
            "old_price_cents": 500,
            "new_price_cents": 550,
            "old_quantity": 1000,
            "new_quantity": 1200,
        },
    )
    assert bridge["price_effect_cents"] == 50000
    assert bridge["volume_effect_cents"] == 100000
    assert bridge["mix_effect_cents"] == 10000
    assert bridge["total_change_cents"] == 160000
    rebate = run_calc(
        "rebate-tier",
        {
            "quantity": 12000,
            "price_cents": 600,
            "tier_quantity": 10000,
            "rebate_bp": 200,
            "next_tier_quantity": 15000,
            "next_rebate_bp": 300,
        },
    )
    assert rebate["rebate_cents"] == 144000
    assert rebate["pieces_to_next_tier"] == 3000
    hedge = run_calc(
        "hedging-cost",
        {"exposure_cents": 1000000, "forward_premium_bp": 100, "adverse_move_bp": 300},
    )
    assert hedge["premium_cents"] == 10000
    assert hedge["saving_if_adverse_cents"] == 20000
    assert hedge["verdict"] == "hedge_pays"


def test_planning_batch() -> None:
    warehouse = run_calc(
        "warehouse-space", {"cartons": 1000, "cartons_per_pallet": 40, "stack_levels": 3}
    )
    assert warehouse["pallets"] == 25
    assert warehouse["floor_positions"] == 9
    assert warehouse["gross_positions_with_aisles"] == 13
    truck = run_calc(
        "truck-fill",
        {
            "cartons": 500,
            "carton_cbm": "0.06",
            "carton_kg": "12",
            "truck_cbm": "30",
            "truck_kg": "5000",
        },
    )
    assert truck["trucks"] == 2
    assert truck["binding"] == "weight"
    assert truck["last_truck_fill_pct"] == Decimal("50.00")
    slack = run_calc(
        "port-cutoff-slack",
        {
            "ready_in_hours": "10",
            "transit_hours": "6",
            "buffer_hours": "2",
            "cutoff_in_hours": "17",
        },
    )
    assert slack["slack_hours"] == Decimal("-1.00")
    assert slack["rollover_days"] == 7
    assert slack["verdict"] == "misses_cutoff"
    turns = run_calc(
        "inventory-turns",
        {"annual_cogs_cents": 12000000, "average_inventory_cents": 2000000, "target_turns": "8"},
    )
    assert turns["turns"] == Decimal("6.00")
    assert turns["days_of_stock"] == Decimal("60.83")
    assert turns["excess_cents"] == 500000
    assert turns["verdict"] == "overstocked"
