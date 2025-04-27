"""Insurance calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

INSURANCE_CASES = [
    (
        "stock-cover-adequacy",
        {"insured_value": "80000.00", "stock_value": "100000.00"},
        {"cover_pct": "80.00", "shortfall_cents": 2000000, "verdict": "under_insured"},
    ),
    (
        "deductible-tradeoff",
        {
            "premium": "10000.00",
            "deductible": "1000.00",
            "expected_claims": "3",
            "average_claim": "5000.00",
        },
        {"total_cost_cents": 1300000, "retained_cents": 300000},
    ),
    (
        "marine-premium-per-shipment",
        {"premium": "12000.00", "shipments": "24", "shipment_value": "50000.00"},
        {"cents_per_shipment": 50000, "premium_share_pct": "1.00"},
    ),
    (
        "expected-loss-estimate",
        {"loss_probability_bp": "200", "loss_value": "500000.00"},
        {"expected_loss_cents": 1000000, "verdict": "risk_material"},
    ),
    (
        "liability-premium-estimate",
        {"payroll": "1000000.00", "rate_per_hundred_bp": "150"},
        {"premium_cents": 1500000, "rate_pct_of_payroll": "1.50"},
    ),
    (
        "claim-recovery-net",
        {"claim_value": "50000.00", "recovery_bp": "8000", "legal_cost": "5000.00"},
        {"recovered_cents": 4000000, "net_cents": 3500000},
    ),
]

INSURANCE_REFUSALS = [
    ("stock-cover-adequacy", {"insured_value": "0", "stock_value": "100000.00"}),
    ("expected-loss-estimate", {"loss_probability_bp": "200", "loss_value": "0"}),
]


@calc_cases(INSURANCE_CASES, "finance")
def test_insurance_cases() -> None:
    pass


@calc_refusals(INSURANCE_REFUSALS)
def test_insurance_refusals() -> None:
    pass
