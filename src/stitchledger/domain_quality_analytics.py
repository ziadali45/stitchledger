"""Quality analytics: defect trend, inspector calibration, AQL OC curves.

Pareto and first-pass boards state where defects are. These boards
state where they are heading: category counts in the current window
against the prior window of equal length, and whether one
inspector's accept rate and defect density drift from the pooled
rate. The operating-characteristic analysis states what a sampling
plan itself does: how often it accepts lots at stated defect
rates, what risk that leaves each side, and what rectifying
inspection ships and costs in inspected pieces. The same analysis
also prices the two classic ways to inspect less than a fixed
sample -- a double-sampling plan with a continuation region and a
truncated sequential (Wald SPRT) plan -- and replays a stated lot
history through the normal/tightened/reduced switching rules,
with the exact probability of ending in each severity.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction
from math import comb, log

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.domain_switching import STATES, LotResult, SwitchingReplay
from stitchledger.errors import fail
from stitchledger.render import BoardResult, Payload
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session


def _window(as_of: date, window_days: int) -> tuple[date, date]:
    days = v.require_range(v.parse_int(window_days, "window_days"), "window_days", 1, 730)
    return as_of - timedelta(days=days), as_of - timedelta(days=2 * days)


defect_trend_board = board_row(
    "defect_trend_board",
    "SELECT d.category,"
    " SUM(CASE WHEN defect_day > ? AND defect_day <= ? THEN d.count ELSE 0 END)"
    "   AS current_defects,"
    " SUM(CASE WHEN defect_day > ? AND defect_day <= ? THEN d.count ELSE 0 END)"
    "   AS prior_defects,"
    " SUM(CASE WHEN defect_day > ? AND defect_day <= ? THEN d.count *"
    "   CASE d.severity WHEN 'critical' THEN 5 WHEN 'major' THEN 2 ELSE 1 END"
    "   ELSE 0 END) AS weighted_current,"
    " SUM(CASE WHEN defect_day > ? AND defect_day <= ?"
    "   AND d.severity = 'critical' THEN d.count ELSE 0 END)"
    "   AS critical_current"
    " FROM (SELECT *, COALESCE(i.inspected_date,"
    "     substr(i.created_at, 1, 10)) AS defect_day"
    "   FROM defect_records d"
    "   JOIN inspections i ON i.id = d.inspection_id) d"
    " WHERE defect_day > ? AND defect_day <= ?"
    " GROUP BY d.category ORDER BY current_defects DESC, d.category",
    "category; current_defects; prior_defects;"
    " change=current_defects - prior_defects;"
    " _change_pct=q(change * 100 / prior_defects) if prior_defects else None;"
    " change_pct=str(_change_pct) if _change_pct is not None else None;"
    " share_pct=pct_text(current_defects, total_current_defects);"
    " weighted_current; critical_current;"
    " state='rising' if current_defects >= 20"
    "   and (not prior_defects or _change_pct >= 25)"
    "   else 'cleared' if not current_defects and prior_defects"
    "   else 'falling' if prior_defects and _change_pct <= -25"
    "   else 'new' if not prior_defects and current_defects"
    "   else 'stable'",
    "'rising_defects' if n_state('rising')"
    " else 'no_defects'"
    "   if not total('current_defects') and not total('prior_defects')"
    " else 'improving'"
    "   if total('prior_defects')"
    "   and total('current_defects') * 4 <= total('prior_defects') * 3"
    " else 'stable'",
    "window_days=window_days;"
    " current_window=[current_start, as_of_text];"
    " prior_window=[prior_start, current_start];"
    " total_current=total('current_defects');"
    " total_prior=total('prior_defects');"
    " rising_categories=names_where('state', 'rising', 'category')",
    params=( "current_start",
        "as_of",
        "prior_start",
        "current_start",
        "current_start",
        "as_of",
        "current_start",
        "as_of",
        "prior_start",
        "as_of",
    ),
    board_params="window_days:int=90:1..730",
    derive="current_start=date_shift(as_of, -window_days);"
    " prior_start=date_shift(as_of, -2 * window_days)",
    doc="""Defect counts by category, current window against the prior one.

    A category is rising only with at least twenty current defects
    and a twenty-five percent increase, so small-count noise does not
    trigger a corrective-action meeting. Severity weighting uses the
    same critical/major/minor weights as defect costing.
    """,
)


inspector_calibration_board = board_row(
    "inspector_calibration_board",
    declared_sql("SELECT COALESCE(NULLIF(inspector, ''), 'unrecorded') AS inspector,"
    " COUNT(*) AS lots,", rt.ACCEPTED_CASE, rt.REJECTED_CASE,
    " COALESCE(SUM(sample_size), 0) AS sampled,"
    " COALESCE(SUM(defects_found), 0) AS defects"
    " FROM inspections WHERE status = 'closed'"
    " AND inspected_date IS NOT NULL"
    " AND inspected_date > ? AND inspected_date <= ?"
    " GROUP BY inspector ORDER BY lots DESC, inspector"),
    "inspector; lots; accepted; rejected;"
    " _accept_rate=accepted * 100 / lots if lots else dec(0);"
    " accept_rate_pct=str(q(_accept_rate)); sampled; defects;"
    " _dph=defects * 100 / sampled if sampled else dec(0);"
    " defects_per_hundred=str(q(_dph));"
    " _pooled=total_defects * 100 / total_sampled if total_sampled else dec(0);"
    " _ratio=_dph / _pooled if _pooled else dec(0);"
    " density_ratio=str(q(_ratio));"
    " state='insufficient_data' if lots < minimum"
    "   else 'lenient_suspect'"
    "     if _accept_rate >= 90 and _pooled and _ratio <= dec('0.5')"
    "   else 'harsh_suspect'"
    "     if _accept_rate <= 60 and _pooled and _ratio >= dec('1.5')"
    "   else 'calibrated'",
    "'calibration_review'"
    " if n_state('lenient_suspect') + n_state('harsh_suspect')"
    " else 'calibrated' if total('lots') else 'no_closed_inspections'",
    "window_days=window_days; min_lots=minimum; lots=total('lots');"
    " sampled=total('sampled'); defects=total('defects');"
    " pooled_defects_per_hundred=str(q(total('defects') * 100"
    "   / total('sampled'))) if total('sampled') else '0.00';"
    " suspects=[entry['inspector'] for entry in entries"
    "   if entry['state'] in ('lenient_suspect', 'harsh_suspect')]",
    params=("current_start", "as_of"),
    board_params="window_days:int=90:1..730; min_lots:int=3:1..100",
    derive="current_start=date_shift(as_of, -window_days); minimum=min_lots",
    doc="""Inspector accept rate and defect density against the pooled rate.

    An inspector is flagged only with enough closed lots to judge:
    lenient when almost everything passes while recorded defect
    density runs at half the pooled rate or less, harsh when most
    lots fail at one-and-a-half times the pooled density. The flag
    is a calibration review prompt, not a verdict on the person.
    """,
)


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
_PRODUCER_RISK_LIMIT_PCT = Fraction(5)
_CONSUMER_RISK_LIMIT_PCT = Fraction(10)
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
_MAX_DOUBLE_STAGE = 1000
_MAX_SEQUENTIAL_SAMPLE = 300
# A switching history is a stated sequence of lot outcomes; two
# hundred lots is years of shipments for one buyer and bounds the
# exact path enumeration behind the severity probabilities.
_MAX_LOT_HISTORY = 200

_MODEL_BASIS = {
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
class _SamplingPlan:
    """One single-sampling plan: inspect sample_size, accept at most accept_no."""

    sample_size: int
    accept_no: int


@dataclass(frozen=True)
class _OcPoint:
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


def _render_decimal(value: Decimal, places: str) -> str:
    rendered = v.quantize(value, places)
    # A tiny negative delta rounds to -0.0000; the sign of a value
    # that renders as zero is noise, not information.
    return str(abs(rendered) if rendered == 0 else rendered)


def _render(value: Fraction, places: str) -> str:
    """Exact Fraction as Decimal text, half-up at the stated places."""
    with localcontext() as context:
        context.prec = 60
        decimal_value = Decimal(value.numerator) / Decimal(value.denominator)
    return _render_decimal(decimal_value, places)


def _rate_text(rate_pct: Decimal) -> str:
    """Stated rate without trailing-zero noise: 2.50 reads back as 2.5."""
    return format(rate_pct.normalize(), "f")


def _checked_plan(lot_size: int, sample_size: object, accept_no: object) -> _SamplingPlan:
    sample = v.positive_int(sample_size, "sample_size", high=_MAX_SAMPLE_SIZE)
    accept = v.nonnegative_int(accept_no, "accept_no", high=_MAX_SAMPLE_SIZE)
    if sample > lot_size:
        fail("sample_exceeds_lot", "sample_size cannot exceed lot_size")
    if accept > sample:
        fail("accept_exceeds_sample", "accept_no cannot exceed sample_size")
    return _SamplingPlan(sample_size=sample, accept_no=accept)


def _parse_defect_rates(text: str) -> list[Decimal]:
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


def _parse_compare_plan(text: str, lot_size: int) -> _SamplingPlan | None:
    """The --compare-plan alternative as 'sample:accept', or None."""
    if not text.strip():
        return None
    sample_text, sep, accept_text = text.partition(":")
    if not sep or not sample_text.strip() or not accept_text.strip():
        fail("bad_compare_plan", "compare_plan must state 'sample:accept', like '125:10'")
    return _checked_plan(
        lot_size,
        v.parse_int(sample_text.strip(), "compare_plan"),
        v.parse_int(accept_text.strip(), "compare_plan"),
    )


def _lot_defectives(lot_size: int, rate_pct: Decimal) -> int:
    """Whole defectives a hypergeometric rate states, or a refusal.

    A rate that does not land on a whole defective count describes
    a different lot than the one stated, so it is refused rather
    than rounded (see the module notes).
    """
    defectives_exact = Fraction(rate_pct) * lot_size / 100
    if defectives_exact.denominator != 1:
        fail(
            "noninteger_lot_defectives",
            f"defect rate {_rate_text(rate_pct)}% of a {lot_size}-piece lot is "
            f"{_render(defectives_exact, '0.0001')} defectives; the hypergeometric "
            "model states a whole defective count, so state a rate that "
            "lands on one or use the binomial model",
            field="defect_rates_pct",
        )
    return int(defectives_exact)


def _pmf(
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
    defectives = _lot_defectives(lot_size, rate_pct) - drawn_defectives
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


def _oc_point(lot_size: int, plan: _SamplingPlan, rate_pct: Decimal, model: str) -> _OcPoint:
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
        for k, probability in _pmf(model, lot_size, sample, rate_pct)
        if k <= accept
    ]
    acceptance = sum((probability for _, probability in accepted), Fraction(0))
    if model == "binomial":
        escaped = acceptance * Fraction(rate_pct) / 100 * (lot_size - sample)
    else:
        defectives = _lot_defectives(lot_size, rate_pct)
        escaped = sum(
            (probability * (defectives - k) for k, probability in accepted), Fraction(0)
        )
    return _OcPoint(
        rate_pct=rate_pct,
        acceptance=acceptance,
        aoq_pct=escaped * 100 / lot_size,
        average_total_inspection=Fraction(sample) + (1 - acceptance) * (lot_size - sample),
        escaped_defectives=escaped,
    )


def _risk_points(
    lot_size: int, plan: _SamplingPlan, aql_pct: Decimal, ltpd_pct: Decimal, model: str
) -> tuple[Fraction, Fraction]:
    """(producer risk %, consumer risk %) at the AQL and LTPD points.

    Producer risk alpha is the chance the plan rejects a lot that is
    exactly at the acceptable quality level, 1 - Pa(AQL); consumer
    risk beta is the chance it accepts a lot at the lot tolerance
    percent defective, Pa(LTPD). The two points anchor the OC curve:
    a plan is only as discriminating as the gap between them.
    """
    producer = (1 - _oc_point(lot_size, plan, aql_pct, model).acceptance) * 100
    consumer = _oc_point(lot_size, plan, ltpd_pct, model).acceptance * 100
    return producer, consumer


def _oc_row(point: _OcPoint, compare: _OcPoint | None) -> Payload:
    row: Payload = {
        "defect_rate_pct": _rate_text(point.rate_pct),
        "acceptance_probability": _render(point.acceptance, "0.000001"),
        "aoq_pct": _render(point.aoq_pct, "0.000001"),
        "average_total_inspection": _render(point.average_total_inspection, "0.0001"),
        "expected_escaped_defectives": _render(point.escaped_defectives, "0.0001"),
        "screening_share_pct": _render((1 - point.acceptance) * 100, "0.0001"),
    }
    if compare is not None:
        row["compare_acceptance_probability"] = _render(compare.acceptance, "0.000001")
        row["acceptance_delta"] = _render(compare.acceptance - point.acceptance, "0.000001")
        row["compare_aoq_pct"] = _render(compare.aoq_pct, "0.000001")
        row["compare_average_total_inspection"] = _render(
            compare.average_total_inspection, "0.0001"
        )
    return row


# --- Double-sampling, sequential and switching analysis ------------------
#
# All three answer "what if inspection adapts?" against the same
# stated lot, rates and model as the single plan above, and all
# three stay exact: double-sampling sums the joint stage
# distributions, the sequential plan enumerates every
# (inspected, defectives) path to its truncation point, and the
# switching simulation enumerates every accept/reject path over
# the stated history length. No Monte Carlo anywhere.


def _risk_summary(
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
        "producer_risk_pct": _render(alt_producer, "0.0001"),
        "consumer_risk_pct": _render(alt_consumer, "0.0001"),
        "producer_risk_delta_pct": _render(alt_producer - producer_risk, "0.0001"),
        "consumer_risk_delta_pct": _render(alt_consumer - consumer_risk, "0.0001"),
        "balanced": (
            alt_producer <= _PRODUCER_RISK_LIMIT_PCT
            and alt_consumer <= _CONSUMER_RISK_LIMIT_PCT
        ),
        "risk_dominance": dominance,
    }


@dataclass(frozen=True)
class _DoublePlan:
    """Double-sampling plan n1:c1:r1:n2:c2.

    Accept on the first sample at most c1 defectives, reject at
    least r1, otherwise draw a second sample and accept when the
    combined defectives are at most c2.
    """

    first_sample: int
    first_accept: int
    first_reject: int
    second_sample: int
    second_accept: int


@dataclass(frozen=True)
class _DoublePoint:
    acceptance: Fraction
    accept_first: Fraction
    reject_first: Fraction
    continue_probability: Fraction
    accept_second: Fraction
    average_sample_number: Fraction
    aoq_pct: Fraction
    average_total_inspection: Fraction
    escaped_defectives: Fraction


def _parse_double_plan(text: str, lot_size: int) -> _DoublePlan | None:
    """The --double-plan alternative as 'n1:c1:r1:n2:c2', or None."""
    if not text.strip():
        return None
    parts = [part.strip() for part in text.split(":")]
    if len(parts) != 5 or any(not part for part in parts):
        fail(
            "bad_double_plan",
            "double_plan must state 'n1:c1:r1:n2:c2', like '50:2:6:50:6'",
            field="double_plan",
        )
    first_sample, first_accept, first_reject, second_sample, second_accept = (
        v.parse_int(part, "double_plan") for part in parts
    )
    plan = _DoublePlan(
        first_sample=v.positive_int(first_sample, "double_plan", high=_MAX_DOUBLE_STAGE),
        first_accept=v.nonnegative_int(first_accept, "double_plan"),
        first_reject=v.positive_int(first_reject, "double_plan"),
        second_sample=v.positive_int(second_sample, "double_plan", high=_MAX_DOUBLE_STAGE),
        second_accept=v.nonnegative_int(second_accept, "double_plan"),
    )
    if plan.first_sample + plan.second_sample > lot_size:
        fail("sample_exceeds_lot", "double_plan samples together cannot exceed lot_size")
    # Each refusal names a plan that cannot do what double sampling
    # is for: no continuation region, a reject number the first
    # sample cannot reach, or a combined accept number no
    # continuation outcome could ever meet.
    if plan.first_accept + 1 >= plan.first_reject:
        fail(
            "bad_double_plan",
            "double_plan needs a continuation region: c1 + 1 < r1",
            field="double_plan",
        )
    if plan.first_reject > plan.first_sample + 1:
        fail("bad_double_plan", "double_plan r1 cannot exceed n1 + 1", field="double_plan")
    if plan.second_accept <= plan.first_accept:
        fail(
            "bad_double_plan",
            "double_plan c2 must exceed c1 or no second sample can accept",
            field="double_plan",
        )
    if plan.second_accept > plan.first_sample + plan.second_sample:
        fail(
            "bad_double_plan",
            "double_plan c2 cannot exceed n1 + n2",
            field="double_plan",
        )
    return plan


def _double_point(
    lot_size: int, plan: _DoublePlan, rate_pct: Decimal, model: str
) -> _DoublePoint:
    """Exact stage probabilities, ASN and rectifying cost at one rate.

    The second stage is conditional on the first: binomial draws
    are independent, hypergeometric draws come from the remainder
    the first sample left. Rectifying inspection then screens a
    rejected lot whole, so ATI charges the full lot on rejection,
    only the inspected stages on acceptance; escaped defectives
    are what the uninspected remainder of an accepted lot carries.
    """
    accept_first = reject_first = continue_probability = Fraction(0)
    accept_second = escaped = Fraction(0)
    defectives = _lot_defectives(lot_size, rate_pct) if model != "binomial" else 0
    # Binomial second-stage distribution is the same whatever the
    # first stage found; hypergeometric depends on what it removed.
    second_distributions: dict[int, list[tuple[int, Fraction]]] = {}
    for k, probability in _pmf(model, lot_size, plan.first_sample, rate_pct):
        if k <= plan.first_accept:
            accept_first += probability
            if model != "binomial":
                escaped += probability * (defectives - k)
        elif k >= plan.first_reject:
            reject_first += probability
        else:
            continue_probability += probability
            cache_key = k if model != "binomial" else 0
            if cache_key not in second_distributions:
                second_distributions[cache_key] = _pmf(
                    model,
                    lot_size,
                    plan.second_sample,
                    rate_pct,
                    drawn=plan.first_sample,
                    drawn_defectives=k,
                )
            for j, second_probability in second_distributions[cache_key]:
                if k + j <= plan.second_accept:
                    joint = probability * second_probability
                    accept_second += joint
                    if model != "binomial":
                        escaped += joint * (defectives - k - j)
    acceptance = accept_first + accept_second
    if model == "binomial":
        rate = Fraction(rate_pct) / 100
        escaped = rate * (
            accept_first * (lot_size - plan.first_sample)
            + accept_second * (lot_size - plan.first_sample - plan.second_sample)
        )
    return _DoublePoint(
        acceptance=acceptance,
        accept_first=accept_first,
        reject_first=reject_first,
        continue_probability=continue_probability,
        accept_second=accept_second,
        average_sample_number=(
            plan.first_sample + plan.second_sample * continue_probability
        ),
        aoq_pct=escaped * 100 / lot_size,
        average_total_inspection=(
            accept_first * plan.first_sample
            + accept_second * (plan.first_sample + plan.second_sample)
            + (1 - acceptance) * lot_size
        ),
        escaped_defectives=escaped,
    )


def _double_payload(
    lot_size: int,
    plan: _DoublePlan,
    rates: list[Decimal],
    aql_pct: Decimal,
    ltpd_pct: Decimal,
    model: str,
    producer_risk: Fraction,
    consumer_risk: Fraction,
) -> Payload:
    producer_point = _double_point(lot_size, plan, aql_pct, model)
    consumer_point = _double_point(lot_size, plan, ltpd_pct, model)
    rows: list[Payload] = []
    for rate in rates:
        point = _double_point(lot_size, plan, rate, model)
        rows.append(
            {
                "defect_rate_pct": _rate_text(rate),
                "acceptance_probability": _render(point.acceptance, "0.000001"),
                "accept_first_probability": _render(point.accept_first, "0.000001"),
                "reject_first_probability": _render(point.reject_first, "0.000001"),
                "continue_probability": _render(point.continue_probability, "0.000001"),
                "accept_second_probability": _render(point.accept_second, "0.000001"),
                "reject_second_probability": _render(
                    point.continue_probability - point.accept_second, "0.000001"
                ),
                "average_sample_number": _render(point.average_sample_number, "0.0001"),
                "aoq_pct": _render(point.aoq_pct, "0.000001"),
                "average_total_inspection": _render(
                    point.average_total_inspection, "0.0001"
                ),
                "expected_escaped_defectives": _render(point.escaped_defectives, "0.0001"),
            }
        )
    return {
        "basis": (
            "Double sampling n1:c1:r1:n2:c2: accept at most c1 defectives in "
            "the first sample, reject at least r1, otherwise draw the second "
            "sample and accept at most c2 combined. Probabilities are the "
            "exact joint stage distributions under the stated model; ASN "
            "charges the second sample only on continuation, and rectifying "
            "ATI/AOQ follow the single-plan definitions."
        ),
        "first_sample": plan.first_sample,
        "first_accept": plan.first_accept,
        "first_reject": plan.first_reject,
        "second_sample": plan.second_sample,
        "second_accept": plan.second_accept,
        "producer_average_sample_number": _render(
            producer_point.average_sample_number, "0.0001"
        ),
        "consumer_average_sample_number": _render(
            consumer_point.average_sample_number, "0.0001"
        ),
        **_risk_summary(
            (1 - producer_point.acceptance) * 100,
            consumer_point.acceptance * 100,
            producer_risk,
            consumer_risk,
        ),
        "rows": rows,
    }


@dataclass(frozen=True)
class _SequentialPoint:
    acceptance: Fraction
    average_sample_number: Fraction
    truncated: Fraction
    forced_accept: Fraction


def _checked_sequential_max(value: int, lot_size: int, ltpd_pct: Decimal) -> int:
    """Truncation point for the sequential plan; zero means not stated."""
    maximum = v.nonnegative_int(value, "sequential_max_sample", high=_MAX_SEQUENTIAL_SAMPLE)
    if not maximum:
        return 0
    if maximum > lot_size:
        fail(
            "sequential_exceeds_lot",
            "sequential_max_sample cannot exceed lot_size",
            field="sequential_max_sample",
        )
    if ltpd_pct >= 100:
        # The likelihood ratio needs a good piece to be possible
        # under the consumer point; at 100% defective every plan
        # rejects on the first piece and there is nothing to design.
        fail(
            "bad_sequential_plan",
            "sequential sampling needs ltpd_pct below 100",
            field="ltpd_pct",
        )
    return maximum


def _likelihood_ratio(inspected: int, defectives: int, p0: Fraction, p1: Fraction) -> Fraction:
    return (p1 / p0) ** defectives * ((1 - p1) / (1 - p0)) ** (inspected - defectives)


def _boundary_max(
    inspected: int, threshold: Fraction, p0: Fraction, p1: Fraction, *, strict: bool
) -> int:
    """Most defectives in ``inspected`` pieces under a likelihood-ratio bound.

    A float logarithm only locates the candidate; the exact
    rational likelihood ratio then steps it to the true boundary,
    so no quoted decision ever rests on floating point.
    """
    slope = log(float(p1 / p0)) - log(float((1 - p1) / (1 - p0)))
    intercept = log(float(threshold)) - inspected * log(float((1 - p1) / (1 - p0)))
    candidate = max(-1, min(inspected, int(intercept / slope)))

    def within(defectives: int) -> bool:
        ratio = _likelihood_ratio(inspected, defectives, p0, p1)
        return ratio < threshold if strict else ratio <= threshold

    while candidate < inspected and within(candidate + 1):
        candidate += 1
    while candidate >= 0 and not within(candidate):
        candidate -= 1
    return candidate


def _sequential_point(
    lot_size: int,
    max_sample: int,
    rate_pct: Decimal,
    model: str,
    thresholds: tuple[list[int], list[int], int],
) -> _SequentialPoint:
    """Exact acceptance, ASN and truncation mass of the truncated SPRT.

    Every continuing (inspected, defectives) state carries its
    exact path probability forward one piece at a time; Wald
    boundaries absorb into accept/reject, and whatever still
    continues at the truncation point is forced by which anchor
    quality the evidence favours (likelihood ratio at most one
    accepts). Hypergeometric paths draw without replacement from
    the stated finite lot, binomial paths at the process rate.
    """
    accept_max, reject_min, forced_accept_max = thresholds
    defectives = _lot_defectives(lot_size, rate_pct) if model != "binomial" else 0
    rate = Fraction(rate_pct) / 100
    continuing: dict[int, Fraction] = {0: Fraction(1)}
    acceptance = average_sample_number = truncated = forced_accept = Fraction(0)
    for inspected in range(1, max_sample + 1):
        following: dict[int, Fraction] = {}
        for found, probability in continuing.items():
            if model == "binomial":
                defective_probability = rate
            else:
                defective_probability = Fraction(
                    defectives - found, lot_size - inspected + 1
                )
            for is_defective, branch in (
                (1, defective_probability),
                (0, 1 - defective_probability),
            ):
                if not branch:
                    continue
                path = probability * branch
                total_found = found + is_defective
                if total_found <= accept_max[inspected]:
                    acceptance += path
                    average_sample_number += path * inspected
                elif total_found >= reject_min[inspected]:
                    average_sample_number += path * inspected
                elif inspected == max_sample:
                    truncated += path
                    average_sample_number += path * inspected
                    if total_found <= forced_accept_max:
                        acceptance += path
                        forced_accept += path
                else:
                    following[total_found] = following.get(total_found, Fraction(0)) + path
        continuing = following
        if not continuing:
            break
    return _SequentialPoint(
        acceptance=acceptance,
        average_sample_number=average_sample_number,
        truncated=truncated,
        forced_accept=forced_accept,
    )


def _sequential_payload(
    lot_size: int,
    max_sample: int,
    single_sample: int,
    rates: list[Decimal],
    aql_pct: Decimal,
    ltpd_pct: Decimal,
    model: str,
    producer_risk: Fraction,
    consumer_risk: Fraction,
) -> Payload:
    # Wald boundaries from the same conventional risk limits the
    # single plan is judged against: alpha at the AQL anchor,
    # beta at the LTPD anchor. Truncation and discreteness move
    # the achieved risks off those nominal values, which is why
    # they are computed exactly rather than quoted as alpha/beta.
    alpha = _PRODUCER_RISK_LIMIT_PCT / 100
    beta = _CONSUMER_RISK_LIMIT_PCT / 100
    accept_ratio = beta / (1 - alpha)
    reject_ratio = (1 - beta) / alpha
    p0 = Fraction(aql_pct) / 100
    p1 = Fraction(ltpd_pct) / 100
    thresholds = (
        [_boundary_max(m, accept_ratio, p0, p1, strict=False) for m in range(max_sample + 1)],
        [
            _boundary_max(m, reject_ratio, p0, p1, strict=True) + 1
            for m in range(max_sample + 1)
        ],
        _boundary_max(max_sample, Fraction(1), p0, p1, strict=False),
    )
    producer_point = _sequential_point(lot_size, max_sample, aql_pct, model, thresholds)
    consumer_point = _sequential_point(lot_size, max_sample, ltpd_pct, model, thresholds)
    rows: list[Payload] = []
    for rate in rates:
        point = _sequential_point(lot_size, max_sample, rate, model, thresholds)
        rows.append(
            {
                "defect_rate_pct": _rate_text(rate),
                "acceptance_probability": _render(point.acceptance, "0.000001"),
                "rejection_probability": _render(1 - point.acceptance, "0.000001"),
                "average_sample_number": _render(point.average_sample_number, "0.0001"),
                "sample_saving_vs_single": _render(
                    single_sample - point.average_sample_number, "0.0001"
                ),
                "truncated_probability": _render(point.truncated, "0.000001"),
                "forced_accept_probability": _render(point.forced_accept, "0.000001"),
                "forced_reject_probability": _render(
                    point.truncated - point.forced_accept, "0.000001"
                ),
            }
        )
    return {
        "basis": (
            "Truncated Wald sequential probability ratio test between the AQL "
            "and LTPD anchor qualities, with boundaries from the conventional "
            "five percent producer and ten percent consumer risk limits: "
            "inspect piece by piece, accept when the likelihood ratio falls "
            "to the accept bound, reject when it reaches the reject bound, "
            "and at the truncation point decide for whichever anchor the "
            "evidence favours. Acceptance and ASN enumerate every path "
            "exactly under the stated model, so achieved risks differ from "
            "the nominal limits by truncation and discreteness."
        ),
        "max_sample": max_sample,
        "accept_likelihood_ratio_max": (
            f"{accept_ratio.numerator}/{accept_ratio.denominator}"
        ),
        "reject_likelihood_ratio_min": (
            f"{reject_ratio.numerator}/{reject_ratio.denominator}"
            if reject_ratio.denominator != 1
            else str(reject_ratio.numerator)
        ),
        "producer_average_sample_number": _render(
            producer_point.average_sample_number, "0.0001"
        ),
        "consumer_average_sample_number": _render(
            consumer_point.average_sample_number, "0.0001"
        ),
        "producer_truncated_probability": _render(producer_point.truncated, "0.000001"),
        "consumer_truncated_probability": _render(consumer_point.truncated, "0.000001"),
        **_risk_summary(
            (1 - producer_point.acceptance) * 100,
            consumer_point.acceptance * 100,
            producer_risk,
            consumer_risk,
        ),
        "rows": rows,
    }


# A switching replay snapshot: everything the next lot's judgement
# reads. Switch counts and trigger text are reporting, not state.
_Snapshot = tuple[str, tuple[str, ...], int, int]
# Path-enumeration key: snapshot plus ever-tightened / ever-reduced.
_PathKey = tuple[_Snapshot, bool, bool]


def _parse_lot_history(text: str) -> list[str]:
    """The --lot-history sequence as accept/reject results, oldest first."""
    stated = text.strip().upper()
    if not stated:
        return []
    if len(stated) > _MAX_LOT_HISTORY or any(letter not in "AR" for letter in stated):
        fail(
            "bad_lot_history",
            "lot_history must state up to "
            f"{_MAX_LOT_HISTORY} lot outcomes as A (accept) and R (reject), "
            "like 'AAARAAAAAA'",
            field="lot_history",
        )
    return ["accept" if letter == "A" else "reject" for letter in stated]


def _snapshot(replay: SwitchingReplay) -> _Snapshot:
    return (
        replay.state,
        tuple(replay.normal_window),
        replay.accept_run,
        replay.tightened_rejects,
    )


def _restore(snapshot: _Snapshot) -> SwitchingReplay:
    replay = SwitchingReplay()
    replay.state = snapshot[0]
    replay.normal_window = list(snapshot[1])
    replay.accept_run = snapshot[2]
    replay.tightened_rejects = snapshot[3]
    return replay


def _path_probability(counts: list[int], acceptance: Fraction, horizon: int) -> Decimal:
    """Exact path counts priced at one per-lot acceptance probability.

    ``counts[a]`` is the number of accept/reject paths reaching a
    state with ``a`` accepts, enumerated as integers; the price
    sum_a counts[a] q^a (1-q)^(horizon-a) is evaluated in
    eighty-digit Decimal, so the only rounding is the rendering.
    """
    with localcontext() as context:
        context.prec = 80
        q = Decimal(acceptance.numerator) / Decimal(acceptance.denominator)
        total = sum(
            (
                Decimal(count) * q**accepts * (1 - q) ** (horizon - accepts)
                for accepts, count in enumerate(counts)
                if count
            ),
            Decimal(0),
        )
    return total


def _switching_payload(
    history: list[str], base_acceptance: list[tuple[Decimal, Fraction]]
) -> Payload:
    """Replay a stated history, then price severity over the same horizon.

    The replay applies the declared switching rules (the same
    replay the switching board uses) lot by lot. The probability
    rows enumerate every accept/reject path of the same length
    starting from normal, holding each lot's acceptance
    probability at the stated single plan's Pa for that rate:
    severity-specific plans are not stated, so the simulation
    isolates the switching dynamics rather than inventing
    tightened and reduced plans.
    """
    replay = SwitchingReplay()
    trace: list[Payload] = []
    lots_by_state: dict[str, int] = dict.fromkeys(STATES, 0)
    for index, result in enumerate(history, start=1):
        before, after, trigger = replay.judge(
            LotResult(code=f"lot-{index}", po="", inspected_date="", result=result)
        )
        lots_by_state[before] += 1
        trace.append(
            {
                "lot": index,
                "result": result,
                "state_before": before,
                "state_after": after,
                "trigger": trigger,
            }
        )

    horizon = len(history)
    # Path counts by (snapshot, ever tightened, ever reduced),
    # indexed by accepts so far; see _path_probability.
    paths: dict[_PathKey, list[int]] = {
        (_snapshot(SwitchingReplay()), False, False): [1]
    }
    for step in range(horizon):
        following: dict[_PathKey, list[int]] = {}
        for (snapshot, ever_tightened, ever_reduced), counts in paths.items():
            for result in ("accept", "reject"):
                advanced = _restore(snapshot)
                advanced.judge(
                    LotResult(code="lot", po="", inspected_date="", result=result)
                )
                key = (
                    _snapshot(advanced),
                    ever_tightened or advanced.state == "tightened",
                    ever_reduced or advanced.state == "reduced",
                )
                merged = following.setdefault(key, [0] * (step + 2))
                shift = 1 if result == "accept" else 0
                for accepts, count in enumerate(counts):
                    if count:
                        merged[accepts + shift] += count
        paths = following

    def aggregate(wanted: Callable[[_PathKey], bool]) -> list[int]:
        total = [0] * (horizon + 1)
        for key, counts in paths.items():
            if wanted(key):
                for accepts, count in enumerate(counts):
                    total[accepts] += count
        return total

    def state_counts(state: str) -> list[int]:
        return aggregate(lambda key: key[0][0] == state)

    accepted = history.count("accept")
    rejected = horizon - accepted
    rate_rows: list[Payload] = []
    for rate, acceptance in base_acceptance:
        with localcontext() as context:
            context.prec = 80
            q = Decimal(acceptance.numerator) / Decimal(acceptance.denominator)
            observed = q**accepted * (1 - q) ** rejected
            at_least_observed_rejects = sum(
                (
                    Decimal(comb(horizon, rejects))
                    * (1 - q) ** rejects
                    * q ** (horizon - rejects)
                    for rejects in range(rejected, horizon + 1)
                ),
                Decimal(0),
            )
        rate_rows.append(
            {
                "defect_rate_pct": _rate_text(rate),
                "acceptance_probability_per_lot": _render(acceptance, "0.000001"),
                "expected_accepted_lots": _render(acceptance * horizon, "0.0001"),
                "state_probabilities": {
                    state: _render_decimal(
                        _path_probability(
                            state_counts(state),
                            acceptance,
                            horizon,
                        ),
                        "0.000001",
                    )
                    for state in STATES
                },
                "ever_tightened_probability": _render_decimal(
                    _path_probability(aggregate(lambda key: key[1]), acceptance, horizon),
                    "0.000001",
                ),
                "ever_reduced_probability": _render_decimal(
                    _path_probability(aggregate(lambda key: key[2]), acceptance, horizon),
                    "0.000001",
                ),
                "observed_history_probability": _render_decimal(observed, "0.000001"),
                "at_least_observed_rejects_probability": _render_decimal(
                    at_least_observed_rejects, "0.000001"
                ),
            }
        )
    return {
        "basis": (
            "Switching replay under the declared rules: normal to tightened "
            "on two rejects in five consecutive lots, tightened to normal "
            "after five consecutive accepts, tightened to discontinued "
            "after five cumulative tightened rejects, normal to reduced "
            "after ten consecutive accepts, reduced to normal on a reject. "
            "Probability rows enumerate every accept/reject path of the "
            "stated history length from normal, holding per-lot acceptance "
            "at the stated single plan's Pa for that rate, since no "
            "severity-specific plans are stated."
        ),
        "history": "".join("A" if result == "accept" else "R" for result in history),
        "lots": horizon,
        "accepted": accepted,
        "rejected": rejected,
        "switches": replay.switches,
        "final_state": replay.state,
        "last_trigger": replay.last_trigger,
        "lots_by_state": lots_by_state,
        "rows": trace,
        "rate_rows": rate_rows,
    }


def aql_oc_analysis(
    session: Session,
    *,
    lot_size: int,
    sample_size: int,
    accept_no: int,
    defect_rates_pct: str = "1,2.5,5,10",
    aql_pct: str = "2.5",
    ltpd_pct: str = "10",
    model: str = "binomial",
    compare_plan: str = "",
    double_plan: str = "",
    sequential_max_sample: int = 0,
    lot_history: str = "",
) -> BoardResult:
    """Operating-characteristic analysis of an AQL sampling plan.

    For the stated plan (lot, sample, accept number -- as the
    aql-plan calculator derives them, or any plan under review):
    exact probability of acceptance at each stated defect rate,
    producer risk at the AQL point and consumer risk at the LTPD
    point against the conventional five and ten percent limits,
    and average outgoing quality with average total inspection
    under rectifying inspection. The verdict is risk_exceeded when
    either risk point passes its limit, and stays the single
    plan's verdict whatever alternatives are also priced.
    --compare-plan 'sample:accept' simulates an alternative single
    plan on the same lot and rates, with per-rate deltas and a
    risk-dominance judgement: an alternative dominates only when
    both risks fall, so a bigger sample that merely trades
    producer risk for consumer protection reads as the trade-off
    it is. --double-plan 'n1:c1:r1:n2:c2' prices a double-sampling
    plan (stage probabilities, ASN, rectifying ATI/AOQ, risks)
    and --sequential-max-sample a truncated Wald SPRT between the
    AQL and LTPD anchors (exact acceptance and ASN per rate);
    --lot-history 'AAAR...' replays stated lot outcomes through
    the normal/tightened/reduced switching rules and prices the
    severity distribution over the same horizon. Model binomial
    (default) or hypergeometric states what the defect rate
    means; see the module notes. Pure analysis: nothing is read
    from or written to the ledger.
    """
    del session  # stated plan in, exact arithmetic out; no ledger access
    lot = v.positive_int(lot_size, "lot_size")
    plan = _checked_plan(lot, sample_size, accept_no)
    chosen_model = v.require_choice(model, "model", ("binomial", "hypergeometric"))
    rates = _parse_defect_rates(defect_rates_pct)
    aql = v.decimal_range(aql_pct, "aql_pct", "0", "100")
    ltpd = v.decimal_range(ltpd_pct, "ltpd_pct", "0", "100")
    if ltpd <= aql:
        fail("ltpd_not_above_aql", "ltpd_pct must exceed aql_pct")
    alternative = _parse_compare_plan(compare_plan, lot)
    double = _parse_double_plan(double_plan, lot)
    sequential_max = _checked_sequential_max(sequential_max_sample, lot, ltpd)
    history = _parse_lot_history(lot_history)

    producer_risk, consumer_risk = _risk_points(lot, plan, aql, ltpd, chosen_model)
    balanced = (
        producer_risk <= _PRODUCER_RISK_LIMIT_PCT
        and consumer_risk <= _CONSUMER_RISK_LIMIT_PCT
    )
    base_points = [_oc_point(lot, plan, rate, chosen_model) for rate in rates]
    rows = [
        _oc_row(
            point,
            _oc_point(lot, alternative, point.rate_pct, chosen_model)
            if alternative
            else None,
        )
        for point in base_points
    ]

    compare_payload: Payload | None = None
    if alternative is not None:
        alt_producer, alt_consumer = _risk_points(lot, alternative, aql, ltpd, chosen_model)
        compare_payload = {
            "sample_size": alternative.sample_size,
            "accept_no": alternative.accept_no,
            "reject_no": alternative.accept_no + 1,
            **_risk_summary(alt_producer, alt_consumer, producer_risk, consumer_risk),
        }

    return ("plan_balanced" if balanced else "risk_exceeded"), {
        "model": chosen_model,
        "model_basis": _MODEL_BASIS[chosen_model],
        "lot_size": lot,
        "sample_size": plan.sample_size,
        "accept_no": plan.accept_no,
        "reject_no": plan.accept_no + 1,
        "producer_point": {
            "defect_rate_pct": _rate_text(aql),
            "acceptance_probability": _render(1 - producer_risk / 100, "0.000001"),
            "producer_risk_pct": _render(producer_risk, "0.0001"),
            "risk_limit_pct": _render(_PRODUCER_RISK_LIMIT_PCT, "0.01"),
        },
        "consumer_point": {
            "defect_rate_pct": _rate_text(ltpd),
            "acceptance_probability": _render(consumer_risk / 100, "0.000001"),
            "consumer_risk_pct": _render(consumer_risk, "0.0001"),
            "risk_limit_pct": _render(_CONSUMER_RISK_LIMIT_PCT, "0.01"),
        },
        # How far apart the two anchor qualities sit: a ratio near
        # one asks the plan to discriminate finely and needs a large
        # sample to hold both risks down at once.
        "discrimination_ratio": _render(Fraction(ltpd) / Fraction(aql), "0.0001"),
        "rows": rows,
        "compare_plan": compare_payload,
        "double_sampling": (
            _double_payload(
                lot, double, rates, aql, ltpd, chosen_model, producer_risk, consumer_risk
            )
            if double is not None
            else None
        ),
        "sequential_sampling": (
            _sequential_payload(
                lot,
                sequential_max,
                plan.sample_size,
                rates,
                aql,
                ltpd,
                chosen_model,
                producer_risk,
                consumer_risk,
            )
            if sequential_max
            else None
        ),
        "switching_simulation": (
            _switching_payload(
                history, [(point.rate_pct, point.acceptance) for point in base_points]
            )
            if history
            else None
        ),
    }
