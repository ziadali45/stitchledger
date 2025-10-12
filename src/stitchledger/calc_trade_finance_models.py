"""Trade-finance arithmetic: supply-chain finance, tariffs and VAT.

Export orders are financed, tariffed and taxed before they are
sewn. These calculators state the cost of paying suppliers early
through a bank, the margin a tariff preference actually leaves,
bonded-warehouse duty deferral and the cash trapped in VAT timing.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
from stitchledger.errors import out_of_range

C = grouped("finance")


@C("advance:m royalty_bp:bp sales_value:m")
def royalty_advance_recoupment(values: Values) -> CalcResult:
    """Royalty advance recouped from sales at the stated royalty rate.

    A licence advance is earned back royalty by royalty; sales
    needed to recoup against actual sales state whether the licence
    is an asset or a sunk cost at season end.
    """
    advance_cents = values.positive_int("advance")
    royalty_rate = values.bp_frac("royalty_bp")
    sales_cents = values.integer("sales_value")
    if royalty_rate <= 0:
        raise out_of_range("royalty_bp must be positive", field="royalty_bp")
    earned = Decimal(sales_cents) * royalty_rate
    return "advance_recouped" if earned >= advance_cents else "advance_outstanding", {
        "royalty_earned_cents": ceil(earned),
        "sales_to_recoup_cents": ceil(Decimal(advance_cents) / royalty_rate),
        "unrecouped_cents": max(advance_cents - ceil(earned), 0),
    }


@C("exposure:m hedged:m hedge_cost_bp:bp")
def fx_hedge_coverage(values: Values) -> CalcResult:
    """Currency exposure covered by hedging and the cost of cover.

    Orders priced in foreign currency carry exchange risk until
    payment; hedged share and hedge cost state how much margin is
    insured and how much still moves with the rate.
    """
    exposure_cents = values.positive_int("exposure")
    hedged_cents = values.integer("hedged")
    hedge_cost_rate = values.bp_frac("hedge_cost_bp")
    if hedged_cents > exposure_cents:
        raise out_of_range("hedged cannot exceed the exposure", field="hedged")
    coverage = Decimal(hedged_cents) / exposure_cents
    return "fully_hedged" if coverage >= Decimal("0.9") else "exposure_open", {
        "coverage_pct": v.quantize(coverage * 100),
        "unhedged_cents": exposure_cents - hedged_cents,
        "hedge_cost_cents": ceil(Decimal(hedged_cents) * hedge_cost_rate),
    }


C.models(
    "supply-chain-finance-cost|invoice_value:m annual_rate_bp:bp days_early:i|"
    "invoice_cents:positive_int:invoice_value,annual_rate:bp_frac:annual_rate_bp,"
    "days_early:positive_int:days_early|discount=Decimal(invoice_cents) * annual_rate * "
    "days_early / 365|finance_expensive finance_cheap annual_rate > Decimal('0.12')|"
    "discount_cents=ceil(discount);supplier_receives_cents=invoice_cents - ceil(discount);"
    "effective_annual_pct=v.quantize(annual_rate * 100)|Cost of paying a supplier early "
    "through supply-chain finance.~The bank pays the supplier now and the buyer settles later, "
    "the discount for the days early is the price of the supplier's cash flow, compared "
    "against the buyer's own cost of capital.",
    "tariff-preference-margin|fob_value:m standard_duty_bp:bp preference_duty_bp:bp "
    "compliance_cost:m|fob_cents:positive_int:fob_value,standard_duty:bp_frac:standard_duty_bp,"
    "preference_duty:bp_frac:preference_duty_bp,compliance_cents:integer:compliance_cost|"
    "duty_saved=Decimal(fob_cents) * (standard_duty - preference_duty);net_saved=duty_saved - "
    "compliance_cents|preference_pays ship_standard_duty net_saved > 0|"
    "duty_saved_cents=ceil(duty_saved);net_saved_cents=ceil(net_saved);"
    "preference_duty_cents=ceil(Decimal(fob_cents) * preference_duty)|Duty saved by a tariff "
    "preference net of compliance cost.~Preferential origin saves duty only if the saving "
    "exceeds the cost of proving origin, net margin per shipment is the decision to claim the "
    "preference or ship under standard duty.",
    "bonded-warehouse-saving|goods_value:m duty_bp:bp storage_days:i capital_rate_bp:bp|"
    "goods_cents:positive_int:goods_value,duty_rate:bp_frac:duty_bp,"
    "storage_days:positive_int:storage_days,capital_rate:bp_frac:capital_rate_bp|"
    "duty_cents=Decimal(goods_cents) * duty_rate;saving=duty_cents * capital_rate * "
    "storage_days / 365|bond_pays bond_marginal saving > duty_cents / 100|"
    "duty_deferred_cents=ceil(duty_cents);capital_saving_cents=ceil(saving);"
    "saving_per_day_cents=v.quantize(saving / storage_days)|Duty deferral saving from holding "
    "goods in a bonded warehouse.~Duty is paid when goods leave bond, not when they arrive, "
    "the capital saved over the storage days is the warehouse rent the deferral can afford "
    "before it stops paying.",
    "vat-recovery-timing|vat_paid:m recovery_days:i capital_rate_bp:bp|"
    "vat_cents:positive_int:vat_paid,recovery_days:positive_int:recovery_days,"
    "capital_rate:bp_frac:capital_rate_bp|timing_cost=Decimal(vat_cents) * capital_rate * "
    "recovery_days / 365|vat_cash_trap vat_recovers recovery_days > 90|"
    "timing_cost_cents=ceil(timing_cost);vat_trapped_cents=vat_cents;"
    "cost_per_day_cents=v.quantize(timing_cost / recovery_days)|Cash cost of VAT paid now and "
    "recovered after stated days.~Input VAT is cash out long before the refund lands, the "
    "capital cost over the recovery lag is a real margin line on export orders priced as if "
    "tax were neutral.",
    "transfer-pricing-margin|transfer_price:m market_price:m units:i tolerance_bp:bp=500|"
    "transfer_cents:positive_int:transfer_price,market_cents:positive_int:market_price,"
    "unit_count:positive_int:units,tolerance:bp_frac:tolerance_bp|"
    "deviation=Decimal(transfer_cents - market_cents) / market_cents|adjustment_risk "
    "arms_length abs(deviation) > tolerance|deviation_pct=v.quantize(deviation * 100);"
    "exposure_cents=abs(transfer_cents - market_cents) * unit_count;"
    "deviation_per_unit_cents=transfer_cents - market_cents|Transfer price deviation from the "
    "arm's-length market price.~Related-party prices must sit near the market price tax "
    "authorities accept, deviation beyond tolerance across the units shipped is the adjustment "
    "exposure stated in cents.",
    "tooling-amortisation|tooling_cost:m garments:i margin_per_garment:m|"
    "tooling_cents:positive_int:tooling_cost,garment_count:positive_int:garments,"
    "margin_cents:positive_int:margin_per_garment|per_garment=Decimal(tooling_cents) / "
    "garment_count|tooling_unrecovered tooling_carried per_garment > margin_cents|"
    "tooling_cents_per_garment=v.quantize(per_garment);"
    "garments_to_recover=ceil(Decimal(tooling_cents) / margin_cents);"
    "margin_after_tooling_cents=v.quantize(Decimal(margin_cents) - per_garment)|Tooling cost "
    "per garment and garments to recover it.~Moulds, dies and print screens are paid before "
    "the first piece, amortised cost per garment against margin states whether the order "
    "volume carries its tooling or the buyer must fund it.",
    "outlet-clearance-recovery|stock_value:m clearance_bp:bp holding_cost:m|"
    "stock_cents:positive_int:stock_value,clearance_share:bp_frac:clearance_bp,"
    "holding_cents:integer:holding_cost|recovered=Decimal(stock_cents) * clearance_share|"
    "clear_now recovery_thin recovered > holding_cents|recovered_cents=ceil(recovered);"
    "net_recovery_cents=ceil(recovered) - holding_cents;written_off_cents=stock_cents - "
    "ceil(recovered)|Cash recovered clearing dead stock through an outlet channel.~Dead stock "
    "recovers a share of its value at clearance prices, net of holding cost already spent, "
    "recovery states whether clearing now beats another season in the warehouse.",
    "sample-cost-sharing|sample_cost:m buyer_share_bp:bp samples:i|"
    "sample_cents:positive_int:sample_cost,buyer_share:bp_frac:buyer_share_bp,"
    "sample_count:positive_int:samples|buyer_pays=Decimal(sample_cents) * buyer_share|"
    "buyer_shares factory_funds_samples buyer_share > 0|buyer_share_cents=ceil(buyer_pays);"
    "factory_share_cents=sample_cents - ceil(buyer_pays);"
    "factory_cost_per_sample_cents=v.quantize(Decimal(sample_cents - ceil(buyer_pays)) / "
    "sample_count)|Sample cost split between factory and buyer at stated share.~Buyers share "
    "sample costs on committed programmes and not on speculative ones, the factory share per "
    "sample is the development cost the order margin must absorb.",
    "chargeback-appeal-value|chargeback:m appeal_cost:m success_bp:bp|"
    "chargeback_cents:positive_int:chargeback,appeal_cents:integer:appeal_cost,"
    "success_share:bp_frac:success_bp|expected=Decimal(chargeback_cents) * success_share|"
    "appeal_worthwhile absorb_chargeback expected > appeal_cents|"
    "expected_recovery_cents=ceil(expected);expected_net_cents=ceil(expected) - appeal_cents;"
    "break_even_success_bp=v.quantize(Decimal(appeal_cents) * 10000 / chargeback_cents, '1')|"
    "Expected value of appealing a buyer chargeback.~Appealing costs staff time and evidence "
    "gathering, expected recovery at the stated success rate against appeal cost states "
    "whether the deduction is worth contesting or absorbing.",
    "credit-note-ageing-cost|credit_note:m age_days:i capital_rate_bp:bp|"
    "note_cents:positive_int:credit_note,age_days:positive_int:age_days,"
    "capital_rate:bp_frac:capital_rate_bp|ageing_cost=Decimal(note_cents) * capital_rate * "
    "age_days / 365|note_stale note_current age_days > 90|ageing_cost_cents=ceil(ageing_cost);"
    "cost_per_day_cents=v.quantize(ageing_cost / age_days);note_value_cents=note_cents|Capital "
    "cost of a credit note ageing before it is used.~A credit note is cash owed back to the "
    "buyer, ageing it ties up the same capital as a late invoice, priced here per day so "
    "settlement timing is a stated decision.",
)

TRADE_FINANCE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
