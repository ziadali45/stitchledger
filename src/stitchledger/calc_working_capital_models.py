"""Working-capital arithmetic: receivables, payables and stock days.

Garment factories fund fabric months before buyers pay. These
calculators state days sales outstanding, payables days, stock
turnover, early-payment discount value, overdraft cost and credit
insurance premium so cash tied in the cycle is a managed figure.
"""

from __future__ import annotations

from stitchledger.engine import calcs_from, model_rows

_WORKING_CAPITAL_MODELS_MODELS_1 = model_rows("finance",
    "term-loan-payment|principal:m rate_bp:bp months:i|"
    "principal:positive_int:principal,annual_rate:bp_frac:rate_bp,"
    "months:positive_int:months|monthly_rate=annual_rate / 12;"
    "factor=(1 + monthly_rate) ** months;"
    "payment=ceil(principal / months) if monthly_rate == 0"
    " else ceil(principal * monthly_rate * factor / (factor - 1));"
    "total=payment * months|debt_dear debt_standard annual_rate > Decimal('0.15')|"
    "monthly_payment_cents=payment;total_paid_cents=total;"
    "total_interest_cents=total - principal|Level monthly payment on a term loan "
    "at a stated rate.~Annuity payment from principal, monthly rate and term is "
    "the debt-service figure cash planning must carry; total interest states the "
    "price of the machine money.",
    "bad-debt-provision|receivables:m overdue:m provision_bp:bp|"
    "receivables_cents:positive_int:receivables,overdue_cents:positive_int:overdue,"
    "provision_share:bp_frac:provision_bp|!2:out_of_range:overdue cannot exceed "
    "receivables:overdue:overdue_cents > receivables_cents;"
    "provision_cents=ceil(Decimal(overdue_cents) * provision_share)|provision_heavy "
    "provision_light provision_cents > receivables_cents // 20|provision_cents;"
    "overdue_share_pct=v.quantize(Decimal(overdue_cents) * 100 / receivables_cents);"
    "net_receivables_cents=receivables_cents - provision_cents|Bad-debt provision on overdue "
    "receivables at a stated rate.",
    "receivables-days-sales|receivables:m annual_sales:m terms_days:i|"
    "receivables_cents:positive_int:receivables,sales_cents:positive_int:annual_sales,"
    "terms_days:positive_int:terms_days|days_outstanding=Decimal(receivables_cents) * 365 / "
    "sales_cents|collections_slow collections_held days_outstanding > terms_days|"
    "days_outstanding=v.quantize(days_outstanding);terms_days;"
    "excess_days=v.quantize(days_outstanding - terms_days)|Days sales outstanding against "
    "stated buyer payment terms.~Receivables over annual sales times 365 is how long cash "
    "waits after shipment, against terms it states whether buyers pay late or terms themselves "
    "are the funding gap.",
    "payables-days-cost|payables:m annual_purchases:m terms_days:i|"
    "payables_cents:positive_int:payables,purchases_cents:positive_int:annual_purchases,"
    "terms_days:positive_int:terms_days|days_outstanding=Decimal(payables_cents) * 365 / "
    "purchases_cents|payables_stretched payables_held days_outstanding > terms_days|"
    "days_outstanding=v.quantize(days_outstanding);terms_days;"
    "supplier_funding_cents=payables_cents|Days payables outstanding against supplier payment "
    "terms.~Payables over annual purchases times 365 is supplier funding the factory actually "
    "takes, beyond terms it is borrowed goodwill that fabric suppliers price back in.",
    "inventory-turnover-value|inventory_value:m annual_cost:m|"
    "inventory_cents:positive_int:inventory_value,cost_cents:positive_int:annual_cost|"
    "turns=Decimal(cost_cents) / inventory_cents;days_of_stock=Decimal(365) / turns|"
    "stock_heavy stock_lean days_of_stock > 90|turns_per_year=v.quantize(turns);"
    "days_of_stock=v.quantize(days_of_stock);inventory_cents|Inventory turnover and days of "
    "stock at annual cost rate.~Annual cost over stock value is turns per year, days of stock "
    "is the cash sitting in fabric and trims stated as time, which is how the warehouse feels "
    "it.",
    "early-payment-discount|invoice:m discount_bp:bp days_early:i annual_rate_bp:bp|"
    "invoice_cents:positive_int:invoice,discount_share:bp_frac:discount_bp,"
    "days_early:positive_int:days_early,annual_rate:bp_frac:annual_rate_bp|"
    "discount_cents=ceil(Decimal(invoice_cents) * discount_share);"
    "borrowing_saved=ceil(Decimal(invoice_cents) * annual_rate * days_early / 365)|"
    "discount_worth_taking discount_thin discount_cents > borrowing_saved|discount_cents;"
    "borrowing_saved_cents=borrowing_saved;net_gain_cents=discount_cents - borrowing_saved|"
    "Early-payment discount value against borrowing cost saved.~Discount for paying early is "
    "worth taking when its annualised rate beats the borrowing rate, both figures together "
    "stop treasury habit deciding by default.",
    "credit-insurance-premium|insured_sales:m premium_bp:bp cover_bp:bp|"
    "sales_cents:positive_int:insured_sales,premium_share:bp_frac:premium_bp,"
    "cover_share:bp_frac:cover_bp|premium_cents=ceil(Decimal(sales_cents) * premium_share)|"
    "cover_partial cover_full cover_share < Decimal('0.9')|premium_cents;"
    "covered_cents=ceil(Decimal(sales_cents) * cover_share);uncovered_cents=sales_cents - "
    "ceil(Decimal(sales_cents) * cover_share)|Credit insurance premium and covered share of "
    "insured sales.~Premium rate on insured sales with the cover share states what "
    "buyer-default protection costs and what it actually pays when a buyer fails mid-season.",
    "growth-funding-need|sales:m gross_margin_bp:bp working_capital_bp:bp|"
    "sales_cents:positive_int:sales,margin_share:bp_frac:gross_margin_bp,"
    "capital_share:bp_frac:working_capital_bp|margin_cents=ceil(Decimal(sales_cents) * "
    "margin_share);capital_cents=ceil(Decimal(sales_cents) * capital_share)|growth_hungry "
    "growth_funded capital_cents > margin_cents|gross_margin_cents=margin_cents;"
    "working_capital_cents=capital_cents;funding_gap_cents=capital_cents - margin_cents|"
    "Working capital absorbed by sales growth at stated intensity.~Growth consumes cash in "
    "receivables and stock before margin arrives, capital absorbed against gross margin states "
    "whether growth funds itself or needs the overdraft.",
    "cash-runway-months|cash:m monthly_burn:m|cash_cents:positive_int:cash,"
    "burn_cents:positive_int:monthly_burn|runway=Decimal(cash_cents) / burn_cents|runway_short "
    "runway_held runway < 3|runway_months=v.quantize(runway);runway_weeks=v.quantize(runway * "
    "Decimal('4.33'));cash_cents|Cash runway in months at the stated monthly burn.~Cash over "
    "burn is how long the factory operates without new money, under three months every "
    "decision becomes a treasury decision, which the verdict names plainly.",
    "stock-obsolescence-charge|stock_value:m obsolescence_bp:bp months:i|"
    "stock_cents:positive_int:stock_value,charge_share:bp_frac:obsolescence_bp,"
    "month_count:positive_int:months|annual_charge=ceil(Decimal(stock_cents) * charge_share);"
    "period_charge=ceil(Decimal(annual_charge) * month_count / 12)|write_down_heavy "
    "write_down_standard charge_share > Decimal('0.1')|annual_charge_cents=annual_charge;"
    "period_charge_cents=period_charge;net_stock_cents=stock_cents - period_charge|"
    "Obsolescence charge on stock held over stated months.~Slow fabric and trims lose value "
    "with age, charge rate over the holding period states the write-down the accounts must "
    "take before the stock is counted at hope value.",
    "receivables-funding-cost|sales:m collection_days:i cost_of_capital_bp:bp|"
    "sales_cents:positive_int:sales,collection_days:positive_int:collection_days,"
    "capital_rate:bp_frac:cost_of_capital_bp|carried_cents=ceil(Decimal(sales_cents) * "
    "collection_days / 365);funding_cents=ceil(Decimal(carried_cents) * capital_rate)|"
    "terms_dear terms_standard collection_days > 90|carried_cents;"
    "funding_cost_cents=funding_cents;funding_pct_of_sales=v.quantize(Decimal(funding_cents) * "
    "100 / sales_cents, '0.0001')|Funding cost of carrying receivables for collection "
    "days.~Sales carried for collection days at the cost of capital is the price of buyer "
    "terms, per garment order it belongs in the price negotiation, not in year-end interest "
    "surprise.",
    "overdraft-utilisation-cost|limit:m drawn:m rate_bp:bp days:i|"
    "limit_cents:positive_int:limit,drawn_cents:positive_int:drawn,rate_share:bp_frac:rate_bp,"
    "day_count:positive_int:days|!2:out_of_range:drawn cannot exceed limit:drawn:drawn_cents > "
    "limit_cents;interest_cents=ceil(Decimal(drawn_cents) * rate_share * day_count / 365);"
    "utilisation=Decimal(drawn_cents) / limit_cents|headroom_thin headroom_held utilisation > "
    "Decimal('0.85')|utilisation_pct=v.quantize(utilisation * 100);interest_cents;"
    "headroom_cents=limit_cents - drawn_cents|Overdraft utilisation share and interest for "
    "stated days.~Drawn against limit is headroom, interest for the days drawn is the price of "
    "the funding gap, stated before the bank statement explains it.",
)

WORKING_CAPITAL_MODEL_CALCS = (
    calcs_from(__name__) +
    _WORKING_CAPITAL_MODELS_MODELS_1
)

INSURANCE_MODEL_CALCS = model_rows("finance",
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
