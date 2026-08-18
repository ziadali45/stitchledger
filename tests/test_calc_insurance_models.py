"""Insurance calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

INSURANCE_CASES = calc_rows(
    "stock-cover-adequacy|insured_value,stock_value",
    "80000.00;100000.00|cover_pct=80.00;shortfall_cents=2000000;verdict=under_insured",
    "deductible-tradeoff|premium,deductible,expected_claims,average_claim",
    "10000.00;1000.00;3;5000.00|total_cost_cents=1300000;retained_cents=300000",
    "marine-premium-per-shipment|premium,shipments,shipment_value",
    "12000.00;24;50000.00|cents_per_shipment=50000;premium_share_pct=1.00",
    "expected-loss-estimate|loss_probability_bp,loss_value",
    "200;500000.00|expected_loss_cents=1000000;verdict=risk_material",
    "liability-premium-estimate|payroll,rate_per_hundred_bp",
    "1000000.00;150|premium_cents=1500000;rate_pct_of_payroll=1.50",
    "claim-recovery-net|claim_value,recovery_bp,legal_cost",
    "50000.00;8000;5000.00|recovered_cents=4000000;net_cents=3500000",
    "total-asset-cover-gap|building_value,machinery_value,stock_value,cover_limit",
    "500000.00;200000.00;100000.00;700000.00|total_asset_cents=80000000;gap_cents=10000000;"
    "verdict=cover_gap",
    "premium-to-revenue-share|premium,revenue",
    "30000.00;2000000.00|premium_share_pct=1.50;verdict=premium_burden_standard",
    "loss-ratio-estimate|claims_paid,premium",
    "80000.00;100000.00|loss_ratio_pct=80.00;verdict=loss_ratio_high",
    "business-interruption-exposure|interruption_days,daily_contribution,waiting_days",
    "45;2000.00;7|covered_days=38;exposure_cents=7600000",
    "transit-cover-cost|goods_value,transit_days,rate_bp",
    "100000.00;30;50|cover_cost_cents=50000;cost_per_day_cents=1667",
    "worker-cover-premium-total|workers,premium_per_worker",
    "200;300.00|total_premium_cents=6000000;monthly_premium_cents=500000",
)

INSURANCE_REFUSALS = refusal_rows(
    "stock-cover-adequacy|insured_value=0;stock_value=100000.00",
    "expected-loss-estimate|loss_probability_bp=200;loss_value=0",
)


@calc_cases(INSURANCE_CASES, "finance")
def test_insurance_cases() -> None:
    pass


@calc_refusals(INSURANCE_REFUSALS)
def test_insurance_refusals() -> None:
    pass
