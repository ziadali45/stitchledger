"""Costing arithmetic in exact cents and Decimal quantities."""

from __future__ import annotations

from stitchledger.calc_buyer_econ import BUYER_ECON_CALCS
from stitchledger.calc_cash import CASH_CALCS
from stitchledger.calc_channel_models import CHANNEL_MODEL_CALCS, RANGE_MODEL_CALCS
from stitchledger.calc_commercial_depth_models import (
    FX_COMMERCIAL_MODEL_CALCS,
    LC_FREIGHT_MODEL_CALCS,
    MARGIN_TERMS_MODEL_CALCS,
)
from stitchledger.calc_commercial_models import COMMERCIAL_MODEL_CALCS
from stitchledger.calc_finance_models import FINANCE_MODEL_CALCS
from stitchledger.calc_order_depth import ORDER_DEPTH_CALCS
from stitchledger.calc_order_ladders import ORDER_LADDER_CALCS
from stitchledger.calc_outsourcing import OUTSOURCING_CALCS
from stitchledger.calc_trade import TRADE_CALCS
from stitchledger.calc_trade_finance_models import TAX_MODEL_CALCS, TRADE_FINANCE_MODEL_CALCS
from stitchledger.calc_trade_risk import TRADE_RISK_CALCS
from stitchledger.calc_working_capital_models import (
    INSURANCE_MODEL_CALCS,
    WORKING_CAPITAL_MODEL_CALCS,
)
from stitchledger.engine import calcs_from, model_rows

