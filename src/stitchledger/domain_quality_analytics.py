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

from datetime import date, timedelta
from fractions import Fraction

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.domain_quality_adaptive_sampling import (
    checked_sequential_max,
    double_payload,
    parse_double_plan,
    sequential_payload,
)
from stitchledger.domain_quality_sampling import (
    CONSUMER_RISK_LIMIT_PCT,
    MODEL_BASIS,
    PRODUCER_RISK_LIMIT_PCT,
    checked_plan,
    oc_point,
    oc_row,
    parse_compare_plan,
    parse_defect_rates,
    rate_text,
    render,
    risk_points,
    risk_summary,
)
from stitchledger.domain_quality_switching_sim import parse_lot_history, switching_payload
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
    plan = checked_plan(lot, sample_size, accept_no)
    chosen_model = v.require_choice(model, "model", ("binomial", "hypergeometric"))
    rates = parse_defect_rates(defect_rates_pct)
    aql = v.decimal_range(aql_pct, "aql_pct", "0", "100")
    ltpd = v.decimal_range(ltpd_pct, "ltpd_pct", "0", "100")
    if ltpd <= aql:
        fail("ltpd_not_above_aql", "ltpd_pct must exceed aql_pct")
    alternative = parse_compare_plan(compare_plan, lot)
    double = parse_double_plan(double_plan, lot)
    sequential_max = checked_sequential_max(sequential_max_sample, lot, ltpd)
    history = parse_lot_history(lot_history)

    producer_risk, consumer_risk = risk_points(lot, plan, aql, ltpd, chosen_model)
    balanced = (
        producer_risk <= PRODUCER_RISK_LIMIT_PCT
        and consumer_risk <= CONSUMER_RISK_LIMIT_PCT
    )
    base_points = [oc_point(lot, plan, rate, chosen_model) for rate in rates]
    rows = [
        oc_row(
            point,
            oc_point(lot, alternative, point.rate_pct, chosen_model)
            if alternative
            else None,
        )
        for point in base_points
    ]

    compare_payload: Payload | None = None
    if alternative is not None:
        alt_producer, alt_consumer = risk_points(lot, alternative, aql, ltpd, chosen_model)
        compare_payload = {
            "sample_size": alternative.sample_size,
            "accept_no": alternative.accept_no,
            "reject_no": alternative.accept_no + 1,
            **risk_summary(alt_producer, alt_consumer, producer_risk, consumer_risk),
        }

    return ("plan_balanced" if balanced else "risk_exceeded"), {
        "model": chosen_model,
        "model_basis": MODEL_BASIS[chosen_model],
        "lot_size": lot,
        "sample_size": plan.sample_size,
        "accept_no": plan.accept_no,
        "reject_no": plan.accept_no + 1,
        "producer_point": {
            "defect_rate_pct": rate_text(aql),
            "acceptance_probability": render(1 - producer_risk / 100, "0.000001"),
            "producer_risk_pct": render(producer_risk, "0.0001"),
            "risk_limit_pct": render(PRODUCER_RISK_LIMIT_PCT, "0.01"),
        },
        "consumer_point": {
            "defect_rate_pct": rate_text(ltpd),
            "acceptance_probability": render(consumer_risk / 100, "0.000001"),
            "consumer_risk_pct": render(consumer_risk, "0.0001"),
            "risk_limit_pct": render(CONSUMER_RISK_LIMIT_PCT, "0.01"),
        },
        # How far apart the two anchor qualities sit: a ratio near
        # one asks the plan to discriminate finely and needs a large
        # sample to hold both risks down at once.
        "discrimination_ratio": render(Fraction(ltpd) / Fraction(aql), "0.0001"),
        "rows": rows,
        "compare_plan": compare_payload,
        "double_sampling": (
            double_payload(
                lot, double, rates, aql, ltpd, chosen_model, producer_risk, consumer_risk
            )
            if double is not None
            else None
        ),
        "sequential_sampling": (
            sequential_payload(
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
            switching_payload(
                history, [(point.rate_pct, point.acceptance) for point in base_points]
            )
            if history
            else None
        ),
    }
