"""Trade-risk arithmetic: forfaiting, packing credit, cover, rate locks.

Export paper has a price whether it is sold, insured or delayed by a
discrepancy. Each calculator states that price against the shipment
or receivable it protects, with the break-even or threshold named so
the decision is argued from numbers rather than habit.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("finance")


@C("receivable_cents:i discount_bp:bp days_to_maturity:i fees_cents:i=0")
def forfaiting_cost(values: Values) -> dict[str, object]:
    """Proceeds and effective annual cost of selling a receivable.

    Bank discount is taken on the face value over a 360-day year;
    the effective cost is measured on the proceeds actually received,
    which is the number comparable with borrowing.
    """
    receivable = values.positive_int("receivable_cents")
    forfaiting_cost_rate = values.bp_frac("discount_bp")
    forfaiting_cost_days = values.positive_int("days_to_maturity")
    fees = values.integer("fees_cents")
    discount = Decimal(receivable) * forfaiting_cost_rate * forfaiting_cost_days / 360
    total_cost = discount + fees
    if total_cost >= receivable:
        raise unusable("discount_exceeds_receivable", "discount and fees consume the receivable")
    proceeds = Decimal(receivable) - total_cost
    effective = total_cost / proceeds * Decimal(360) / forfaiting_cost_days * 100
    return verdict_payload(
        "expensive_forfaiting" if effective > 15 else "forfaiting_priced",
        discount_cents=v.quantize(discount, "1"),
        fees_cents=fees,
        total_cost_cents=v.quantize(total_cost, "1"),
        proceeds_cents=v.quantize(proceeds, "1"),
        effective_annual_pct=v.quantize(effective),
    )


@C("loan_cents:i annual_bp:bp days:i order_value_cents:i")
def packing_credit_interest(values: Values) -> dict[str, object]:
    """Packing-credit interest and advance cover against order value."""
    loan = values.positive_int("loan_cents")
    packing_credit_rate = values.bp_frac("annual_bp")
    packing_credit_days = values.positive_int("days")
    order_value = values.positive_int("order_value_cents")
    interest = Decimal(loan) * packing_credit_rate * packing_credit_days / 365
    return verdict_payload(
        "over_advanced" if loan > order_value else "packing_credit_priced",
        interest_cents=v.quantize(interest, "1"),
        advance_cover_pct=pct(Decimal(loan), Decimal(order_value)),
        interest_pct_of_order=pct(interest, Decimal(order_value)),
        repayment_cents=v.quantize(Decimal(loan) + interest, "1"),
    )


@C(
    "shipment_value_cents:i discrepancy_fee_cents:i delay_days:i"
    " annual_bp:bp storage_cents_per_day:i=0"
)
def document_discrepancy_cost(values: Values) -> dict[str, object]:
    """Full cost of an LC document discrepancy: fee, delay, storage.

    The bank fee is the smallest part; financing the shipment value
    through the delay and storing the goods while paper is corrected
    is where a discrepancy actually bites.
    """
    document_discrepancy_value = values.positive_int("shipment_value_cents")
    fee = values.integer("discrepancy_fee_cents")
    delay = values.integer("delay_days")
    document_discrepancy_rate = values.bp_frac("annual_bp")
    storage_per_day = values.integer("storage_cents_per_day")
    financing = Decimal(document_discrepancy_value) * document_discrepancy_rate * delay / 365
    storage = delay * storage_per_day
    document_discrepancy_total = Decimal(fee) + financing + storage
    total_pct = pct(document_discrepancy_total, Decimal(document_discrepancy_value))
    return verdict_payload(
        "discrepancy_costly" if total_pct > 1 else "discrepancy_absorbed",
        discrepancy_fee_cents=fee,
        financing_cost_cents=v.quantize(financing, "1"),
        storage_cost_cents=storage,
        total_cost_cents=v.quantize(document_discrepancy_total, "1"),
        total_pct_of_shipment=total_pct,
    )


@C("receivable_cents:i premium_bp:bp cover_bp:bp default_bp:bp recovery_bp:bp=0")
def export_credit_cover(values: Values) -> dict[str, object]:
    """Export credit premium against expected covered loss.

    Expected loss is the receivable times default probability times
    the unrecovered share; cover pays its stated share of that loss.
    When the premium exceeds the expected covered loss the cover is
    bought for variance reduction, and the verdict says so.
    """
    receivable = values.positive_int("receivable_cents")
    premium_rate = values.bp_frac("premium_bp")
    cover_rate = values.bp_frac("cover_bp")
    default_rate = values.bp_frac("default_bp")
    recovery_rate = values.bp_frac("recovery_bp")
    premium = Decimal(receivable) * premium_rate
    expected_loss = Decimal(receivable) * default_rate * (1 - recovery_rate)
    expected_covered = expected_loss * cover_rate
    net = expected_covered - premium
    return verdict_payload(
        "cover_pays_expected" if net > 0 else "premium_exceeds_expected",
        premium_cents=v.quantize(premium, "1"),
        insured_cents=v.quantize(Decimal(receivable) * cover_rate, "1"),
        expected_loss_cents=v.quantize(expected_loss, "1"),
        expected_covered_cents=v.quantize(expected_covered, "1"),
        retained_expected_loss_cents=v.quantize(expected_loss - expected_covered, "1"),
        net_expected_benefit_cents=v.quantize(net, "1"),
    )


@C(
    "audit_fee_cents:i validity_months:i prep_days:i"
    " staff_cost_cents_per_day:i orders_per_year:i months_until_expiry:i"
)
def certificate_renewal_plan(values: Values) -> dict[str, object]:
    """Annualised certificate cost including preparation staff time.

    The audit fee alone understates renewal: preparation days at
    staff cost belong in the cycle cost, spread over the validity
    period and the orders the certificate keeps eligible.
    """
    fee = values.integer("audit_fee_cents")
    validity = values.positive_int("validity_months")
    prep_days = values.integer("prep_days")
    staff_cost = values.integer("staff_cost_cents_per_day")
    orders = values.positive_int("orders_per_year")
    months_left = values.integer("months_until_expiry")
    cycle_cost = fee + prep_days * staff_cost
    annualised = Decimal(cycle_cost) * 12 / validity
    if months_left <= 3:
        certificate_renewal_verdict = "renewal_urgent"
    elif months_left <= 6:
        certificate_renewal_verdict = "plan_renewal"
    else:
        certificate_renewal_verdict = "certificate_current"
    return verdict_payload(
        certificate_renewal_verdict,
        cycle_cost_cents=cycle_cost,
        annualised_cost_cents=v.quantize(annualised, "1"),
        monthly_accrual_cents=v.quantize(Decimal(cycle_cost) / validity, "1"),
        cost_cents_per_order=v.quantize(annualised / orders, "1"),
        months_until_expiry=months_left,
    )


@C(
    "cbm current_rate_cents_per_cbm:i locked_rate_cents_per_cbm:i"
    " lock_fee_cents:i expected_increase_bp:bp probability_bp:bp"
)
def freight_rate_lock(values: Values) -> dict[str, object]:
    """Locked freight rate against the probability-weighted spot rate.

    The expected spot rate rises by the stated increase times its
    probability. The lock pays when volume spreads the lock fee over
    enough cubic metres; that break-even volume is stated.
    """
    cbm = values.positive("cbm")
    current = values.integer("current_rate_cents_per_cbm")
    locked = values.integer("locked_rate_cents_per_cbm")
    fee = values.integer("lock_fee_cents")
    increase = values.bp_frac("expected_increase_bp")
    probability = values.bp_frac("probability_bp")
    expected_rate = Decimal(current) * (1 + increase * probability)
    expected_cost = cbm * expected_rate
    lock_cost = cbm * locked + fee
    saving = expected_cost - lock_cost
    freight_rate_margin = expected_rate - locked
    breakeven = Decimal(fee) / freight_rate_margin if freight_rate_margin > 0 else None
    if saving > 0:
        freight_rate_verdict = "lock_pays"
    elif saving < 0:
        freight_rate_verdict = "stay_spot"
    else:
        freight_rate_verdict = "break_even"
    return verdict_payload(
        freight_rate_verdict,
        expected_spot_rate_cents_per_cbm=v.quantize(expected_rate),
        expected_spot_cost_cents=v.quantize(expected_cost, "1"),
        lock_cost_cents=v.quantize(lock_cost, "1"),
        saving_cents=v.quantize(saving, "1"),
        breakeven_cbm=v.quantize(breakeven) if breakeven is not None else None,
    )


TRADE_RISK_CALCS: tuple[Calc, ...] = C.calcs
