"""Buyer-economics arithmetic: discount terms, credit cover, investment.

Early-payment discounts priced as an annual rate, credit insurance
against expected loss, forward premium annualised, and machine
investment or lease judged by discounted cash flow at a stated rate.
Money stays in exact cents; rates are basis points.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, grouped
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("finance")


def _annuity_factor(years: int, discount_bp: int) -> Decimal:
    """Present value of one cent a year for ``years`` at the rate."""
    annuity_factor_rate = Decimal(discount_bp) / 10000
    if annuity_factor_rate == 0:
        return Decimal(years)
    return (1 - (1 + annuity_factor_rate) ** -years) / annuity_factor_rate


@C("discount_bp:bp pay_days:i=10 net_days:i=60")
def dynamic_discount_apr(values: Values) -> dict[str, object]:
    """Annualised cost of forgoing an early-payment discount."""
    discount = values.bp_frac("discount_bp")
    pay_days = values.positive_int("pay_days")
    net_days = values.positive_int("net_days")
    if discount == 0:
        raise unusable("zero_discount", "discount_bp must be above zero")
    if net_days <= pay_days:
        raise unusable("bad_terms", "net_days must exceed pay_days")
    apr = discount / (1 - discount) * Decimal(365) / Decimal(net_days - pay_days) * 100
    return verdict_payload(
        "take_discount" if apr > 20 else "compare_with_borrowing_rate",
        discount_pct=v.quantize(discount * 100),
        days_accelerated=net_days - pay_days,
        apr_pct=v.quantize(apr),
    )


@C("exposure_cents:i premium_bp:bp expected_loss_bp:bp deductible_bp:bp=0")
def credit_insurance_cost(values: Values) -> dict[str, object]:
    """Credit insurance premium against expected loss net of deductible."""
    exposure = Decimal(values.positive_int("exposure_cents"))
    premium = exposure * values.bp_frac("premium_bp")
    expected_loss = exposure * values.bp_frac("expected_loss_bp")
    deductible = exposure * values.bp_frac("deductible_bp")
    recovery = max(expected_loss - deductible, Decimal(0))
    net_cost = premium - recovery
    return verdict_payload(
        "worth_it" if recovery > premium else "premium_exceeds_expected_recovery",
        premium_cents=v.quantize(premium, "1"),
        expected_loss_cents=v.quantize(expected_loss, "1"),
        deductible_cents=v.quantize(deductible, "1"),
        expected_recovery_cents=v.quantize(recovery, "1"),
        net_cost_cents=v.quantize(net_cost, "1"),
    )


@C("spot_rate forward_rate tenor_days:i=90")
def fx_forward_points(values: Values) -> dict[str, object]:
    """Forward premium or discount annualised over the tenor."""
    spot = values.positive("spot_rate")
    forward = values.positive("forward_rate")
    tenor = values.positive_int("tenor_days")
    premium_pct = (forward / spot - 1) * Decimal(365) / Decimal(tenor) * 100
    direction = "premium" if forward > spot else "discount" if forward < spot else "flat"
    return {
        "forward_points": v.quantize((forward - spot) * 10000, "0.01"),
        "annualised_premium_pct": v.quantize(premium_pct, "0.0001"),
        "direction": direction,
    }


@C("cost_cents:i annual_saving_cents:i years:i discount_bp:bp=1000 salvage_cents:i=0")
def npv_machine(values: Values) -> dict[str, object]:
    """Machine investment NPV from annual savings and salvage."""
    cost = Decimal(values.positive_int("cost_cents"))
    saving = Decimal(values.positive_int("annual_saving_cents"))
    years = values.positive_int("years")
    salvage = Decimal(values.integer("salvage_cents"))
    npv_machine_rate = Decimal(values.integer("discount_bp")) / 10000
    pv_savings = saving * _annuity_factor(years, values.integer("discount_bp"))
    pv_salvage = salvage / (1 + npv_machine_rate) ** years if npv_machine_rate else salvage
    npv = pv_savings + pv_salvage - cost
    return verdict_payload(
        "invest" if npv > 0 else "reject",
        pv_savings_cents=v.quantize(pv_savings, "1"),
        pv_salvage_cents=v.quantize(pv_salvage, "1"),
        npv_cents=v.quantize(npv, "1"),
        payback_years=v.quantize(cost / saving, "0.01"),
    )


@C(
    "price_cents:i lease_cents_per_year:i years:i discount_bp:bp=1000"
    " maintenance_cents_per_year:i=0 salvage_cents:i=0"
)
def lease_vs_buy(values: Values) -> dict[str, object]:
    """Present cost of leasing versus buying with maintenance/salvage."""
    price = Decimal(values.positive_int("price_cents"))
    lease = Decimal(values.positive_int("lease_cents_per_year"))
    years = values.positive_int("years")
    maintenance = Decimal(values.integer("maintenance_cents_per_year"))
    salvage = Decimal(values.integer("salvage_cents"))
    lease_vs_rate = Decimal(values.integer("discount_bp")) / 10000
    factor = _annuity_factor(years, values.integer("discount_bp"))
    pv_lease = lease * factor
    pv_salvage = salvage / (1 + lease_vs_rate) ** years if lease_vs_rate else salvage
    pv_buy = price + maintenance * factor - pv_salvage
    cheaper = "lease" if pv_lease < pv_buy else "buy" if pv_buy < pv_lease else "equal"
    return {
        "pv_lease_cents": v.quantize(pv_lease, "1"),
        "pv_buy_cents": v.quantize(pv_buy, "1"),
        "saving_cents": v.quantize(abs(pv_lease - pv_buy), "1"),
        "cheaper": cheaper,
    }


@C("share_a_bp:bp share_b_bp:bp share_c_bp:bp=0")
def concentration_hhi(values: Values) -> dict[str, object]:
    """Herfindahl concentration of the three largest buyer shares.

    The residual share is reported but treated as fragmented across
    small buyers, so the index is a lower bound; that is stated in
    the output rather than hidden.
    """
    shares = [values.integer(name) for name in ("share_a_bp", "share_b_bp", "share_c_bp")]
    if sum(shares) > 10000:
        raise unusable("share_over_100", "buyer shares exceed 10000 basis points in total")
    hhi = sum(
        ((Decimal(concentration_hhi_share) / 100) ** 2 for concentration_hhi_share in shares),
        Decimal(0),
    )
    band = "high" if hhi >= 2500 else "moderate" if hhi >= 1500 else "unconcentrated"
    return {
        "hhi": v.quantize(hhi, "1"),
        "residual_share_bp": 10000 - sum(shares),
        "band": band,
        "basis": "top_three_shares_residual_fragmented",
    }


BUYER_ECON_CALCS: tuple[Calc, ...] = C.calcs
