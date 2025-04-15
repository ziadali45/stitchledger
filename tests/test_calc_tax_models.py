"""Tax and asset calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

TAX_CASES = [
    (
        "vat-recovery-lag-cost",
        {"vat_cents": "1000000", "recovery_days": "90", "cost_of_capital_bp": "1200"},
        {"financing_cost_cents": 29590, "verdict": "lag_standard"},
    ),
    (
        "duty-by-origin-share",
        {"import_value": "10000.00", "duty_bp": "1200", "origin_share_bp": "6000"},
        {"duty_cents": 48000, "dutiable_cents": 400000},
    ),
    (
        "straight-line-depreciation",
        {"asset_cost": "12000.00", "life_years": "10", "residual": "2000.00"},
        {"annual_charge_cents": 100000, "monthly_charge_cents": 8334},
    ),
    (
        "reducing-balance-depreciation",
        {"book_value": "10000.00", "rate_bp": "2000", "years": "3"},
        {"remaining_cents": 512000, "first_year_charge_cents": 200000},
    ),
    (
        "bad-debt-provision-cover",
        {"receivables": "50000.00", "provision_bp": "500", "overdue": "4000.00"},
        {"provision_cents": 250000, "verdict": "provision_thin"},
    ),
    (
        "royalty-withholding-cost",
        {"royalty": "10000.00", "withholding_bp": "2000"},
        {"tax_cents": 200000, "net_cents": 800000, "verdict": "withholding_heavy"},
    ),
]

TAX_REFUSALS = [
    (
        "straight-line-depreciation",
        {"asset_cost": "100.00", "life_years": "10", "residual": "200.00"},
    ),
    (
        "vat-recovery-lag-cost",
        {"vat_cents": "0", "recovery_days": "90", "cost_of_capital_bp": "1200"},
    ),
]


@calc_cases(TAX_CASES, "finance")
def test_tax_cases() -> None:
    pass


@calc_refusals(TAX_REFUSALS)
def test_tax_refusals() -> None:
    pass
