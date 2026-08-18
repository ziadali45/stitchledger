"""Exact single-sampling AQL analysis: OC curve, risks, rectifying cost.

The shared core for the quality analytics boards: stated-plan
parsing, exact binomial/hypergeometric distributions, acceptance
probabilities, producer/consumer risk points and Decimal rendering
at the payload boundary. Double-sampling and sequential plans in
domain_quality_adaptive_sampling and the switching simulation in
domain_quality_switching_sim price their alternatives against the
same core, so every quoted probability rests on one arithmetic.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from math import comb

from stitchledger import validate as v
from stitchledger.errors import fail
from stitchledger.render import Payload

# --- AQL operating-characteristic analysis -------------------------------
#
# The AQL calculators elsewhere price acceptance with a Poisson
# approximation. This analysis states the exact tail instead, in
# rational arithmetic (Fraction over math.comb), rendered as Decimal
# only at the boundary, so a probability quoted here can be checked
# digit for digit against the combinatorics.
#
# Which exact tail is right depends on what the stated defect rate
# means, so the caller states it:
#
# - binomial (Type B OC curve, the default): the rate is the process
#   fraction defective and each sampled piece is an independent
#   Bernoulli trial. Right when the lot comes from a continuing
#   process, or is large against the sample so drawing without
#   replacement barely changes the odds. Pa = sum_{k=0..c} C(n,k)
#   p^k (1-p)^(n-k).
# - hypergeometric (Type A OC curve): the rate fixes D defectives
#   inside this one finite lot and the sample is drawn without
#   replacement, so Pa = sum_{k=0..c} C(D,k) C(N-D,n-k) / C(N,n).
#   Right for an isolated lot whose defective count is the stated
#   fact; the rate must then land on a whole number of defectives
#   (rate x lot / 100), and a rate that does not is refused rather
#   than rounded into a different lot than the one stated.

# Conventional design points for the two risk ends of a plan:
# producer risk (rejecting a lot at the AQL) at most five percent,
# consumer risk (accepting a lot at the LTPD) at most ten percent.
PRODUCER_RISK_LIMIT_PCT = Fraction(5)
CONSUMER_RISK_LIMIT_PCT = Fraction(10)
# Exact combinatorics stay cheap at any real AQL sample (the plan
# table tops out at 1250); the cap refuses a sample size whose
# binomial coefficients would be an attack on the arithmetic, not a
# sampling plan.
_MAX_SAMPLE_SIZE = 5000
_MAX_DEFECT_RATES = 25
# Exact double-sampling sums run over the continuation region times
# the second sample, and the sequential dynamic program over every
# (inspected, defectives) state, so both state a smaller cap than a
# single tail sum: still far above any real AQL stage or truncation
# point, and a refusal rather than an arithmetic denial of service.
MAX_DOUBLE_STAGE = 1000
MAX_SEQUENTIAL_SAMPLE = 300
# A switching history is a stated sequence of lot outcomes; two
# hundred lots is years of shipments for one buyer and bounds the
# exact path enumeration behind the severity probabilities.
MAX_LOT_HISTORY = 200

MODEL_BASIS = {
    "binomial": (
        "Type B operating characteristic: the stated rate is the process "
        "fraction defective, each sampled piece an independent Bernoulli "
        "trial, so acceptance is the exact binomial tail "
        "sum_{k=0..c} C(n,k) p^k (1-p)^(n-k). Appropriate when the lot is "
        "drawn from a continuing process or is large against the sample."
    ),
    "hypergeometric": (
        "Type A operating characteristic: the stated rate fixes a whole "
        "number D of defectives in this finite lot and the sample is drawn "
        "without replacement, so acceptance is the exact hypergeometric "
        "tail sum_{k=0..c} C(D,k) C(N-D,n-k) / C(N,n). Appropriate for an "
        "isolated lot whose defective count is the stated fact."
    ),
}


@dataclass(frozen=True)
class SamplingPlan:
    """One single-sampling plan: inspect sample_size, accept at most accept_no."""

    sample_size: int
    accept_no: int


@dataclass(frozen=True)
class OcPoint:
    """Exact operating-characteristic values at one defect rate.

    All quantities are Fractions; rendering to Decimal text happens
    once, when the payload is built, so comparisons (risk limits,
    compare-plan deltas) judge the exact values, never rounded ones.
    """

    rate_pct: Decimal
    acceptance: Fraction
    aoq_pct: Fraction
    average_total_inspection: Fraction
    escaped_defectives: Fraction


def render_decimal(value: Decimal, places: str) -> str:
    rendered = v.quantize(value, places)
    # A tiny negative delta rounds to -0.0000; the sign of a value
    # that renders as zero is noise, not information.
    return str(abs(rendered) if rendered == 0 else rendered)


def render(value: Fraction, places: str) -> str:
    """Exact Fraction as Decimal text, half-up at the stated places."""
    with localcontext() as context:
        context.prec = 60
        decimal_value = Decimal(value.numerator) / Decimal(value.denominator)
    return render_decimal(decimal_value, places)


def rate_text(rate_pct: Decimal) -> str:
    """Stated rate without trailing-zero noise: 2.50 reads back as 2.5."""
    return format(rate_pct.normalize(), "f")


def checked_plan(lot_size: int, sample_size: object, accept_no: object) -> SamplingPlan:
    sample = v.positive_int(sample_size, "sample_size", high=_MAX_SAMPLE_SIZE)
    accept = v.nonnegative_int(accept_no, "accept_no", high=_MAX_SAMPLE_SIZE)
    if sample > lot_size:
        fail("sample_exceeds_lot", "sample_size cannot exceed lot_size")
    if accept > sample:
        fail("accept_exceeds_sample", "accept_no cannot exceed sample_size")
    return SamplingPlan(sample_size=sample, accept_no=accept)


def parse_defect_rates(text: str) -> list[Decimal]:
    """Stated defect rates, ascending; duplicates refuse, never merge."""
    entries = [entry.strip() for entry in text.split(",")]
    if not entries or any(not entry for entry in entries):
        fail("bad_defect_rates", "defect_rates_pct must list rates like '1,2.5,5,10'")
    if len(entries) > _MAX_DEFECT_RATES:
        fail("bad_defect_rates", f"defect_rates_pct lists at most {_MAX_DEFECT_RATES} rates")
    rates = [
        v.decimal_range(entry, "defect_rates_pct", "0", "100", allow_zero=True)
        for entry in entries
    ]
    if len(set(rates)) != len(rates):
        fail("duplicate_defect_rate", "defect_rates_pct states a rate more than once")
    return sorted(rates)


def parse_compare_plan(text: str, lot_size: int) -> SamplingPlan | None:
    """The --compare-plan alternative as 'sample:accept', or None."""
    if not text.strip():
        return None
    sample_text, sep, accept_text = text.partition(":")
    if not sep or not sample_text.strip() or not accept_text.strip():
        fail("bad_compare_plan", "compare_plan must state 'sample:accept', like '125:10'")
    return checked_plan(
        lot_size,
        v.parse_int(sample_text.strip(), "compare_plan"),
        v.parse_int(accept_text.strip(), "compare_plan"),
    )


def lot_defectives(lot_size: int, rate_pct: Decimal) -> int:
    """Whole defectives a hypergeometric rate states, or a refusal.

    A rate that does not land on a whole defective count describes
    a different lot than the one stated, so it is refused rather
    than rounded (see the module notes).
    """
    defectives_exact = Fraction(rate_pct) * lot_size / 100
    if defectives_exact.denominator != 1:
        fail(
            "noninteger_lot_defectives",
            f"defect rate {rate_text(rate_pct)}% of a {lot_size}-piece lot is "
            f"{render(defectives_exact, '0.0001')} defectives; the hypergeometric "
            "model states a whole defective count, so state a rate that "
            "lands on one or use the binomial model",
            field="defect_rates_pct",
        )
    return int(defectives_exact)


def pmf(
    model: str,
    lot_size: int,
    sample_size: int,
    rate_pct: Decimal,
    *,
    drawn: int = 0,
    drawn_defectives: int = 0,
) -> list[tuple[int, Fraction]]:
    """Exact distribution of defectives in one draw, ascending.

    Binomial: independent Bernoulli trials at the stated rate, so a
    prior draw changes nothing. Hypergeometric: the draw comes
    without replacement from what a prior draw of ``drawn`` pieces
    holding ``drawn_defectives`` defectives left behind, which is
    what makes a second sampling stage conditional on the first.
    Probabilities step by the exact ratio between neighbours
    instead of recomputing combinatorics term by term.
    """
    if model == "binomial":
        p = Fraction(rate_pct) / 100
        if p == 0:
            return [(0, Fraction(1))]
        if p == 1:
            return [(sample_size, Fraction(1))]
        probability = (1 - p) ** sample_size
        distribution = [(0, probability)]
        for k in range(sample_size):
            probability *= Fraction(sample_size - k, k + 1) * p / (1 - p)
            distribution.append((k + 1, probability))
        return distribution
    defectives = lot_defectives(lot_size, rate_pct) - drawn_defectives
    remaining = lot_size - drawn
    # Sample defectives k can only run where both choices exist: at
    # most the remaining defectives and sample, at least the
    # shortfall of good pieces when the sample outruns good stock.
    low = max(0, sample_size - (remaining - defectives))
    high = min(defectives, sample_size)
    probability = Fraction(
        comb(defectives, low) * comb(remaining - defectives, sample_size - low),
        comb(remaining, sample_size),
    )
    distribution = [(low, probability)]
    for k in range(low, high):
        probability *= Fraction(
            (defectives - k) * (sample_size - k),
            (k + 1) * (remaining - defectives - sample_size + k + 1),
        )
        distribution.append((k + 1, probability))
    return distribution


def oc_point(lot_size: int, plan: SamplingPlan, rate_pct: Decimal, model: str) -> OcPoint:
    """Acceptance, AOQ and ATI at one rate under rectifying inspection.

    Rectifying inspection: an accepted lot ships its uninspected
    remainder untouched, defectives included; a rejected lot is
    screened one hundred percent and its defectives removed or
    replaced, so it ships clean. Hence average total inspection is
    the sample plus the screened remainder of rejected lots,
    ATI = n + (1 - Pa)(N - n), and average outgoing quality is the
    defectives expected to escape in accepted lots, over the lot.

    Escaped defectives differ by model. Binomial: the remainder is
    independent of the sample, so an accepted lot escapes
    p(N - n) defectives in expectation and Pa scales how often that
    happens. Hypergeometric: acceptance conditions the sample to
    k <= c defectives, which leaves D - k in the remainder, so the
    expectation sums (D - k) over the accepted sample outcomes
    instead of assuming the remainder still carries the lot rate.
    """
    sample, accept = plan.sample_size, plan.accept_no
    accepted = [
        (k, probability)
        for k, probability in pmf(model, lot_size, sample, rate_pct)
        if k <= accept
    ]
    acceptance = sum((probability for _, probability in accepted), Fraction(0))
    if model == "binomial":
        escaped = acceptance * Fraction(rate_pct) / 100 * (lot_size - sample)
    else:
        defectives = lot_defectives(lot_size, rate_pct)
        escaped = sum(
            (probability * (defectives - k) for k, probability in accepted), Fraction(0)
        )
    return OcPoint(
        rate_pct=rate_pct,
        acceptance=acceptance,
        aoq_pct=escaped * 100 / lot_size,
        average_total_inspection=Fraction(sample) + (1 - acceptance) * (lot_size - sample),
        escaped_defectives=escaped,
    )


def risk_points(
    lot_size: int, plan: SamplingPlan, aql_pct: Decimal, ltpd_pct: Decimal, model: str
) -> tuple[Fraction, Fraction]:
    """(producer risk %, consumer risk %) at the AQL and LTPD points.

    Producer risk alpha is the chance the plan rejects a lot that is
    exactly at the acceptable quality level, 1 - Pa(AQL); consumer
    risk beta is the chance it accepts a lot at the lot tolerance
    percent defective, Pa(LTPD). The two points anchor the OC curve:
    a plan is only as discriminating as the gap between them.
    """
    producer = (1 - oc_point(lot_size, plan, aql_pct, model).acceptance) * 100
    consumer = oc_point(lot_size, plan, ltpd_pct, model).acceptance * 100
    return producer, consumer


def oc_row(point: OcPoint, compare: OcPoint | None) -> Payload:
    row: Payload = {
        "defect_rate_pct": rate_text(point.rate_pct),
        "acceptance_probability": render(point.acceptance, "0.000001"),
        "aoq_pct": render(point.aoq_pct, "0.000001"),
        "average_total_inspection": render(point.average_total_inspection, "0.0001"),
        "expected_escaped_defectives": render(point.escaped_defectives, "0.0001"),
        "screening_share_pct": render((1 - point.acceptance) * 100, "0.0001"),
    }
    if compare is not None:
        row["compare_acceptance_probability"] = render(compare.acceptance, "0.000001")
        row["acceptance_delta"] = render(compare.acceptance - point.acceptance, "0.000001")
        row["compare_aoq_pct"] = render(compare.aoq_pct, "0.000001")
        row["compare_average_total_inspection"] = render(
            compare.average_total_inspection, "0.0001"
        )
    return row


def risk_summary(
    alt_producer: Fraction,
    alt_consumer: Fraction,
    producer_risk: Fraction,
    consumer_risk: Fraction,
) -> Payload:
    """An alternative plan's risks, deltas and dominance vs the single plan.

    Dominance needs both risks to fall; a plan that merely trades
    producer risk for consumer protection reads as the trade-off
    it is, however good its average sample number looks.
    """
    if alt_producer == producer_risk and alt_consumer == consumer_risk:
        dominance = "equivalent"
    elif alt_producer <= producer_risk and alt_consumer <= consumer_risk:
        dominance = "dominates"
    elif alt_producer >= producer_risk and alt_consumer >= consumer_risk:
        dominance = "dominated"
    else:
        dominance = "trade_off"
    return {
        "producer_risk_pct": render(alt_producer, "0.0001"),
        "consumer_risk_pct": render(alt_consumer, "0.0001"),
        "producer_risk_delta_pct": render(alt_producer - producer_risk, "0.0001"),
        "consumer_risk_delta_pct": render(alt_consumer - consumer_risk, "0.0001"),
        "balanced": (
            alt_producer <= PRODUCER_RISK_LIMIT_PCT
            and alt_consumer <= CONSUMER_RISK_LIMIT_PCT
        ),
        "risk_dominance": dominance,
    }


