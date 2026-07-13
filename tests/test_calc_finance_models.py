"""Exact outcomes for finance-model calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

FINANCE_CASES = calc_rows(
    "chargeback-reserve|shipments,claim_rate_bp,avg_chargeback_cents,dispute_success_bp",
    "240;750;180000;3000|expected_claims=18.0000;gross_reserve_cents=3240000;"
    "dispute_recovery_cents=972000;net_reserve_cents=2268000;reserve_per_shipment_cents=9450.0000;"
    "verdict=reserve_material",
    "240;200;180000;3000|verdict=reserve_routine",
    "buyer-rebate-accrual|purchases_cents,thresholds_cents,rates_bp",
    "12500000;5000000,10000000,20000000;100,200,300|tier_reached_cents=10000000;"
    "retroactive_rate_bp=200;retroactive_rebate_cents=250000;marginal_rebate_cents=100000;"
    "retroactive_premium_cents=150000;gap_to_next_threshold_cents=7500000;verdict=rebate_accrue",
    "4000000;5000000,10000000,20000000;100,200,300|verdict=no_rebate_due;"
    "retroactive_rebate_cents=0",
    "returns-reserve|units_sold,return_rate_bp,avg_refund_cents,recovery_bp,handling_cents",
    "500000;400;625;3500;85|expected_returns=20000.0000;gross_refunds_cents=12500000;"
    "recovery_value_cents=4375000;handling_cost_cents=1700000;net_reserve_cents=9825000;"
    "reserve_per_unit_sold_cents=19.6500;verdict=returns_material",
    "500000;100;625;3500;85|verdict=returns_routine",
    "capex-depreciation-schedule|cost_cents,residual_bp,life_years,elapsed_years,declining_rate_bp",
    "12000000;1000;10;3;2000|residual_cents=1200000;annual_straight_line_cents=1080000;"
    "straight_line_book_cents=8760000;declining_balance_book_cents=6144000;"
    "accumulated_straight_cents=3240000;remaining_life_years=7;verdict=asset_in_life",
    "12000000;1000;10;12;2000|straight_line_book_cents=1200000;"
    "declining_balance_book_cents=1200000;verdict=asset_fully_depreciated",
    "lease-liability-present-value|payments_cents,discount_bp",
    "12000000,12000000,12600000,12600000,13230000;800|years=5;total_payments_cents=62430000;"
    "present_value_cents=49666956;finance_charge_cents=12763045;first_year_interest_cents=3973357",
    "12000000,12000000,12600000,12600000,13230000;0|present_value_cents=62430000;"
    "finance_charge_cents=0",
    "insurance-premium-allocation|premium_cents,insured_values_cents",
    "1000001;50000000,30000000,20000000|sites=3;allocations_cents=500001,300000,200000;"
    "allocated_total_cents=1000001;largest_site_share_pct=50.00",
    "100;1,1,1|allocations_cents=34,33,33;allocated_total_cents=100",
    "duty-deferral-benefit|duty_cents,deferral_days,cost_of_capital_bp,fee_cents",
    "8000000;45;1200;5000|gross_benefit_cents=120000;net_benefit_cents=115000;"
    "benefit_bp_of_duty=143.75;verdict=deferral_pays",
    "8000000;45;1200;200000|verdict=deferral_costly",
    "withholding-gross-up|net_cents,withholding_bp",
    "1000000;1500|gross_cents=1176471;withholding_tax_cents=176471;uplift_pct=17.65;"
    "verdict=gross_up_material",
    "1000000;500|gross_cents=1052632;verdict=gross_up_routine",
)

FINANCE_REFUSALS = refusal_rows(
    "buyer-rebate-accrual|purchases_cents=12500000;thresholds_cents=10000000,5000000,20000000;"
    "rates_bp=100,200,300",
    "duty-deferral-benefit|duty_cents=8000000;deferral_days=400;cost_of_capital_bp=1200;"
    "fee_cents=5000",
)


@calc_cases(FINANCE_CASES, group="finance")
def test_finance_model_cases() -> None:
    pass


@calc_refusals(FINANCE_REFUSALS)
def test_finance_model_refusals() -> None:
    pass
