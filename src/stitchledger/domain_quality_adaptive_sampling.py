"""Adaptive AQL sampling plans: double sampling and truncated SPRT.

Both answer "what if inspection adapts?" against the same stated
lot, rates and model as the single plan in domain_quality_sampling,
and both stay exact: double sampling sums the joint stage
distributions, and the sequential plan enumerates every
(inspected, defectives) path to its truncation point. No Monte
Carlo anywhere.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from math import log

from stitchledger import validate as v
from stitchledger.domain_quality_sampling import (
    CONSUMER_RISK_LIMIT_PCT,
    MAX_DOUBLE_STAGE,
    MAX_SEQUENTIAL_SAMPLE,
    PRODUCER_RISK_LIMIT_PCT,
    lot_defectives,
    pmf,
    rate_text,
    render,
    risk_summary,
)
from stitchledger.errors import fail
from stitchledger.render import Payload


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


def parse_double_plan(text: str, lot_size: int) -> _DoublePlan | None:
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
        first_sample=v.positive_int(first_sample, "double_plan", high=MAX_DOUBLE_STAGE),
        first_accept=v.nonnegative_int(first_accept, "double_plan"),
        first_reject=v.positive_int(first_reject, "double_plan"),
        second_sample=v.positive_int(second_sample, "double_plan", high=MAX_DOUBLE_STAGE),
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
    defectives = lot_defectives(lot_size, rate_pct) if model != "binomial" else 0
    # Binomial second-stage distribution is the same whatever the
    # first stage found; hypergeometric depends on what it removed.
    second_distributions: dict[int, list[tuple[int, Fraction]]] = {}
    for k, probability in pmf(model, lot_size, plan.first_sample, rate_pct):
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
                second_distributions[cache_key] = pmf(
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


def double_payload(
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
                "defect_rate_pct": rate_text(rate),
                "acceptance_probability": render(point.acceptance, "0.000001"),
                "accept_first_probability": render(point.accept_first, "0.000001"),
                "reject_first_probability": render(point.reject_first, "0.000001"),
                "continue_probability": render(point.continue_probability, "0.000001"),
                "accept_second_probability": render(point.accept_second, "0.000001"),
                "reject_second_probability": render(
                    point.continue_probability - point.accept_second, "0.000001"
                ),
                "average_sample_number": render(point.average_sample_number, "0.0001"),
                "aoq_pct": render(point.aoq_pct, "0.000001"),
                "average_total_inspection": render(
                    point.average_total_inspection, "0.0001"
                ),
                "expected_escaped_defectives": render(point.escaped_defectives, "0.0001"),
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
        "producer_average_sample_number": render(
            producer_point.average_sample_number, "0.0001"
        ),
        "consumer_average_sample_number": render(
            consumer_point.average_sample_number, "0.0001"
        ),
        **risk_summary(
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


def checked_sequential_max(value: int, lot_size: int, ltpd_pct: Decimal) -> int:
    """Truncation point for the sequential plan; zero means not stated."""
    maximum = v.nonnegative_int(value, "sequential_max_sample", high=MAX_SEQUENTIAL_SAMPLE)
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
    defectives = lot_defectives(lot_size, rate_pct) if model != "binomial" else 0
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


def sequential_payload(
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
    alpha = PRODUCER_RISK_LIMIT_PCT / 100
    beta = CONSUMER_RISK_LIMIT_PCT / 100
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
                "defect_rate_pct": rate_text(rate),
                "acceptance_probability": render(point.acceptance, "0.000001"),
                "rejection_probability": render(1 - point.acceptance, "0.000001"),
                "average_sample_number": render(point.average_sample_number, "0.0001"),
                "sample_saving_vs_single": render(
                    single_sample - point.average_sample_number, "0.0001"
                ),
                "truncated_probability": render(point.truncated, "0.000001"),
                "forced_accept_probability": render(point.forced_accept, "0.000001"),
                "forced_reject_probability": render(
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
        "producer_average_sample_number": render(
            producer_point.average_sample_number, "0.0001"
        ),
        "consumer_average_sample_number": render(
            consumer_point.average_sample_number, "0.0001"
        ),
        "producer_truncated_probability": render(producer_point.truncated, "0.000001"),
        "consumer_truncated_probability": render(consumer_point.truncated, "0.000001"),
        **risk_summary(
            (1 - producer_point.acceptance) * 100,
            consumer_point.acceptance * 100,
            producer_risk,
            consumer_risk,
        ),
        "rows": rows,
    }
