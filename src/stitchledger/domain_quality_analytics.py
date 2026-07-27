"""Quality analytics: defect trend, inspector calibration, AQL OC curves.

Pareto and first-pass boards state where defects are. These boards
state where they are heading: category counts in the current window
against the prior window of equal length, and whether one
inspector's accept rate and defect density drift from the pooled
rate. The operating-characteristic analysis states what a sampling
plan itself does: how often it accepts lots at stated defect
rates, what risk that leaves each side, and what rectifying
inspection ships and costs in inspected pieces.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction
from math import comb

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.boards import board_row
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


def _render(value: Fraction, places: str) -> str:
    """Exact Fraction as Decimal text, half-up at the stated places."""
    with localcontext() as context:
        context.prec = 60
        rendered = v.quantize(Decimal(value.numerator) / Decimal(value.denominator), places)
    # A tiny negative delta rounds to -0.0000; the sign of a value
    # that renders as zero is noise, not information.
    return str(abs(rendered) if rendered == 0 else rendered)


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
    if model == "binomial":
        p = Fraction(rate_pct) / 100
        acceptance = sum(
            (Fraction(comb(sample, k)) * p**k * (1 - p) ** (sample - k)
             for k in range(accept + 1)),
            Fraction(0),
        )
        escaped = acceptance * p * (lot_size - sample)
    else:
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
        defectives = int(defectives_exact)
        total = comb(lot_size, sample)
        # Sample defectives k can only run where both choices exist:
        # at most D and at most n, at least the shortfall of good
        # pieces when the sample outruns the lot's good stock.
        low = max(0, sample - (lot_size - defectives))
        high = min(accept, defectives, sample)
        acceptance = Fraction(
            sum(comb(defectives, k) * comb(lot_size - defectives, sample - k)
                for k in range(low, high + 1)),
            total,
        )
        escaped = Fraction(
            sum(comb(defectives, k) * comb(lot_size - defectives, sample - k)
                * (defectives - k)
                for k in range(low, high + 1)),
            total,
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
) -> BoardResult:
    """Operating-characteristic analysis of an AQL sampling plan.

    For the stated plan (lot, sample, accept number -- as the
    aql-plan calculator derives them, or any plan under review):
    exact probability of acceptance at each stated defect rate,
    producer risk at the AQL point and consumer risk at the LTPD
    point against the conventional five and ten percent limits,
    and average outgoing quality with average total inspection
    under rectifying inspection. The verdict is risk_exceeded when
    either risk point passes its limit. --compare-plan 'sample:accept'
    simulates an alternative plan on the same lot and rates, with
    per-rate deltas and a risk-dominance judgement: an alternative
    dominates only when both risks fall, so a bigger sample that
    merely trades producer risk for consumer protection reads as
    the trade-off it is. Model binomial (default) or hypergeometric
    states what the defect rate means; see the module notes. Pure
    analysis: nothing is read from or written to the ledger.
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

    producer_risk, consumer_risk = _risk_points(lot, plan, aql, ltpd, chosen_model)
    balanced = (
        producer_risk <= _PRODUCER_RISK_LIMIT_PCT
        and consumer_risk <= _CONSUMER_RISK_LIMIT_PCT
    )
    rows = [
        _oc_row(
            _oc_point(lot, plan, rate, chosen_model),
            _oc_point(lot, alternative, rate, chosen_model) if alternative else None,
        )
        for rate in rates
    ]

    compare_payload: Payload | None = None
    if alternative is not None:
        alt_producer, alt_consumer = _risk_points(lot, alternative, aql, ltpd, chosen_model)
        if alt_producer == producer_risk and alt_consumer == consumer_risk:
            dominance = "equivalent"
        elif alt_producer <= producer_risk and alt_consumer <= consumer_risk:
            dominance = "dominates"
        elif alt_producer >= producer_risk and alt_consumer >= consumer_risk:
            dominance = "dominated"
        else:
            dominance = "trade_off"
        compare_payload = {
            "sample_size": alternative.sample_size,
            "accept_no": alternative.accept_no,
            "reject_no": alternative.accept_no + 1,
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
    }
