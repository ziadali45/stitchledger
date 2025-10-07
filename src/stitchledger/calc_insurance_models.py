"""Insurance arithmetic: cover, deductibles and claim exposure.

Factories insure stock, shipments and liability, then discover
gaps at claim time. These calculators state cover adequacy,
deductible trade-offs, premium allocation and expected loss so
insurance buying carries arithmetic beside the broker quote.
"""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("finance")


C.models(
    "stock-cover-adequacy|insured_value:m stock_value:m|"
    "insured_cents:positive_int:insured_value,stock_cents:positive_int:stock_value|"
    "share=Decimal(insured_cents) / stock_cents|under_insured cover_adequate share < "
    "Decimal('0.9')|cover_pct=v.quantize(share * 100);shortfall_cents=max(stock_cents - "
    "insured_cents, 0);stock_value_cents=stock_cents|Stock insurance cover share against "
    "actual stock value.~Insured over stock value states under-insurance, shortfall beside it "
    "is the average-clause exposure a fire would reveal, priced before renewal.",
    "deductible-tradeoff|premium:m deductible:m expected_claims:i average_claim:m|"
    "premium_cents:positive_int:premium,deductible_cents:positive_int:deductible,"
    "claim_count:positive_int:expected_claims,average_cents:positive_int:average_claim|"
    "retained_cents=min(deductible_cents, average_cents) * claim_count|deductible_heavy "
    "deductible_held retained_cents > premium_cents|total_cost_cents=premium_cents + "
    "retained_cents;retained_cents=retained_cents;premium_cents=premium_cents|Total insurance "
    "cost with deductible over expected claims.~Premium plus expected deductible payments "
    "states true annual cost, against average claim it shows whether a higher deductible saves "
    "money or merely shifts it.",
    "marine-premium-per-shipment|premium:m shipments:i shipment_value:m|"
    "premium_cents:positive_int:premium,shipment_count:positive_int:shipments,"
    "value_cents:positive_int:shipment_value|per_shipment=ceil(Decimal(premium_cents) / "
    "shipment_count)|premium_dear premium_standard per_shipment * 100 > value_cents|"
    "cents_per_shipment=per_shipment;premium_share_pct=v.quantize(Decimal(per_shipment) * 100 "
    "/ value_cents);shipments=shipment_count|Marine premium per shipment and as share of "
    "shipment value.~Annual premium over shipments states unit cover cost, share of shipment "
    "value beside it is the rate buyers argue over in CIF pricing, in exact cents.",
    "expected-loss-estimate|loss_probability_bp:bp loss_value:m|"
    "probability_share:bp_frac:loss_probability_bp,loss_cents:positive_int:loss_value|"
    "expected_cents=ceil(Decimal(loss_cents) * probability_share)|risk_material risk_standard "
    "expected_cents > 100000|expected_loss_cents=expected_cents;"
    "probability_pct=v.quantize(probability_share * 100);loss_value_cents=loss_cents|Expected "
    "annual loss from probability and loss value.~Probability times loss value is the "
    "actuarial centre of risk, premium beside this figure in negotiation separates insurer "
    "margin from genuine exposure.",
    "liability-premium-estimate|payroll:m rate_per_hundred_bp:bp|"
    "payroll_cents:positive_int:payroll,rate_share:bp_frac:rate_per_hundred_bp|"
    "premium_cents=ceil(Decimal(payroll_cents) * rate_share)|premium_heavy premium_standard "
    "rate_share > Decimal('0.02')|premium_cents=premium_cents;"
    "rate_pct_of_payroll=v.quantize(rate_share * 100);payroll_cents=payroll_cents|Employers "
    "liability premium from payroll at a stated rate.~Payroll times rate states premium, "
    "per-worker figure would need headcount, so payroll share is named plainly instead of "
    "inventing a denominator.",
    "claim-recovery-net|claim_value:m recovery_bp:bp legal_cost:m|"
    "claim_cents:positive_int:claim_value,recovery_share:bp_frac:recovery_bp,"
    "legal_cents:positive_int:legal_cost|recovered_cents=ceil(Decimal(claim_cents) * "
    "recovery_share)|recovery_thin recovery_held recovered_cents <= legal_cents|"
    "recovered_cents=recovered_cents;net_cents=recovered_cents - legal_cents;"
    "legal_cost_cents=legal_cents|Net claim recovery after recovery share and legal "
    "cost.~Claim times recovery share less legal cost states whether pursuing the claim pays, "
    "gross beside net keeps settlement offers comparable on one figure.",
    "total-asset-cover-gap|building_value:m machinery_value:m stock_value:m cover_limit:m|"
    "building_cents:positive_int:building_value,machinery_cents:positive_int:machinery_value,"
    "stock_cents:positive_int:stock_value,limit_cents:positive_int:cover_limit|"
    "total_cents=building_cents + machinery_cents + stock_cents|cover_gap cover_full "
    "total_cents > limit_cents|total_asset_cents=total_cents;gap_cents=max(total_cents - "
    "limit_cents, 0);cover_pct=v.quantize(Decimal(limit_cents) * 100 / total_cents)|Total "
    "asset value against a single cover limit gap.~Building, machinery and stock summed "
    "against the policy limit states the uninsured tail, component values beside the gap show "
    "which asset class drives it.",
    "premium-to-revenue-share|premium:m revenue:m|premium_cents:positive_int:premium,"
    "revenue_cents:positive_int:revenue|share=Decimal(premium_cents) / revenue_cents|"
    "premium_burden_heavy premium_burden_standard share > Decimal('0.02')|"
    "premium_share_pct=v.quantize(share * 100);premium_cents=premium_cents;"
    "revenue_cents=revenue_cents|Insurance premium as share of revenue for budget "
    "comparison.~Premium over revenue states insurance burden in margin terms, against prior "
    "years it separates rate hardening from exposure growth in the same invoice.",
    "loss-ratio-estimate|claims_paid:m premium:m|claims_cents:positive_int:claims_paid,"
    "premium_cents:positive_int:premium|ratio_share=Decimal(claims_cents) / premium_cents|"
    "loss_ratio_high loss_ratio_held ratio_share > Decimal('0.7')|"
    "loss_ratio_pct=v.quantize(ratio_share * 100);claims_paid_cents=claims_cents;"
    "premium_cents=premium_cents|Loss ratio of claims paid against premium earned.~Claims over "
    "premium is the insurer view of the account, above seventy percent renewal pricing hardens,"
    " which the verdict names before the broker meeting.",
    "business-interruption-exposure|interruption_days:i daily_contribution:m waiting_days:i|"
    "interruption_days:positive_int:interruption_days,"
    "daily_cents:positive_int:daily_contribution,waiting_days:nonnegative_int:waiting_days|"
    "covered_days=max(interruption_days - waiting_days, 0)|interruption_severe "
    "interruption_standard covered_days > 30|covered_days=covered_days;"
    "exposure_cents=covered_days * daily_cents;waiting_period_loss_cents=min(interruption_days,"
    " waiting_days) * daily_cents|Business interruption exposure after a waiting "
    "period.~Interruption days beyond waiting period times daily contribution states uninsured "
    "profit loss, waiting days beside it price the deductible nobody reads.",
    "transit-cover-cost|goods_value:m transit_days:i rate_bp:bp|"
    "goods_cents:positive_int:goods_value,transit_days:positive_int:transit_days,"
    "rate_share:bp_frac:rate_bp|cost_cents=ceil(Decimal(goods_cents) * rate_share)|"
    "transit_dear transit_standard rate_share > Decimal('0.01')|cover_cost_cents=cost_cents;"
    "cost_per_day_cents=ceil(Decimal(cost_cents) / transit_days);goods_value_cents=goods_cents|"
    "Transit insurance cost for goods over a stated journey.~Goods value times rate states "
    "cover cost, per-day figure beside it compares routing speed against insurance price on "
    "the same shipment decision.",
    "worker-cover-premium-total|workers:i premium_per_worker:m|"
    "worker_count:positive_int:workers,per_worker_cents:positive_int:premium_per_worker|"
    "total_cents=worker_count * per_worker_cents|worker_cover_dear worker_cover_standard "
    "per_worker_cents > 50000|total_premium_cents=total_cents;"
    "monthly_premium_cents=ceil(Decimal(total_cents) / 12);workers=worker_count|Total worker "
    "insurance premium from headcount and rate.~Workers times per-worker premium states the "
    "annual bill, monthly figure beside it matches payroll rhythm so cover is budgeted with "
    "wages, not discovered annually.",
)

INSURANCE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
