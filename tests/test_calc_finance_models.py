"""Exact outcomes for finance-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_chargeback_reserve_net_of_disputes() -> None:
    chargeback_case = {
        "shipments": "240",
        "claim_rate_bp": "750",
        "avg_chargeback_cents": "180000",
        "dispute_success_bp": "3000",
    }
    chargeback_outcome = run_calc("chargeback-reserve", chargeback_case)
    assert str(chargeback_outcome["expected_claims"]) == "18.0000"
    assert chargeback_outcome["gross_reserve_cents"] == 3240000
    assert chargeback_outcome["dispute_recovery_cents"] == 972000
    assert chargeback_outcome["net_reserve_cents"] == 2268000
    assert str(chargeback_outcome["reserve_per_shipment_cents"]) == "9450.0000"
    assert chargeback_outcome["verdict"] == "reserve_material"
    routine_outcome = run_calc("chargeback-reserve", {**chargeback_case, "claim_rate_bp": "200"})
    assert routine_outcome["verdict"] == "reserve_routine"


def test_buyer_rebate_accrual_retroactive_vs_marginal() -> None:
    rebate_case = {
        "purchases_cents": "12500000",
        "thresholds_cents": "5000000,10000000,20000000",
        "rates_bp": "100,200,300",
    }
    rebate_outcome = run_calc("buyer-rebate-accrual", rebate_case)
    assert rebate_outcome["tier_reached_cents"] == 10000000
    assert rebate_outcome["retroactive_rate_bp"] == 200
    assert rebate_outcome["retroactive_rebate_cents"] == 250000
    assert rebate_outcome["marginal_rebate_cents"] == 100000
    assert rebate_outcome["retroactive_premium_cents"] == 150000
    assert rebate_outcome["gap_to_next_threshold_cents"] == 7500000
    assert rebate_outcome["verdict"] == "rebate_accrue"
    below_outcome = run_calc("buyer-rebate-accrual", {**rebate_case, "purchases_cents": "4000000"})
    assert below_outcome["verdict"] == "no_rebate_due"
    assert below_outcome["retroactive_rebate_cents"] == 0
    unordered_case = {**rebate_case, "thresholds_cents": "10000000,5000000,20000000"}
    assert_calc_refusal("buyer-rebate-accrual", unordered_case, "out_of_range")


def test_returns_reserve_net_of_recovery() -> None:
    returns_case = {
        "units_sold": "500000",
        "return_rate_bp": "400",
        "avg_refund_cents": "625",
        "recovery_bp": "3500",
        "handling_cents": "85",
    }
    returns_outcome = run_calc("returns-reserve", returns_case)
    assert str(returns_outcome["expected_returns"]) == "20000.0000"
    assert returns_outcome["gross_refunds_cents"] == 12500000
    assert returns_outcome["recovery_value_cents"] == 4375000
    assert returns_outcome["handling_cost_cents"] == 1700000
    assert returns_outcome["net_reserve_cents"] == 9825000
    assert str(returns_outcome["reserve_per_unit_sold_cents"]) == "19.6500"
    assert returns_outcome["verdict"] == "returns_material"
    routine_outcome = run_calc("returns-reserve", {**returns_case, "return_rate_bp": "100"})
    assert routine_outcome["verdict"] == "returns_routine"


def test_capex_depreciation_both_bases() -> None:
    capex_case = {
        "cost_cents": "12000000",
        "residual_bp": "1000",
        "life_years": "10",
        "elapsed_years": "3",
        "declining_rate_bp": "2000",
    }
    capex_outcome = run_calc("capex-depreciation-schedule", capex_case)
    assert capex_outcome["residual_cents"] == 1200000
    assert capex_outcome["annual_straight_line_cents"] == 1080000
    assert capex_outcome["straight_line_book_cents"] == 8760000
    assert capex_outcome["declining_balance_book_cents"] == 6144000
    assert capex_outcome["accumulated_straight_cents"] == 3240000
    assert capex_outcome["remaining_life_years"] == 7
    assert capex_outcome["verdict"] == "asset_in_life"
    old_outcome = run_calc("capex-depreciation-schedule", {**capex_case, "elapsed_years": "12"})
    assert old_outcome["straight_line_book_cents"] == 1200000
    assert old_outcome["declining_balance_book_cents"] == 1200000
    assert old_outcome["verdict"] == "asset_fully_depreciated"


def test_lease_liability_present_value_discounts_payments() -> None:
    lease_case = {
        "payments_cents": "12000000,12000000,12600000,12600000,13230000",
        "discount_bp": "800",
    }
    lease_outcome = run_calc("lease-liability-present-value", lease_case)
    assert lease_outcome["years"] == 5
    assert lease_outcome["total_payments_cents"] == 62430000
    assert lease_outcome["present_value_cents"] == 49666956
    assert lease_outcome["finance_charge_cents"] == 12763045
    assert lease_outcome["first_year_interest_cents"] == 3973357
    undiscounted = run_calc("lease-liability-present-value", {**lease_case, "discount_bp": "0"})
    assert undiscounted["present_value_cents"] == 62430000
    assert undiscounted["finance_charge_cents"] == 0


def test_insurance_premium_allocation_sums_to_premium() -> None:
    premium_case = {
        "premium_cents": "1000001",
        "insured_values_cents": "50000000,30000000,20000000",
    }
    premium_outcome = run_calc("insurance-premium-allocation", premium_case)
    assert premium_outcome["sites"] == 3
    assert premium_outcome["allocations_cents"] == "500001,300000,200000"
    assert premium_outcome["allocated_total_cents"] == 1000001
    assert str(premium_outcome["largest_site_share_pct"]) == "50.00"
    equal_case = {"premium_cents": "100", "insured_values_cents": "1,1,1"}
    equal_outcome = run_calc("insurance-premium-allocation", equal_case)
    assert equal_outcome["allocations_cents"] == "34,33,33"
    assert equal_outcome["allocated_total_cents"] == 100


def test_duty_deferral_benefit_net_of_fee() -> None:
    deferral_case = {
        "duty_cents": "8000000",
        "deferral_days": "45",
        "cost_of_capital_bp": "1200",
        "fee_cents": "5000",
    }
    deferral_outcome = run_calc("duty-deferral-benefit", deferral_case)
    assert deferral_outcome["gross_benefit_cents"] == 120000
    assert deferral_outcome["net_benefit_cents"] == 115000
    assert str(deferral_outcome["benefit_bp_of_duty"]) == "143.75"
    assert deferral_outcome["verdict"] == "deferral_pays"
    costly_outcome = run_calc("duty-deferral-benefit", {**deferral_case, "fee_cents": "200000"})
    assert costly_outcome["verdict"] == "deferral_costly"
    assert_calc_refusal(
        "duty-deferral-benefit", {**deferral_case, "deferral_days": "400"}, "out_of_range"
    )


def test_withholding_gross_up_uplift() -> None:
    gross_case = {"net_cents": "1000000", "withholding_bp": "1500"}
    gross_outcome = run_calc("withholding-gross-up", gross_case)
    assert gross_outcome["gross_cents"] == 1176471
    assert gross_outcome["withholding_tax_cents"] == 176471
    assert str(gross_outcome["uplift_pct"]) == "17.65"
    assert gross_outcome["verdict"] == "gross_up_material"
    routine_outcome = run_calc("withholding-gross-up", {**gross_case, "withholding_bp": "500"})
    assert routine_outcome["gross_cents"] == 1052632
    assert routine_outcome["verdict"] == "gross_up_routine"