_FINANCE_ROWS_1 = model_rows(
    "finance",
    "garment-cost|consumption_m fabric_price_cents_per_m:i wastage_bp:bp=300 trims_cents:i "
    "smv_minutes labour_rate_cents_per_minute:i overhead_bp:bp=1000|"
    "consumption:decimal:consumption_m,fabric_price:integer+dec:fabric_price_cents_per_m,"
    "wastage:bp_frac:wastage_bp,trims:integer+dec:trims_cents,smv:decimal:smv_minutes,"
    "labour_rate:integer+dec:labour_rate_cents_per_minute,overhead:bp_frac:overhead_bp|"
    "fabric=consumption * fabric_price * (1 + wastage);labour=smv * labour_rate;"
    "subtotal=fabric + trims + labour;overhead_amt=subtotal * overhead;"
    "total=subtotal + overhead_amt|-|fabric_cents=ceil(fabric);trims_cents=int(trims);"
    "labour_cents=ceil(labour);overhead_cents=ceil(overhead_amt);total_cost_cents=ceil(total);"
    "total_cost_usd=v.format_money(ceil(total));"
    "fabric_share_pct=pct(fabric, total) if total else Decimal(0)|"
    "Full FOB cost per garment from fabric, trims, labour and overhead.",
    "cmt-vs-fob|quantity:i cmt_cents:i fob_price_cents:i fob_cost_cents:i|"
    "qty:integer+dec:quantity,cmt_rate:integer+dec:cmt_cents,"
    "fob_price:integer+dec:fob_price_cents,fob_cost_rate:integer+dec:fob_cost_cents|"
    "cmt=cmt_rate * qty;fob_revenue=fob_price * qty;fob_cost=fob_cost_rate * qty|-|"
    "cmt_revenue_cents=int(cmt);fob_revenue_cents=int(fob_revenue);"
    "fob_margin_cents=int(fob_revenue - fob_cost);"
    "fob_margin_pct=pct(fob_revenue - fob_cost, fob_revenue) if fob_revenue else Decimal(0);"
    "better='fob' if fob_revenue - fob_cost > cmt else 'cmt'|"
    "Compare CMT charge against full-package margin on the same order.",
    "break-even|fixed_cost_cents:i price_cents:i variable_cost_cents:i|"
    "fixed:integer+dec:fixed_cost_cents,price:integer+dec:price_cents,"
    "variable:integer+dec:variable_cost_cents|contribution=price - variable;"
    "!2:no_contribution:price must exceed variable cost per garment::contribution <= 0|-|"
    "break_even_pieces=ceil(fixed / contribution);contribution_cents=int(contribution)|"
    "Pieces to cover fixed cost.",
    "late-penalty|order_value_cents:i weeks_late penalty_bp_per_week:bp cap_bp:bp=0|"
    "order_value:integer+dec:order_value_cents,weeks:decimal:weeks_late,"
    "penalty_rate:bp_frac:penalty_bp_per_week,cap_rate:bp_frac:cap_bp|"
    "penalty=order_value * penalty_rate * weeks;cap=order_value * cap_rate;"
    "charged=min(penalty, cap) if cap else penalty|-|penalty_cents=ceil(charged);"
    "penalty_usd=v.format_money(ceil(charged));capped=bool(cap and penalty > cap)|"
    "Buyer late-delivery penalty: basis points of order value per week.",
    "lc-charges|amount_cents:i charge_bp:bp fixed_fee_cents:i=0|"
    "amount:integer+dec:amount_cents,charge:bp_frac:charge_bp,"
    "fixed_fee:integer+dec:fixed_fee_cents|pct_charge=amount * charge;"
    "total=pct_charge + fixed_fee|-|percentage_charge_cents=ceil(pct_charge);"
    "total_charges_cents=ceil(total);net_received_cents=int(amount - ceil(total))|"
    "Letter-of-credit bank charges: percentage plus fixed fees.",
    "cost-variance|standard_qty actual_qty standard_price_cents:i actual_price_cents:i|"
    "std_qty:decimal:standard_qty,act_qty:decimal:actual_qty,"
    "std_price:integer+dec:standard_price_cents,act_price:integer+dec:actual_price_cents|"
    "price_var=(act_price - std_price) * act_qty;usage_var=(act_qty - std_qty) * std_price|"
    "adverse favourable price_var + usage_var > 0|price_variance_cents=ceil(price_var);"
    "usage_variance_cents=ceil(usage_var);total_variance_cents=ceil(price_var + usage_var)|"
    "Actual versus standard cost split into price and usage variance.",
    "milestone-split|order_value_cents:i deposit_bp:bp production_bp:bp|"
    "total:integer:order_value_cents,deposit_bp:integer:deposit_bp,"
    "production_bp:integer:production_bp|"
    "!2:out_of_range:milestone shares exceed 100 percent::deposit_bp + production_bp > 10000;"
    "deposit=total * deposit_bp // 10000;production=total * production_bp // 10000|-|"
    "deposit_cents=deposit;production_cents=production;"
    "shipment_cents=total - deposit - production|"
    "Split an order value into deposit/production/shipment milestones.",
    "invoice-discount|amount_cents:i discount_bp:bp days_early:i|days_early:integer:days_early,"
    "amount_cents:integer:amount_cents,discount_bp:bp_frac:discount_bp|"
    "invoice_discount_amount=Decimal(amount_cents);discount=invoice_discount_amount * "
    "discount_bp;annualised=discount / (invoice_discount_amount - discount) * 365 / days_early "
    "* 100 if days_early and invoice_discount_amount > discount else Decimal(0)|-|"
    "discount_cents=ceil(discount);pay_now_cents=int(invoice_discount_amount - ceil(discount));"
    "annualised_rate_pct=v.quantize(annualised)|Early-payment discount versus waiting for full "
    "terms.",
)


