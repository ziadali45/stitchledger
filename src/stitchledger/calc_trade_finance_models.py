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

C = grouped("finance")


@C("invoice_value:m annual_rate_bp:bp days_early:i")
def supply_chain_finance_cost(values: Values) -> CalcResult:
    """Cost of paying a supplier early through supply-chain finance.

    The bank pays the supplier now and the buyer settles later; the
    discount for the days early is the price of the supplier's cash
    flow, compared against the buyer's own cost of capital.
    """
    invoice_cents = values.positive_int("invoice_value")
    annual_rate = values.bp_frac("annual_rate_bp")
    days_early = values.positive_int("days_early")
    discount = Decimal(invoice_cents) * annual_rate * days_early / 365
    return "finance_expensive" if annual_rate > Decimal("0.12") else "finance_cheap", {
        "discount_cents": ceil(discount),
        "supplier_receives_cents": invoice_cents - ceil(discount),
        "effective_annual_pct": v.quantize(annual_rate * 100),
    }


@C("fob_value:m standard_duty_bp:bp preference_duty_bp:bp compliance_cost:m")
def tariff_preference_margin(values: Values) -> CalcResult:
    """Duty saved by a tariff preference net of compliance cost.

    Preferential origin saves duty only if the saving exceeds the
    cost of proving origin; net margin per shipment is the decision
    to claim the preference or ship under standard duty.
    """
    fob_cents = values.positive_int("fob_value")
    standard_duty = values.bp_frac("standard_duty_bp")
    preference_duty = values.bp_frac("preference_duty_bp")
    compliance_cents = values.integer("compliance_cost")
    duty_saved = Decimal(fob_cents) * (standard_duty - preference_duty)
    net_saved = duty_saved - compliance_cents
    return "preference_pays" if net_saved > 0 else "ship_standard_duty", {
        "duty_saved_cents": ceil(duty_saved),
        "net_saved_cents": ceil(net_saved),
        "preference_duty_cents": ceil(Decimal(fob_cents) * preference_duty),
    }


@C("goods_value:m duty_bp:bp storage_days:i capital_rate_bp:bp")
def bonded_warehouse_saving(values: Values) -> CalcResult:
    """Duty deferral saving from holding goods in a bonded warehouse.

    Duty is paid when goods leave bond, not when they arrive; the
    capital saved over the storage days is the warehouse rent the
    deferral can afford before it stops paying.
    """
    goods_cents = values.positive_int("goods_value")
    duty_rate = values.bp_frac("duty_bp")
    storage_days = values.positive_int("storage_days")
    capital_rate = values.bp_frac("capital_rate_bp")
    duty_cents = Decimal(goods_cents) * duty_rate
    saving = duty_cents * capital_rate * storage_days / 365
    return "bond_pays" if saving > duty_cents / 100 else "bond_marginal", {
        "duty_deferred_cents": ceil(duty_cents),
        "capital_saving_cents": ceil(saving),
        "saving_per_day_cents": v.quantize(saving / storage_days),
    }


@C("vat_paid:m recovery_days:i capital_rate_bp:bp")
def vat_recovery_timing(values: Values) -> CalcResult:
    """Cash cost of VAT paid now and recovered after stated days.

    Input VAT is cash out long before the refund lands; the capital
    cost over the recovery lag is a real margin line on export
    orders priced as if tax were neutral.
    """
    vat_cents = values.positive_int("vat_paid")
    recovery_days = values.positive_int("recovery_days")
    capital_rate = values.bp_frac("capital_rate_bp")
    timing_cost = Decimal(vat_cents) * capital_rate * recovery_days / 365
    return "vat_cash_trap" if recovery_days > 90 else "vat_recovers", {
        "timing_cost_cents": ceil(timing_cost),
        "vat_trapped_cents": vat_cents,
        "cost_per_day_cents": v.quantize(timing_cost / recovery_days),
    }


@C("transfer_price:m market_price:m units:i tolerance_bp:bp=500")
def transfer_pricing_margin(values: Values) -> CalcResult:
    """Transfer price deviation from the arm's-length market price.

    Related-party prices must sit near the market price tax
    authorities accept; deviation beyond tolerance across the units
    shipped is the adjustment exposure stated in cents.
    """
    transfer_cents = values.positive_int("transfer_price")
    market_cents = values.positive_int("market_price")
    unit_count = values.positive_int("units")
    tolerance = values.bp_frac("tolerance_bp")
    deviation = Decimal(transfer_cents - market_cents) / market_cents
    return "adjustment_risk" if abs(deviation) > tolerance else "arms_length", {
        "deviation_pct": v.quantize(deviation * 100),
        "exposure_cents": abs(transfer_cents - market_cents) * unit_count,
        "deviation_per_unit_cents": transfer_cents - market_cents,
    }


@C("tooling_cost:m garments:i margin_per_garment:m")
def tooling_amortisation(values: Values) -> CalcResult:
    """Tooling cost per garment and garments to recover it.

    Moulds, dies and print screens are paid before the first piece;
    amortised cost per garment against margin states whether the
    order volume carries its tooling or the buyer must fund it.
    """
    tooling_cents = values.positive_int("tooling_cost")
    garment_count = values.positive_int("garments")
    margin_cents = values.positive_int("margin_per_garment")
    per_garment = Decimal(tooling_cents) / garment_count
    return "tooling_unrecovered" if per_garment > margin_cents else "tooling_carried", {
        "tooling_cents_per_garment": v.quantize(per_garment),
        "garments_to_recover": ceil(Decimal(tooling_cents) / margin_cents),
        "margin_after_tooling_cents": v.quantize(Decimal(margin_cents) - per_garment),
    }


TRADE_FINANCE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
