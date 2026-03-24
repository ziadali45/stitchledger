"""Commercial-depth calculators: LC, freight, margin, terms, FX.

Expected values are hand-computed exact cents: confirmation
quarters round up, usance discounts on a 360-day bank year, and
basis-point answers round half-up at exact halves.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

LC_FREIGHT_CASES = calc_rows(
    "lc-confirmation-fee|lc_amount,confirm_bp,validity_days,minimum_fee",
    # 91 days is two quarters at 0.80% of 100000.00 = 800.00 each.
    "100000;80;91;250|quarters_charged=2;quarterly_fee_cents=80000;"
    "confirmation_fee_cents=160000;effective_bp=160;verdict=confirmation_standard",
    # Minimum fee binds: one quarter at 0.10% of 10000.00 is 10.00.
    "10000;10;30;250|quarters_charged=1;confirmation_fee_cents=25000;verdict=confirmation_standard",
    "lc-amendment-cost|amendments,fee_each,lc_amount,increase_bp",
    # 3 x 75.00 flat plus 0.50% of 100000.00; 72.5bp rounds half-up.
    "3;75;100000;50|flat_fees_cents=22500;increase_charge_cents=50000;"
    "total_amendment_cents=72500;cost_bp=73;verdict=amendments_routine",
    "lc-usance-discount|face_value,usance_days,discount_bp,acceptance_fee",
    # 50000.00 at 6% for 90/360 = 750.00 discount, less 100.00 fee.
    "50000;90;600;100|discount_cents=75000;net_proceeds_cents=4915000;"
    "effective_annual_pct=6.00;verdict=usance_standard",
    "lc-discrepancy-waiver-cost|invoice_value,waiver_fee,delay_days,capital_bp",
    # Delay: 40000.00 x 12% x 21/365 = 276.17, plus 85.00 waiver fee.
    "40000;85;21;1200|delay_cost_cents=27617;total_discrepancy_cents=36117;"
    "cost_pct=0.90;verdict=waiver_material",
    "lc-partial-shipment-cover|lc_amount,shipped_value,tolerance_bp",
    "100000;102000;500|drawing_ceiling_cents=10500000;headroom_cents=300000;"
    "utilisation_pct=102.00;verdict=cover_within",
    "100000;106000;500|headroom_cents=-100000;verdict=cover_exceeded",
    "freight-consolidation-saving|shipments,rate_each,consolidated_rate,handling",
    "4;1800;5200;300|separate_freight_cents=720000;consolidated_cents=550000;"
    "saving_cents=170000;saving_pct=23.61;verdict=consolidate",
    "freight-insurance-premium|cargo_value,premium_bp,deductible_bp,claim_prob_bp",
    # Premium 0.35% of 80000.00; deductible 800.00 at 2% claim chance.
    "80000;35;100;200|premium_cents=28000;deductible_cents=80000;"
    "expected_uncovered_cents=1600;total_cover_cost_cents=29600;verdict=cover_standard",
    "freight-currency-adjustment|base_freight,caf_bp,baf_bp",
    "6000;800;1200|surcharge_cents=120000;adjusted_freight_cents=720000;"
    "surcharge_pct=20.00;verdict=surcharges_heavy",
    "freight-rate-escalation|rate,escalation_bp,months,cap_bp",
    # 2% monthly for 6 months compounds past the 10% cap.
    "5000;200;6;1000|escalated_rate_cents=550000;increase_pct=10.00;"
    "verdict=escalation_capped",
    "5000;100;3;0|escalated_rate_cents=515151;increase_pct=3.03;verdict=escalation_open",
)


@calc_cases(LC_FREIGHT_CASES, group="finance")
def test_lc_freight_models() -> None:
    """Declared rows above carry the exact expectations."""


LC_FREIGHT_REFUSALS = refusal_rows(
    "lc-confirmation-fee|lc_amount=0;confirm_bp=80;validity_days=90",
    "lc-usance-discount|face_value=50000;usance_days=0;discount_bp=600",
    "freight-consolidation-saving|shipments=0;rate_each=1800;consolidated_rate=5200;handling=300",
)


@calc_refusals(LC_FREIGHT_REFUSALS)
def test_lc_freight_refusals() -> None:
    """Non-positive amounts and periods refuse typed."""
