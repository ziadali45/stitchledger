"""Exact calculator outcomes for finance and planning arithmetic."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

from stitchledger.engine import run_calc

FINANCE_CASES = calc_rows(
    "garment-cost|consumption_m,fabric_price_cents_per_m,wastage_bp,trims_cents,smv_minutes,"
    "labour_rate_cents_per_minute,overhead_bp",
    "1.2;200;300;10;12.5;8;1000|total_cost_cents=393;total_cost_usd=3.93;fabric_share_pct=62.91",
    "cmt-vs-fob|quantity,cmt_cents,fob_price_cents,fob_cost_cents",
    "1000;150;625;393|cmt_revenue_cents=150000;fob_margin_cents=232000;fob_margin_pct=37.12;"
    "better=fob",
    "margin|price_cents,cost_cents",
    "625;393|margin_cents=232;margin_pct=37.12;markup_pct=59.03",
    "target-price|cost_cents,target_margin_bp",
    "400;2000|price_cents=500;price_usd=5.00",
    "break-even|fixed_cost_cents,price_cents,variable_cost_cents",
    "100000;625;425|break_even_pieces=500;contribution_cents=200",
    "cost-per-minute|monthly_cost_cents,earned_minutes_month",
    "1200000;150000|cents_per_minute=8.0000;usd_per_minute=0.0800",
    "late-penalty|order_value_cents,weeks_late,penalty_bp_per_week,cap_bp",
    "625000;2;100;500|penalty_cents=12500;penalty_usd=125.00;capped=False",
    "invoice-discount|amount_cents,discount_bp,days_early",
    "625000;200;20|discount_cents=12500;pay_now_cents=612500;annualised_rate_pct=37.24",
    "lc-charges|amount_cents,charge_bp,fixed_fee_cents",
    "625000;50;2500|percentage_charge_cents=3125;total_charges_cents=5625;"
    "net_received_cents=619375",
    "currency-convert|amount_cents,rate",
    "625000;0.92|converted_cents=575000;rounding_cents=0.0000",
    "cost-variance|standard_qty,actual_qty,standard_price_cents,actual_price_cents",
    "1200;1236;200;210|price_variance_cents=12360;usage_variance_cents=7200;"
    "total_variance_cents=19560;verdict=adverse",
    "working-capital|fabric_paid_days_before_shipment,buyer_terms_days,order_value_cents,"
    "annual_rate_bp",
    "45;45;625000;1200|cash_cycle_days=90;finance_cost_cents=18494;finance_cost_pct=2.96",
    "milestone-split|order_value_cents,deposit_bp,production_bp",
    "625001;3000;4000|deposit_cents=187500;production_cents=250000;shipment_cents=187501",
    "overhead-absorption|monthly_overhead_cents,planned_pieces,actual_pieces",
    "500000;10000;8000|planned_cents_each=50;actual_cents_each=63;under_absorbed_cents=100000",
    "capacity-load|booked_minutes,available_minutes",
    "9000;12000|load_pct=75.00;free_minutes=3000.00;verdict=available",
    "production-days|quantity,smv_minutes,operators,shift_minutes,efficiency_bp",
    "5760;12.5;25;480;6000|daily_output=576.00;production_days=10.00;whole_days=10",
    "lead-time|fabric_days,trim_days,production_days,finishing_days,transit_days,overlap_days",
    "45;40;25;7;30;10|critical_path_days=97;material_days=45",
    "carton-count|quantity,pieces_per_carton,carton_weight_kg",
    "1000;24;12|cartons=42;last_carton_pieces=16;gross_weight_kg=504.00",
    "carton-volume|length_cm,width_cm,height_cm,cartons,actual_weight_kg",
    "60;40;40;42;504|cbm_each=0.0960;total_cbm=4.0320;chargeable_weight_kg=806.40",
    "container-fill|total_cbm",
    "33.85|containers=1;fill_pct=50.00;spare_cbm=33.85",
    "ratio-allocation|total,weight_a,weight_b,weight_c",
    "1000;1;2;1|a=250;b=500;c=250;total=1000",
    "safety-stock|daily_demand_sd,lead_time_days",
    "20;9|safety_stock_units=99;exact_units=99.00",
    "reorder-point|daily_usage,lead_time_days,safety_stock",
    "100;7;200|reorder_point=900.00;lead_time_demand=700.00",
    "eoq|annual_demand,order_cost_cents,holding_cost_cents_per_unit_year",
    "12000;5000;120|eoq_units=1000;orders_per_year=12.00",
    "learning-curve|first_unit_minutes,cumulative_units,learning_rate_pct",
    "20;8;85|unit_minutes=12.2825;improvement_pct=38.59",
    "absenteeism-cover|operators_required,absence_bp",
    "25;800|roster_operators=28;floaters=3",
    "forecast|period_1,period_2,period_3",
    "100;120;140|weighted_forecast=126.67;simple_average=120.00;trend_units=40.00",
    "seasonality|month_demand,average_month_demand",
    "1500;1000|seasonality_index=1.5000;verdict=peak",
    "slack|remaining_work_days,available_days",
    "20;25|slack_days=5;verdict=on_track;buffer_pct=20.00",
)


@calc_cases(FINANCE_CASES)
def test_calculator_exact_outcomes() -> None:
    pass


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


FINANCE_REFUSALS = refusal_rows(
    "break-even|fixed_cost_cents=100;price_cents=100;variable_cost_cents=100|no_contribution",
    "target-price|cost_cents=100;target_margin_bp=10000",
    "milestone-split|order_value_cents=100;deposit_bp=6000;production_bp=5000",
    "margin|price_cents=0;cost_cents=100",
)


@calc_refusals(FINANCE_REFUSALS)
def test_finance_refusals() -> None:
    pass
