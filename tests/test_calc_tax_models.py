"""Tax and asset calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

TAX_CASES = calc_rows(
    "vat-recovery-lag-cost|vat_cents,recovery_days,cost_of_capital_bp",
    "1000000;90;1200|financing_cost_cents=29590;verdict=lag_standard",
    "duty-by-origin-share|import_value,duty_bp,origin_share_bp",
    "10000.00;1200;6000|duty_cents=48000;dutiable_cents=400000",
    "straight-line-depreciation|asset_cost,life_years,residual",
    "12000.00;10;2000.00|annual_charge_cents=100000;monthly_charge_cents=8334",
    "reducing-balance-depreciation|book_value,rate_bp,years",
    "10000.00;2000;3|remaining_cents=512000;first_year_charge_cents=200000",
    "bad-debt-provision-cover|receivables,provision_bp,overdue",
    "50000.00;500;4000.00|provision_cents=250000;verdict=provision_thin",
    "royalty-withholding-cost|royalty,withholding_bp",
    "10000.00;2000|tax_cents=200000;net_cents=800000;verdict=withholding_heavy",
    "corporation-tax-estimate|profit,tax_rate_bp,losses_carried",
    "100000.00;2500;40000.00|taxable_cents=6000000;tax_cents=1500000;effective_rate_pct=15.00",
    "employer-payroll-burden|wages,employer_rate_bp",
    "50000.00;2000|burden_cents=1000000;total_cost_cents=6000000",
    "inventory-write-down|inventory,write_down_bp",
    "80000.00;1500|write_down_cents=1200000;carrying_cents=6800000",
    "loan-interest-total|loan,rate_bp,years",
    "100000.00;1000;5|interest_cents=5000000;monthly_cents=250000",
    "capital-grant-net-cost|capex,grant_bp",
    "200000.00;2500|grant_cents=5000000;net_cost_cents=15000000",
    "audit-cost-per-finding|audit_fee,findings",
    "5000.00;10|cents_per_finding=50000;verdict=audit_standard",
)

TAX_REFUSALS = refusal_rows(
    "straight-line-depreciation|asset_cost=100.00;life_years=10;residual=200.00",
    "vat-recovery-lag-cost|vat_cents=0;recovery_days=90;cost_of_capital_bp=1200",
)


@calc_cases(TAX_CASES, "finance")
def test_tax_cases() -> None:
    pass


@calc_refusals(TAX_REFUSALS)
def test_tax_refusals() -> None:
    pass