_FINANCE_ROWS_2 = model_rows(
    "finance",
    "margin|price_cents:i cost_cents:i|price:positive_int+dec:price_cents,"
    "cost:integer+dec:cost_cents|-|-|margin_cents=int(price - cost);margin_pct=pct(price - "
    "cost, price);markup_pct=pct(price - cost, cost) if cost else Decimal(0)|Margin and markup "
    "percent..",
    "target-price|cost_cents:i target_margin_bp:bp|cost:integer+dec:cost_cents,"
    "target_bp:integer+dec:target_margin_bp|!2:out_of_range:target margin must be below 100 "
    "percent::target_bp >= 10000;price=cost / (1 - target_bp / 10000)|-|"
    "price_cents=ceil(price);price_usd=v.format_money(ceil(price))|Price needed for a target "
    "margin on known cost..",
    "cost-per-minute|monthly_cost_cents:i earned_minutes_month|"
    "monthly:integer+dec:monthly_cost_cents,minutes:positive:earned_minutes_month|"
    "cost_per_rate=monthly / minutes|-|cents_per_minute=v.quantize(cost_per_rate, '0.0001');"
    "usd_per_minute=v.quantize(cost_per_rate / 100, '0.0001')|Factory cost of one standard "
    "minute from monthly overhead and output..",
    "currency-convert|amount_cents:i rate|currency_convert_amount:integer+dec:amount_cents,"
    "currency_convert_rate:positive:rate|converted=currency_convert_amount * "
    "currency_convert_rate|-|converted_cents=ceil(converted);exact_cents=v.quantize(converted, "
    "'0.0001');rounding_cents=v.quantize(Decimal(ceil(converted)) - converted, '0.0001')|"
    "Convert cents at an exact declared rate, refusing silent rounding loss..",
    "working-capital|fabric_paid_days_before_shipment:i buyer_terms_days:i order_value_cents:i "
    "annual_rate_bp:bp|fabric_days:integer:fabric_paid_days_before_shipment,"
    "terms:integer:buyer_terms_days,order_value:integer+dec:order_value_cents,"
    "annual_bp:bp_frac:annual_rate_bp|working_capital_days=fabric_days + terms;"
    "finance=order_value * annual_bp * Decimal(working_capital_days) / 365|-|"
    "cash_cycle_days=working_capital_days;finance_cost_cents=ceil(finance);"
    "finance_cost_pct=pct(finance, order_value) if order_value else Decimal(0)|Cash tied up "
    "between paying for fabric and buyer payment..",
    "overhead-absorption|monthly_overhead_cents:i planned_pieces:i actual_pieces:i|"
    "overhead:integer+dec:monthly_overhead_cents,planned:integer+dec:planned_pieces,"
    "actual:integer+dec:actual_pieces|!2:out_of_range:planned and actual pieces must be "
    "positive::planned <= 0 or actual <= 0|-|planned_cents_each=ceil(overhead / planned);"
    "actual_cents_each=ceil(overhead / actual);under_absorbed_cents=ceil(overhead - overhead / "
    "planned * actual)|Overhead absorbed per garment at planned versus actual output..",
    "quote-price|cost_cents:i margin_bp:bp commission_bp:bp=0|cost:integer+dec:cost_cents,"
    "margin_bp:integer+dec:margin_bp,commission_bp:integer+dec:commission_bp|"
    "!2:out_of_range:margin plus commission must stay below 100%::margin_bp + commission_bp >= "
    "10000;price=cost / (1 - (margin_bp + commission_bp) / 10000);price_cents=ceil(price)|-|"
    "cost_cents=int(cost);price_cents;price_usd=v.format_money(price_cents);"
    "margin_cents=ceil(price * margin_bp / 10000);commission_cents=ceil(price * commission_bp "
    "/ 10000)|Quote price from cost with margin on price and agent commission..",
    "payment-terms-cost|amount_cents:i terms_days:i annual_rate_bp:bp|"
    "payment_terms_amount:integer+dec:amount_cents,payment_terms_days:integer:terms_days,"
    "rate_bp:integer+dec:annual_rate_bp|cost=payment_terms_amount * rate_bp / 10000 * "
    "Decimal(payment_terms_days) / Decimal(365)|-|amount_cents=int(payment_terms_amount);"
    "terms_days=payment_terms_days;financing_cost_cents=ceil(cost);"
    "effective_price_cents=int(payment_terms_amount) - ceil(cost);cost_pct=pct(cost, "
    "payment_terms_amount) if payment_terms_amount else Decimal(0)|Financing cost of buyer "
    "payment terms at an annual rate..",
)

FINANCE_CALCS = (
    calcs_from(__name__)
    + _FINANCE_ROWS_1
    + _FINANCE_ROWS_2
    + CASH_CALCS
    + COMMERCIAL_MODEL_CALCS
    + TRADE_CALCS
    + BUYER_ECON_CALCS
    + OUTSOURCING_CALCS
    + TRADE_RISK_CALCS
    + FINANCE_MODEL_CALCS
    + RANGE_MODEL_CALCS
    + CHANNEL_MODEL_CALCS
    + TRADE_FINANCE_MODEL_CALCS
    + WORKING_CAPITAL_MODEL_CALCS
    + TAX_MODEL_CALCS
    + INSURANCE_MODEL_CALCS
    + LC_FREIGHT_MODEL_CALCS
    + MARGIN_TERMS_MODEL_CALCS
    + FX_COMMERCIAL_MODEL_CALCS
    + ORDER_DEPTH_CALCS
    + ORDER_LADDER_CALCS
)
