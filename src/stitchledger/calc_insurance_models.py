"""Insurance arithmetic: cover, deductibles and claim exposure.

Factories insure stock, shipments and liability, then discover
gaps at claim time. These calculators state cover adequacy,
deductible trade-offs, premium allocation and expected loss so
insurance buying carries arithmetic beside the broker quote.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
from stitchledger.errors import out_of_range

C = grouped("finance")


@C("insured_value:m stock_value:m")
def stock_cover_adequacy(values: Values) -> CalcResult:
    """Stock insurance cover share against actual stock value.

    Insured over stock value states under-insurance; shortfall
    beside it is the average-clause exposure a fire would
    reveal, priced before renewal.
    """
    insured_cents = values.positive_int("insured_value")
    stock_cents = values.positive_int("stock_value")
    share = Decimal(insured_cents) / stock_cents
    return "under_insured" if share < Decimal("0.9") else "cover_adequate", {
        "cover_pct": v.quantize(share * 100),
        "shortfall_cents": max(stock_cents - insured_cents, 0),
        "stock_value_cents": stock_cents,
    }


@C("premium:m deductible:m expected_claims:i average_claim:m")
def deductible_tradeoff(values: Values) -> CalcResult:
    """Total insurance cost with deductible over expected claims.

    Premium plus expected deductible payments states true
    annual cost; against average claim it shows whether a
    higher deductible saves money or merely shifts it.
    """
    premium_cents = values.positive_int("premium")
    deductible_cents = values.positive_int("deductible")
    claim_count = values.positive_int("expected_claims")
    average_cents = values.positive_int("average_claim")
    retained_cents = min(deductible_cents, average_cents) * claim_count
    return "deductible_heavy" if retained_cents > premium_cents else "deductible_held", {
        "total_cost_cents": premium_cents + retained_cents,
        "retained_cents": retained_cents,
        "premium_cents": premium_cents,
    }


@C("premium:m shipments:i shipment_value:m")
def marine_premium_per_shipment(values: Values) -> CalcResult:
    """Marine premium per shipment and as share of shipment value.

    Annual premium over shipments states unit cover cost; share
    of shipment value beside it is the rate buyers argue over
    in CIF pricing, in exact cents.
    """
    premium_cents = values.positive_int("premium")
    shipment_count = values.positive_int("shipments")
    value_cents = values.positive_int("shipment_value")
    per_shipment = ceil(Decimal(premium_cents) / shipment_count)
    return "premium_dear" if per_shipment * 100 > value_cents else "premium_standard", {
        "cents_per_shipment": per_shipment,
        "premium_share_pct": v.quantize(Decimal(per_shipment) * 100 / value_cents),
        "shipments": shipment_count,
    }


@C("loss_probability_bp:bp loss_value:m")
def expected_loss_estimate(values: Values) -> CalcResult:
    """Expected annual loss from probability and loss value.

    Probability times loss value is the actuarial centre of
    risk; premium beside this figure in negotiation separates
    insurer margin from genuine exposure.
    """
    probability_share = values.bp_frac("loss_probability_bp")
    loss_cents = values.positive_int("loss_value")
    expected_cents = ceil(Decimal(loss_cents) * probability_share)
    return "risk_material" if expected_cents > 100000 else "risk_standard", {
        "expected_loss_cents": expected_cents,
        "probability_pct": v.quantize(probability_share * 100),
        "loss_value_cents": loss_cents,
    }


@C("payroll:m rate_per_hundred_bp:bp")
def liability_premium_estimate(values: Values) -> CalcResult:
    """Employers liability premium from payroll at a stated rate.

    Payroll times rate states premium; per-worker figure would
    need headcount, so payroll share is named plainly instead
    of inventing a denominator.
    """
    payroll_cents = values.positive_int("payroll")
    rate_share = values.bp_frac("rate_per_hundred_bp")
    premium_cents = ceil(Decimal(payroll_cents) * rate_share)
    return "premium_heavy" if rate_share > Decimal("0.02") else "premium_standard", {
        "premium_cents": premium_cents,
        "rate_pct_of_payroll": v.quantize(rate_share * 100),
        "payroll_cents": payroll_cents,
    }


@C("claim_value:m recovery_bp:bp legal_cost:m")
def claim_recovery_net(values: Values) -> CalcResult:
    """Net claim recovery after recovery share and legal cost.

    Claim times recovery share less legal cost states whether
    pursuing the claim pays; gross beside net keeps settlement
    offers comparable on one figure.
    """
    claim_cents = values.positive_int("claim_value")
    recovery_share = values.bp_frac("recovery_bp")
    legal_cents = values.positive_int("legal_cost")
    recovered_cents = ceil(Decimal(claim_cents) * recovery_share)
    return "recovery_thin" if recovered_cents <= legal_cents else "recovery_held", {
        "recovered_cents": recovered_cents,
        "net_cents": recovered_cents - legal_cents,
        "legal_cost_cents": legal_cents,
    }


@C("building_value:m machinery_value:m stock_value:m cover_limit:m")
def total_asset_cover_gap(values: Values) -> CalcResult:
    """Total asset value against a single cover limit gap.

    Building, machinery and stock summed against the policy
    limit states the uninsured tail; component values beside
    the gap show which asset class drives it.
    """
    building_cents = values.positive_int("building_value")
    machinery_cents = values.positive_int("machinery_value")
    stock_cents = values.positive_int("stock_value")
    limit_cents = values.positive_int("cover_limit")
    total_cents = building_cents + machinery_cents + stock_cents
    return "cover_gap" if total_cents > limit_cents else "cover_full", {
        "total_asset_cents": total_cents,
        "gap_cents": max(total_cents - limit_cents, 0),
        "cover_pct": v.quantize(Decimal(limit_cents) * 100 / total_cents),
    }


@C("premium:m revenue:m")
def premium_to_revenue_share(values: Values) -> CalcResult:
    """Insurance premium as share of revenue for budget comparison.

    Premium over revenue states insurance burden in margin
    terms; against prior years it separates rate hardening
    from exposure growth in the same invoice.
    """
    premium_cents = values.positive_int("premium")
    revenue_cents = values.positive_int("revenue")
    share = Decimal(premium_cents) / revenue_cents
    return "premium_burden_heavy" if share > Decimal("0.02") else "premium_burden_standard", {
        "premium_share_pct": v.quantize(share * 100),
        "premium_cents": premium_cents,
        "revenue_cents": revenue_cents,
    }


@C("claims_paid:m premium:m")
def loss_ratio_estimate(values: Values) -> CalcResult:
    """Loss ratio of claims paid against premium earned.

    Claims over premium is the insurer view of the account;
    above seventy percent renewal pricing hardens, which the
    verdict names before the broker meeting.
    """
    claims_cents = values.positive_int("claims_paid")
    premium_cents = values.positive_int("premium")
    ratio_share = Decimal(claims_cents) / premium_cents
    return "loss_ratio_high" if ratio_share > Decimal("0.7") else "loss_ratio_held", {
        "loss_ratio_pct": v.quantize(ratio_share * 100),
        "claims_paid_cents": claims_cents,
        "premium_cents": premium_cents,
    }


@C("interruption_days:i daily_contribution:m waiting_days:i")
def business_interruption_exposure(values: Values) -> CalcResult:
    """Business interruption exposure after a waiting period.

    Interruption days beyond waiting period times daily
    contribution states uninsured profit loss; waiting days
    beside it price the deductible nobody reads.
    """
    interruption_days = values.positive_int("interruption_days")
    daily_cents = values.positive_int("daily_contribution")
    waiting_days = values.integer("waiting_days")
    if waiting_days < 0:
        raise out_of_range("waiting_days cannot be negative", field="waiting_days")
    covered_days = max(interruption_days - waiting_days, 0)
    return "interruption_severe" if covered_days > 30 else "interruption_standard", {
        "covered_days": covered_days,
        "exposure_cents": covered_days * daily_cents,
        "waiting_period_loss_cents": min(interruption_days, waiting_days) * daily_cents,
    }


@C("goods_value:m transit_days:i rate_bp:bp")
def transit_cover_cost(values: Values) -> CalcResult:
    """Transit insurance cost for goods over a stated journey.

    Goods value times rate states cover cost; per-day figure
    beside it compares routing speed against insurance price
    on the same shipment decision.
    """
    goods_cents = values.positive_int("goods_value")
    transit_days = values.positive_int("transit_days")
    rate_share = values.bp_frac("rate_bp")
    cost_cents = ceil(Decimal(goods_cents) * rate_share)
    return "transit_dear" if rate_share > Decimal("0.01") else "transit_standard", {
        "cover_cost_cents": cost_cents,
        "cost_per_day_cents": ceil(Decimal(cost_cents) / transit_days),
        "goods_value_cents": goods_cents,
    }


@C("workers:i premium_per_worker:m")
def worker_cover_premium_total(values: Values) -> CalcResult:
    """Total worker insurance premium from headcount and rate.

    Workers times per-worker premium states the annual bill;
    monthly figure beside it matches payroll rhythm so cover
    is budgeted with wages, not discovered annually.
    """
    worker_count = values.positive_int("workers")
    per_worker_cents = values.positive_int("premium_per_worker")
    total_cents = worker_count * per_worker_cents
    return "worker_cover_dear" if per_worker_cents > 50000 else "worker_cover_standard", {
        "total_premium_cents": total_cents,
        "monthly_premium_cents": ceil(Decimal(total_cents) / 12),
        "workers": worker_count,
    }


INSURANCE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
