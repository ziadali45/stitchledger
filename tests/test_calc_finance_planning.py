"""Exact calculator outcomes for finance and planning arithmetic."""

from __future__ import annotations

import pytest
from tests.conftest import refused_call

from stitchledger.engine import run_calc

CASES: list[tuple[str, dict[str, str], dict[str, object]]] = [
    (
        "garment-cost",
        {
            "consumption_m": "1.2",
            "fabric_price_cents_per_m": "200",
            "wastage_bp": "300",
            "trims_cents": "10",
            "smv_minutes": "12.5",
            "labour_rate_cents_per_minute": "8",
            "overhead_bp": "1000",
        },
        {"total_cost_cents": 393, "total_cost_usd": "3.93", "fabric_share_pct": "62.91"},
    ),
    (
        "cmt-vs-fob",
        {"quantity": "1000", "cmt_cents": "150", "fob_price_cents": "625", "fob_cost_cents": "393"},
        {
            "cmt_revenue_cents": 150000,
            "fob_margin_cents": 232000,
            "fob_margin_pct": "37.12",
            "better": "fob",
        },
    ),
    (
        "margin",
        {"price_cents": "625", "cost_cents": "393"},
        {"margin_cents": 232, "margin_pct": "37.12", "markup_pct": "59.03"},
    ),
    (
        "target-price",
        {"cost_cents": "400", "target_margin_bp": "2000"},
        {"price_cents": 500, "price_usd": "5.00"},
    ),
    (
        "break-even",
        {"fixed_cost_cents": "100000", "price_cents": "625", "variable_cost_cents": "425"},
        {"break_even_pieces": 500, "contribution_cents": 200},
    ),
    (
        "cost-per-minute",
        {"monthly_cost_cents": "1200000", "earned_minutes_month": "150000"},
        {"cents_per_minute": "8.0000", "usd_per_minute": "0.0800"},
    ),
    (
        "late-penalty",
        {
            "order_value_cents": "625000",
            "weeks_late": "2",
            "penalty_bp_per_week": "100",
            "cap_bp": "500",
        },
        {"penalty_cents": 12500, "penalty_usd": "125.00", "capped": False},
    ),
    (
        "invoice-discount",
        {"amount_cents": "625000", "discount_bp": "200", "days_early": "20"},
        {"discount_cents": 12500, "pay_now_cents": 612500, "annualised_rate_pct": "37.24"},
    ),
    (
        "lc-charges",
        {"amount_cents": "625000", "charge_bp": "50", "fixed_fee_cents": "2500"},
        {
            "percentage_charge_cents": 3125,
            "total_charges_cents": 5625,
            "net_received_cents": 619375,
        },
    ),
    (
        "currency-convert",
        {"amount_cents": "625000", "rate": "0.92"},
        {"converted_cents": 575000, "rounding_cents": "0.0000"},
    ),
    (
        "cost-variance",
        {
            "standard_qty": "1200",
            "actual_qty": "1236",
            "standard_price_cents": "200",
            "actual_price_cents": "210",
        },
        {
            "price_variance_cents": 12360,
            "usage_variance_cents": 7200,
            "total_variance_cents": 19560,
            "verdict": "adverse",
        },
    ),
    (
        "working-capital",
        {
            "fabric_paid_days_before_shipment": "45",
            "buyer_terms_days": "45",
            "order_value_cents": "625000",
            "annual_rate_bp": "1200",
        },
        {"cash_cycle_days": 90, "finance_cost_cents": 18494, "finance_cost_pct": "2.96"},
    ),
    (
        "milestone-split",
        {"order_value_cents": "625001", "deposit_bp": "3000", "production_bp": "4000"},
        {"deposit_cents": 187500, "production_cents": 250000, "shipment_cents": 187501},
    ),
    (
        "overhead-absorption",
        {"monthly_overhead_cents": "500000", "planned_pieces": "10000", "actual_pieces": "8000"},
        {"planned_cents_each": 50, "actual_cents_each": 63, "under_absorbed_cents": 100000},
    ),
    (
        "capacity-load",
        {"booked_minutes": "9000", "available_minutes": "12000"},
        {"load_pct": "75.00", "free_minutes": "3000.00", "verdict": "available"},
    ),
    (
        "production-days",
        {
            "quantity": "5760",
            "smv_minutes": "12.5",
            "operators": "25",
            "shift_minutes": "480",
            "efficiency_bp": "6000",
        },
        {"daily_output": "576.00", "production_days": "10.00", "whole_days": 10},
    ),
    (
        "lead-time",
        {
            "fabric_days": "45",
            "trim_days": "40",
            "production_days": "25",
            "finishing_days": "7",
            "transit_days": "30",
            "overlap_days": "10",
        },
        {"critical_path_days": 97, "material_days": 45},
    ),
    (
        "carton-count",
        {"quantity": "1000", "pieces_per_carton": "24", "carton_weight_kg": "12"},
        {"cartons": 42, "last_carton_pieces": 16, "gross_weight_kg": "504.00"},
    ),
    (
        "carton-volume",
        {
            "length_cm": "60",
            "width_cm": "40",
            "height_cm": "40",
            "cartons": "42",
            "actual_weight_kg": "504",
        },
        {"cbm_each": "0.0960", "total_cbm": "4.0320", "chargeable_weight_kg": "806.40"},
    ),
    (
        "container-fill",
        {"total_cbm": "33.85"},
        {"containers": 1, "fill_pct": "50.00", "spare_cbm": "33.85"},
    ),
    (
        "ratio-allocation",
        {"total": "1000", "weight_a": "1", "weight_b": "2", "weight_c": "1"},
        {"a": 250, "b": 500, "c": 250, "total": 1000},
    ),
    (
        "safety-stock",
        {"daily_demand_sd": "20", "lead_time_days": "9"},
        {"safety_stock_units": 99, "exact_units": "99.00"},
    ),
    (
        "reorder-point",
        {"daily_usage": "100", "lead_time_days": "7", "safety_stock": "200"},
        {"reorder_point": "900.00", "lead_time_demand": "700.00"},
    ),
    (
        "eoq",
        {
            "annual_demand": "12000",
            "order_cost_cents": "5000",
            "holding_cost_cents_per_unit_year": "120",
        },
        {"eoq_units": 1000, "orders_per_year": "12.00"},
    ),
    (
        "learning-curve",
        {"first_unit_minutes": "20", "cumulative_units": "8", "learning_rate_pct": "85"},
        {"unit_minutes": "12.2825", "improvement_pct": "38.59"},
    ),
    (
        "absenteeism-cover",
        {"operators_required": "25", "absence_bp": "800"},
        {"roster_operators": 28, "floaters": 3},
    ),
    (
        "forecast",
        {"period_1": "100", "period_2": "120", "period_3": "140"},
        {"weighted_forecast": "126.67", "simple_average": "120.00", "trend_units": "40.00"},
    ),
    (
        "seasonality",
        {"month_demand": "1500", "average_month_demand": "1000"},
        {"seasonality_index": "1.5000", "verdict": "peak"},
    ),
    (
        "slack",
        {"remaining_work_days": "20", "available_days": "25"},
        {"slack_days": 5, "verdict": "on_track", "buffer_pct": "20.00"},
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES, ids=[c[0] for c in CASES])
def test_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    calculator_exact_result = run_calc(name, params)
    for key, calculator_exact_value in expected.items():
        actual = calculator_exact_result[key]
        assert (
            str(actual) if not isinstance(calculator_exact_value, (int, bool)) else actual
        ) == calculator_exact_value, key


def test_milestone_split_always_sums_to_order_value() -> None:
    for milestone_split_total in (1, 99, 100, 625001, 999999):
        milestone_split_result = run_calc(
            "milestone-split",
            {
                "order_value_cents": str(milestone_split_total),
                "deposit_bp": "3333",
                "production_bp": "3333",
            },
        )
        parts = (
            int(milestone_split_result["deposit_cents"])
            + int(milestone_split_result["production_cents"])
            + int(milestone_split_result["shipment_cents"])
        )
        assert parts == milestone_split_total


def test_ratio_allocation_largest_remainder_sums_exactly() -> None:
    ratio_allocation_result = run_calc(
        "ratio-allocation", {"total": "100", "weight_a": "1", "weight_b": "1", "weight_c": "1"}
    )
    assert (
        int(ratio_allocation_result["a"])
        + int(ratio_allocation_result["b"])
        + int(ratio_allocation_result["c"])
        == 100
    )
    assert sorted(
        [ratio_allocation_result["a"], ratio_allocation_result["b"], ratio_allocation_result["c"]]
    ) == [33, 33, 34]
    uneven = run_calc(
        "ratio-allocation", {"total": "7", "weight_a": "2", "weight_b": "3", "weight_c": "5"}
    )
    assert int(uneven["a"]) + int(uneven["b"]) + int(uneven["c"]) == 7


def test_late_penalty_cap_binds() -> None:
    late_penalty_result = run_calc(
        "late-penalty",
        {
            "order_value_cents": "100000",
            "weeks_late": "10",
            "penalty_bp_per_week": "100",
            "cap_bp": "500",
        },
    )
    assert late_penalty_result["penalty_cents"] == 5000
    assert late_penalty_result["capped"] is True


def test_capacity_overload_and_negative_slack() -> None:
    load = run_calc("capacity-load", {"booked_minutes": "13000", "available_minutes": "12000"})
    assert load["verdict"] == "overloaded"
    assert str(load["free_minutes"]) == "-1000.00"
    slack = run_calc("slack", {"remaining_work_days": "30", "available_days": "25"})
    assert slack["slack_days"] == -5
    assert slack["verdict"] != "on_track"


def test_container_fill_rounds_up() -> None:
    container_fill_result = run_calc(
        "container-fill", {"total_cbm": "67.71", "container_cbm": "67.7"}
    )
    assert container_fill_result["containers"] == 2
    exact = run_calc("container-fill", {"total_cbm": "135.4", "container_cbm": "67.7"})
    assert exact["containers"] == 2
    assert str(exact["fill_pct"]) == "100.00"


def test_size_curve_check_variances() -> None:
    size_curve_result = run_calc(
        "size-curve-check",
        {
            "total_pieces": "1000",
            "ordered_s": "200",
            "ordered_m": "500",
            "ordered_l": "300",
            "planned_s_bp": "2500",
            "planned_m_bp": "5000",
            "planned_l_bp": "2500",
        },
    )
    rows = {row["size"]: row for row in size_curve_result["rows"]}
    assert rows["S"]["variance_pieces"] == -50
    assert rows["M"]["variance_pieces"] == 0
    assert rows["L"]["variance_pieces"] == 50
    assert str(rows["S"]["ordered_pct"]) == "20.00"


def test_finance_refusals() -> None:
    refused_call(
        run_calc,
        "break-even",
        {"fixed_cost_cents": "100", "price_cents": "100", "variable_cost_cents": "100"},
    )
    refused_call(run_calc, "target-price", {"cost_cents": "100", "target_margin_bp": "10000"})
    refused_call(
        run_calc,
        "milestone-split",
        {"order_value_cents": "100", "deposit_bp": "6000", "production_bp": "5000"},
    )
    error = refused_call(run_calc, "margin", {"price_cents": "0", "cost_cents": "100"})
    assert error.exit_code == 2
