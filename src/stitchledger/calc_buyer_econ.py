"""Buyer-economics arithmetic: discount terms, credit cover, investment.

Early-payment discounts priced as an annual rate, credit insurance
against expected loss, forward premium annualised, and machine
investment or lease judged by discounted cash flow at a stated rate.
Money stays in exact cents; rates are basis points.
"""

from __future__ import annotations

from stitchledger.engine import calcs_from, model_rows

_BUYER_ECON_ROWS_1 = model_rows(
    "finance",
    "credit-insurance-cost|exposure_cents:i premium_bp:bp expected_loss_bp:bp "
    "deductible_bp:bp=0|exposure:positive_int+dec:exposure_cents,"
    "premium_rate:bp_frac:premium_bp,loss_rate:bp_frac:expected_loss_bp,"
    "deductible_rate:bp_frac:deductible_bp|premium=exposure * premium_rate;"
    "expected_loss=exposure * loss_rate;deductible=exposure * deductible_rate;"
    "recovery=max(expected_loss - deductible, Decimal(0));net_cost=premium - recovery|"
    "='worth_it' if recovery > premium else 'premium_exceeds_expected_recovery'|"
    "premium_cents=v.quantize(premium, '1');expected_loss_cents=v.quantize(expected_loss, '1');"
    "deductible_cents=v.quantize(deductible, '1');"
    "expected_recovery_cents=v.quantize(recovery, '1');"
    "net_cost_cents=v.quantize(net_cost, '1')|"
    "Credit insurance premium against expected loss net of deductible.",
    "npv-machine|cost_cents:i annual_saving_cents:i years:i discount_bp:bp=1000 "
    "salvage_cents:i=0|cost:positive_int+dec:cost_cents,"
    "saving:positive_int+dec:annual_saving_cents,years:positive_int:years,"
    "discount_bp:integer:discount_bp,salvage:integer+dec:salvage_cents|"
    "rate=Decimal(discount_bp) / 10000;"
    "factor=Decimal(years) if rate == 0 else (1 - (1 + rate) ** -years) / rate;"
    "pv_savings=saving * factor;"
    "pv_salvage=salvage / (1 + rate) ** years if rate else salvage;"
    "npv=pv_savings + pv_salvage - cost|='invest' if npv > 0 else 'reject'|"
    "pv_savings_cents=v.quantize(pv_savings, '1');pv_salvage_cents=v.quantize(pv_salvage, '1');"
    "npv_cents=v.quantize(npv, '1');payback_years=v.quantize(cost / saving, '0.01')|"
    "Machine investment NPV from annual savings and salvage.",
    "lease-vs-buy|price_cents:i lease_cents_per_year:i years:i discount_bp:bp=1000 "
    "maintenance_cents_per_year:i=0 salvage_cents:i=0|"
    "price:positive_int+dec:price_cents,lease:positive_int+dec:lease_cents_per_year,"
    "years:positive_int:years,discount_bp:integer:discount_bp,"
    "maintenance:integer+dec:maintenance_cents_per_year,salvage:integer+dec:salvage_cents|"
    "rate=Decimal(discount_bp) / 10000;"
    "factor=Decimal(years) if rate == 0 else (1 - (1 + rate) ** -years) / rate;"
    "pv_lease=lease * factor;"
    "pv_salvage=salvage / (1 + rate) ** years if rate else salvage;"
    "pv_buy=price + maintenance * factor - pv_salvage|-|"
    "pv_lease_cents=v.quantize(pv_lease, '1');pv_buy_cents=v.quantize(pv_buy, '1');"
    "saving_cents=v.quantize(abs(pv_lease - pv_buy), '1');"
    "cheaper='lease' if pv_lease < pv_buy else 'buy' if pv_buy < pv_lease else 'equal'|"
    "Present cost of leasing versus buying with maintenance/salvage.",
    "concentration-hhi|share_a_bp:bp share_b_bp:bp share_c_bp:bp=0|"
    "share_a:integer:share_a_bp,share_b:integer:share_b_bp,share_c:integer:share_c_bp|"
    "!2:share_over_100:buyer shares exceed 10000 basis points in total::"
    "share_a + share_b + share_c > 10000;"
    "hhi=(Decimal(share_a) / 100) ** 2 + (Decimal(share_b) / 100) ** 2 + "
    "(Decimal(share_c) / 100) ** 2|-|hhi=v.quantize(hhi, '1');"
    "residual_share_bp=10000 - share_a - share_b - share_c;"
    "band='high' if hhi >= 2500 else 'moderate' if hhi >= 1500 else 'unconcentrated';"
    "basis='top_three_shares_residual_fragmented'|"
    "Herfindahl concentration of the three largest buyer shares.",
    "fx-forward-points|spot_rate forward_rate tenor_days:i=90|spot:positive:spot_rate,"
    "forward:positive:forward_rate,tenor:positive_int:tenor_days|premium_pct=(forward / spot - "
    "1) * Decimal(365) / Decimal(tenor) * 100;direction='premium' if forward > spot else "
    "'discount' if forward < spot else 'flat'|-|forward_points=v.quantize((forward - spot) * "
    "10000, '0.01');annualised_premium_pct=v.quantize(premium_pct, '0.0001');direction|Forward "
    "premium or discount annualised over the tenor..",
    "dynamic-discount-apr|discount_bp:bp pay_days:i=10 net_days:i=60|"
    "discount:bp_frac:discount_bp,pay_days:positive_int:pay_days,"
    "net_days:positive_int:net_days|!2:zero_discount:discount_bp must be above zero:discount "
    "== 0;!2:bad_terms:net_days must exceed pay_days:net_days <= pay_days;apr=discount / (1 - "
    "discount) * Decimal(365) / Decimal(net_days - pay_days) * 100|take_discount "
    "compare_with_borrowing_rate apr > 20|discount_pct=v.quantize(discount * 100);"
    "days_accelerated=net_days - pay_days;apr_pct=v.quantize(apr)|Annualised cost of forgoing "
    "an early-payment discount..",
)

BUYER_ECON_CALCS = calcs_from(__name__) + _BUYER_ECON_ROWS_1
