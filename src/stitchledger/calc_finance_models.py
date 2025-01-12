"""Finance-model arithmetic: reserves, rebates and asset depreciation.

Margin is not final when goods ship: chargebacks, rebates and
returns claw revenue back, and machines consume capital whether or
not the order book is full. Reserves state their expected-loss
inputs so finance can defend them to auditors line by line.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, floor, grouped, paired_lengths, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("finance")


@C("shipments:i claim_rate_bp:bp avg_chargeback_cents:i dispute_success_bp:bp=0")
def chargeback_reserve(values: Values) -> dict[str, object]:
    """Expected chargeback reserve from claim rate and dispute recovery.

    Buyers deduct chargebacks for late or defective shipments;
    disputing recovers a share. The reserve is expected claims
    times average deduction, net of dispute success, stated per
    shipment so it can accrue as each vessel sails.
    """
    shipments = values.positive_int("shipments")
    claim_rate = values.bp_frac("claim_rate_bp")
    average_chargeback = Decimal(values.positive_int("avg_chargeback_cents"))
    dispute_success = values.bp_frac("dispute_success_bp")
    expected_claims = Decimal(shipments) * claim_rate
    gross_reserve = expected_claims * average_chargeback
    net_reserve = gross_reserve * (1 - dispute_success)
    return verdict_payload(
        "reserve_material" if claim_rate > Decimal("0.05") else "reserve_routine",
        shipments=shipments,
        expected_claims=v.quantize(expected_claims, "0.0001"),
        gross_reserve_cents=ceil(gross_reserve),
        dispute_recovery_cents=ceil(gross_reserve - net_reserve),
        net_reserve_cents=ceil(net_reserve),
        reserve_per_shipment_cents=v.quantize(net_reserve / shipments, "0.0001"),
    )


@C("purchases_cents:i thresholds_cents:t rates_bp:t")
def buyer_rebate_accrual(values: Values) -> dict[str, object]:
    """Retroactive volume rebate at the tier purchases actually reach.

    Retroactive rebates reprice every unit once a threshold crosses,
    so crossing by one cent can cost more than the marginal order
    earned. The marginal-tier alternative is computed beside it for
    negotiation, with the gap to the next threshold named.
    """
    purchases = Decimal(values.positive_int("purchases_cents"))
    thresholds = values.int_list("thresholds_cents")
    rates = values.int_list("rates_bp")
    paired_lengths(thresholds, rates, "thresholds_cents/rates_bp")
    if thresholds != sorted(thresholds) or any(threshold <= 0 for threshold in thresholds):
        raise unusable("out_of_range", "thresholds_cents must be positive and ascending")
    if any(rate < 0 or rate >= 10000 for rate in rates):
        raise unusable("out_of_range", "rates_bp entries must be inside 0..9999")
    reached = [slot for slot, threshold in enumerate(thresholds) if purchases >= threshold]
    retroactive_rate = Decimal(rates[reached[-1]]) / 10000 if reached else Decimal(0)
    retroactive_rebate = purchases * retroactive_rate
    marginal_rebate = Decimal(0)
    for slot, threshold in enumerate(thresholds):
        band_top = thresholds[slot + 1] if slot + 1 < len(thresholds) else None
        band_amount = purchases - threshold
        if band_amount <= 0:
            continue
        if band_top is not None:
            band_amount = min(band_amount, Decimal(band_top - threshold))
        marginal_rebate += band_amount * Decimal(rates[slot]) / 10000
    next_threshold = next((threshold for threshold in thresholds if purchases < threshold), None)
    return verdict_payload(
        "rebate_accrue" if retroactive_rebate > 0 else "no_rebate_due",
        purchases_cents=ceil(purchases),
        tier_reached_cents=thresholds[reached[-1]] if reached else 0,
        retroactive_rate_bp=int(retroactive_rate * 10000),
        retroactive_rebate_cents=ceil(retroactive_rebate),
        marginal_rebate_cents=ceil(marginal_rebate),
        retroactive_premium_cents=ceil(retroactive_rebate - marginal_rebate),
        gap_to_next_threshold_cents=ceil(next_threshold - purchases) if next_threshold else 0,
    )


@C("units_sold:i return_rate_bp:bp avg_refund_cents:i recovery_bp:bp=0 handling_cents:i=0")
def returns_reserve(values: Values) -> dict[str, object]:
    """Expected returns reserve net of resale recovery and handling.

    Returned garments refund at selling price but recover part of
    their value through outlet resale; handling and inspection cost
    applies to every return regardless. Net reserve per unit sold
    is the accrual rate merchandising should carry in margin.
    """
    units_sold = values.positive_int("units_sold")
    return_rate = values.bp_frac("return_rate_bp")
    average_refund = Decimal(values.positive_int("avg_refund_cents"))
    recovery_share = values.bp_frac("recovery_bp")
    handling = (
        Decimal(values["handling_cents"])
        if isinstance(values["handling_cents"], int)
        else Decimal(0)
    )
    expected_returns = Decimal(units_sold) * return_rate
    gross_refunds = expected_returns * average_refund
    recovery_value = gross_refunds * recovery_share
    handling_cost = expected_returns * handling
    net_reserve = gross_refunds - recovery_value + handling_cost
    return verdict_payload(
        "returns_material" if return_rate > Decimal("0.03") else "returns_routine",
        units_sold=units_sold,
        expected_returns=v.quantize(expected_returns, "0.0001"),
        gross_refunds_cents=ceil(gross_refunds),
        recovery_value_cents=ceil(recovery_value),
        handling_cost_cents=ceil(handling_cost),
        net_reserve_cents=ceil(net_reserve),
        reserve_per_unit_sold_cents=v.quantize(net_reserve / units_sold, "0.0001"),
    )


@C("cost_cents:i residual_bp:bp life_years:i elapsed_years:i declining_rate_bp:bp=0")
def capex_depreciation_schedule(values: Values) -> dict[str, object]:
    """Straight-line and declining-balance book values for a machine.

    Straight-line spreads depreciable cost evenly over useful life;
    declining balance front-loads it at a stated rate but never
    below residual value. Both book values at the elapsed year are
    shown because tax and management accounts often differ.
    """
    cost = Decimal(values.positive_int("cost_cents"))
    residual = cost * values.bp_frac("residual_bp")
    life = values.positive_int("life_years")
    elapsed = values["elapsed_years"]
    if not isinstance(elapsed, int) or elapsed < 0:
        raise unusable("out_of_range", "elapsed_years cannot be negative")
    declining_rate = values.bp_frac("declining_rate_bp")
    annual_straight = (cost - residual) / life
    straight_book = max(cost - annual_straight * elapsed, residual)
    declining_book = cost * (1 - declining_rate) ** elapsed if declining_rate else straight_book
    declining_book = max(declining_book, residual)
    return verdict_payload(
        "asset_fully_depreciated" if elapsed >= life else "asset_in_life",
        cost_cents=ceil(cost),
        residual_cents=ceil(residual),
        annual_straight_line_cents=ceil(annual_straight),
        straight_line_book_cents=ceil(straight_book),
        declining_balance_book_cents=ceil(declining_book),
        accumulated_straight_cents=ceil(cost - straight_book),
        remaining_life_years=max(life - elapsed, 0),
    )


@C("payments_cents:t discount_bp:bp")
def lease_liability_present_value(values: Values) -> dict[str, object]:
    """Lease liability as present value of annual payments in arrears.

    Rent for factory buildings is debt in substance: discounting
    each annual payment at the incremental borrowing rate states
    the liability, and the gap to undiscounted payments is the
    finance charge still to unwind over the lease term.
    """
    payments = values.decimal_list("payments_cents")
    discount_rate = values.bp_frac("discount_bp")
    present_value = sum(
        (payment / (1 + discount_rate) ** (slot + 1) for slot, payment in enumerate(payments)),
        Decimal(0),
    )
    total_payments = sum(payments, Decimal(0))
    return verdict_payload(
        "lease_liability_recognised",
        years=len(payments),
        total_payments_cents=ceil(total_payments),
        present_value_cents=ceil(present_value),
        finance_charge_cents=ceil(total_payments - present_value),
        first_year_interest_cents=ceil(present_value * discount_rate),
    )


@C("premium_cents:i insured_values_cents:t")
def insurance_premium_allocation(values: Values) -> dict[str, object]:
    """Allocate a blanket premium across sites by insured value, to the cent.

    Proportional shares rarely land on whole cents; largest-remainder
    rounding distributes the leftover cents to the sites whose exact
    shares came closest to the next cent, so allocations always sum
    back to the premium invoiced.
    """
    premium = values.positive_int("premium_cents")
    insured_values = values.decimal_list("insured_values_cents")
    if any(value <= 0 for value in insured_values):
        raise unusable("out_of_range", "insured_values_cents entries must be positive")
    total_value = sum(insured_values, Decimal(0))
    exact_shares = [Decimal(premium) * value / total_value for value in insured_values]
    allocations = [floor(share) for share in exact_shares]
    leftover = premium - sum(allocations)
    remainder_order = sorted(
        range(len(insured_values)),
        key=lambda slot: exact_shares[slot] - allocations[slot],
        reverse=True,
    )
    for slot in remainder_order[:leftover]:
        allocations[slot] += 1
    return verdict_payload(
        "premium_allocated",
        sites=len(insured_values),
        premium_cents=premium,
        allocations_cents=",".join(str(allocation) for allocation in allocations),
        allocated_total_cents=sum(allocations),
        largest_site_share_pct=pct(max(insured_values), total_value),
    )


@C("duty_cents:i deferral_days:i cost_of_capital_bp:bp fee_cents:i=0")
def duty_deferral_benefit(values: Values) -> dict[str, object]:
    """Working-capital benefit of deferring duty payment, net of fees.

    Deferred duty is an interest-free loan from customs for the
    deferral window; valued at the factory's cost of capital it
    often exceeds the guarantee fee. Benefit is stated per entry so
    it can be compared with broker charges directly.
    """
    duty = Decimal(values.positive_int("duty_cents"))
    deferral_days = values.positive_int("deferral_days")
    if deferral_days > 366:
        raise unusable("out_of_range", "deferral_days cannot exceed a year")
    capital_rate = values.bp_frac("cost_of_capital_bp")
    fee = Decimal(values["fee_cents"]) if isinstance(values["fee_cents"], int) else Decimal(0)
    gross_benefit = duty * capital_rate * deferral_days / 360
    net_benefit = gross_benefit - fee
    return verdict_payload(
        "deferral_pays" if net_benefit > 0 else "deferral_costly",
        duty_cents=ceil(duty),
        deferral_days=deferral_days,
        gross_benefit_cents=ceil(gross_benefit),
        fee_cents=ceil(fee),
        net_benefit_cents=ceil(net_benefit),
        benefit_bp_of_duty=v.quantize(net_benefit / duty * 10000),
    )


@C("net_cents:i withholding_bp:bp")
def withholding_gross_up(values: Values) -> dict[str, object]:
    """Gross contract value when the factory bears withholding tax.

    A consultant quoting net of withholding costs more than the
    quoted fee: gross divides by one minus the tax rate, and the
    uplift grows faster than the rate. Both tax and uplift share
    are stated for contract approval.
    """
    net = Decimal(values.positive_int("net_cents"))
    withholding_rate = values.bp_frac("withholding_bp")
    if withholding_rate >= 1:
        raise unusable("out_of_range", "withholding_bp must be below 10000")
    gross = net / (1 - withholding_rate)
    tax = gross - net
    return verdict_payload(
        "gross_up_material" if withholding_rate > Decimal("0.1") else "gross_up_routine",
        net_cents=ceil(net),
        gross_cents=ceil(gross),
        withholding_tax_cents=ceil(tax),
        uplift_pct=pct(tax, net),
    )


FINANCE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
