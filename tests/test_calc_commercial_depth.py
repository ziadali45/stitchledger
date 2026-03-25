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

MARGIN_TERMS_CASES = calc_rows(
    "contribution-after-chargebacks|price,cost,chargeback_bp,units",
    # 3% of 6.25 is 18.75c; contribution 175c - 18.75c = 156.25c.
    "6.25;4.50;300;1000|chargeback_per_unit_cents=19;contribution_per_unit_cents=156;"
    "total_contribution_cents=156250;net_margin_pct=25.00;verdict=contribution_positive",
    "mix-margin-variance|planned_units,actual_units,planned_margin,actual_margin",
    # Volume +200 x 1.75; rate 1200 x -0.25; net +50.00 favourable.
    "1000;1200;1.75;1.50|volume_variance_cents=35000;rate_variance_cents=-30000;"
    "total_variance_cents=5000;verdict=margin_favourable",
    "markdown-recovery-margin|stock_units,cost,full_price,markdown_bp,sellthrough_bp",
    # 40% off 8.00 is 4.80; 400 of 500 sold recovers 1920.00 of 2250.00.
    "500;4.50;8.00;4000;8000|markdown_price_cents=480;recovered_cents=192000;"
    "stock_cost_cents=225000;recovery_pct=85.33;verdict=markdown_short",
    "target-contribution-price|variable_cost,fixed_cost,units,target_bp",
    # Full cost 4.50 + 2.00 fixed spread; /0.8 for 20% contribution.
    "4.50;2000;1000;2000|full_cost_cents=650;required_price_cents=813;"
    "contribution_cents=163;verdict=price_reachable",
    "deposit-opportunity-cost|order_value,deposit_bp,days_held,capital_bp",
    "100000;3000;60;1200|deposit_cents=3000000;opportunity_cost_cents=59179;"
    "cost_pct_of_order=0.59;balance_on_shipment_cents=7000000;verdict=deposit_standard",
    "milestone-cash-gap|production_cost,milestones_received,gap_days,capital_bp",
    "80000;50000;45;1200|cash_gap_cents=3000000;finance_cost_cents=44384;"
    "cover_pct=62.50;verdict=cash_gap_open",
    "80000;90000;45;1200|cash_gap_cents=0;finance_cost_cents=0;verdict=milestones_cover",
    "payment-extension-price|amount,extra_days,capital_bp",
    "50000;60;1200|uplift_cents=98631;extended_price_cents=5098631;"
    "uplift_pct=1.97;verdict=extension_standard",
    "retention-release-value|contract_value,retention_bp,months_held,capital_bp",
    "200000;500;6;1200|retention_cents=1000000;carrying_cost_cents=60000;"
    "net_release_value_cents=940000;verdict=retention_standard",
)


@calc_cases(MARGIN_TERMS_CASES, group="finance")
def test_margin_terms_models() -> None:
    """Declared rows above carry the exact expectations."""


MARGIN_TERMS_REFUSALS = refusal_rows(
    "target-contribution-price|variable_cost=4.50;fixed_cost=2000;units=1000;target_bp=10000",
    "contribution-after-chargebacks|price=0;cost=4.50;chargeback_bp=300;units=1000",
)


@calc_refusals(MARGIN_TERMS_REFUSALS)
def test_margin_terms_refusals() -> None:
    """A 100% target share and a zero price refuse typed."""

FX_COMMERCIAL_CASES = calc_rows(
    "fx-exposure-at-risk|exposure,shock_bp,hedged_bp",
    # 40% unhedged of 200000.00 at a 5% shock loses 4000.00.
    "200000;500;6000|unhedged_cents=8000000;loss_at_shock_cents=400000;"
    "loss_pct_of_exposure=2.00;verdict=fx_at_risk",
    "fx-rate-sensitivity|receivable,rate_move_bp,margin",
    # 3% of 100000.00 is 3000.00 against 2500.00 margin; wipeout 250bp.
    "100000;300;2500|delta_cents=300000;margin_after_cents=-50000;"
    "wipeout_move_bp=250;verdict=margin_wiped",
    "fx-hedge-roll-cost|notional,forward_points_bp,rolls,fee_each",
    "100000;40;3;50|per_roll_cents=45000;total_roll_cost_cents=135000;"
    "annualised_bp=135;verdict=hedge_roll_standard",
    "currency-mix-exposure|usd_value,eur_value,gbp_value,eur_rate,gbp_rate",
    # 50000 + 20000x1.08 + 10000x1.27 = 84300.00 converted.
    "50000;20000;10000;1.08;1.27|total_usd_cents=8430000;eur_usd_cents=2160000;"
    "gbp_usd_cents=1270000;usd_share_pct=59.31;eur_share_pct=25.62;verdict=mix_spread",
    "commission-on-collected|invoiced,collected_bp,commission_bp,clawback_bp",
    # 85% collected at 3% less 10% clawback earns 2295.00 of 3000.00.
    "100000;8500;300;1000|collected_cents=8500000;earned_commission_cents=229500;"
    "shortfall_cents=70500;verdict=commission_at_risk",
    "credit-limit-utilisation|credit_limit,outstanding,proposed,overdue",
    "150000;90000;40000;10000|utilisation_pct=86.67;headroom_cents=2000000;"
    "overdue_share_pct=7.69;verdict=within_limit",
    "150000;90000;70000;0|utilisation_pct=106.67;headroom_cents=-1000000;verdict=over_limit",
    "volume-tier-unit-price|base_price,units,tier_units,discount_bp",
    # First 1000 at 6.25, next 500 at 5.9375: total 9218.75.
    "6.25;1500;1000;500|tier_price_cents=593;total_cents=921875;"
    "blended_unit_cents=614.58;saving_cents=15625;verdict=tier_reached",
    "buyer-concentration-margin|buyer_sales,total_sales,buyer_margin_bp,other_margin_bp",
    # 40% at 8% plus 60% at 15% blends to 12.20% of 1000000.00.
    "400000;1000000;800;1500|buyer_share_pct=40.00;blended_margin_cents=12200000;"
    "blended_margin_pct=12.20;margin_lost_if_buyer_exits_cents=3200000;"
    "verdict=concentration_ok",
)


@calc_cases(FX_COMMERCIAL_CASES, group="finance")
def test_fx_commercial_models() -> None:
    """Declared rows above carry the exact expectations."""


FX_COMMERCIAL_REFUSALS = refusal_rows(
    "buyer-concentration-margin|buyer_sales=2000;total_sales=1000;"
    "buyer_margin_bp=800;other_margin_bp=1500",
    "currency-mix-exposure|usd_value=0;eur_value=0;gbp_value=0;eur_rate=1.08;gbp_rate=1.27",
)


@calc_refusals(FX_COMMERCIAL_REFUSALS)
def test_fx_commercial_refusals() -> None:
    """Impossible shares and empty mixes refuse typed."""
