"""Statistical quality arithmetic: control limits, agreement and severity."""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, d, grouped, i, pct, positive, positive_int
from stitchledger.errors import unusable

C = grouped("quality")

from stitchledger.calc_spc import SPC_CALCS  # noqa: E402


def p_chart_limits(values: Values) -> dict[str, object]:
    """Three-sigma control limits for a defect proportion p-chart.

    The centre line is the pooled defect rate; limits widen for small
    subgroups, which is why a single bad hour in a small sample is not
    automatically a special cause. The lower limit floors at zero.
    """
    inspected = i(values, "total_inspected")
    defects = i(values, "total_defects")
    subgroup = i(values, "subgroup_size")
    if inspected <= 0 or subgroup <= 0:
        raise unusable("out_of_range", "inspected and subgroup_size must be positive")
    if defects > inspected:
        raise unusable(
            "out_of_range", "total_defects cannot exceed total_inspected", field="total_defects"
        )
    p_bar = defects / inspected
    spread = 3 * math.sqrt(p_bar * (1 - p_bar) / subgroup)
    return {
        "centre_line_pct": v.quantize(Decimal(str(p_bar * 100)), "0.0001"),
        "upper_limit_pct": v.quantize(Decimal(str(min(p_bar + spread, 1) * 100)), "0.0001"),
        "lower_limit_pct": v.quantize(Decimal(str(max(p_bar - spread, 0) * 100)), "0.0001"),
        "subgroup_size": subgroup,
    }


def kappa_agreement(values: Values) -> dict[str, object]:
    """Cohen's kappa for two inspectors grading the same pieces.

    Raw agreement flatters when most pieces pass; kappa discounts the
    agreement expected by chance from each inspector's pass rate, so
    0.60 is the usual floor for trusting inline grading calls.
    """
    observed = Decimal(i(values, "observed_agreement_bp")) / 10000
    expected = Decimal(i(values, "expected_agreement_bp")) / 10000
    if expected >= 1:
        raise unusable(
            "out_of_range",
            "expected_agreement_bp must be below 10000",
            field="expected_agreement_bp",
        )
    kappa = (observed - expected) / (1 - expected)
    if kappa >= Decimal("0.80"):
        verdict = "almost_perfect"
    elif kappa >= Decimal("0.60"):
        verdict = "substantial"
    elif kappa >= Decimal("0.40"):
        verdict = "moderate"
    elif kappa >= 0:
        verdict = "fair_or_slight"
    else:
        verdict = "worse_than_chance"
    return {
        "kappa": v.quantize(kappa, "0.0001"),
        "observed_agreement_pct": pct(observed, Decimal(1)),
        "expected_agreement_pct": pct(expected, Decimal(1)),
        "verdict": verdict,
    }


def tolerance_stack(values: Values) -> dict[str, object]:
    """Worst-case and root-sum-square stack of equal tolerances.

    Pattern pieces that each vary by the stated tolerance stack
    linearly in the worst case but only with the square root of the
    component count statistically; clearance must cover the basis
    the buyer actually inspects against.
    """
    each = positive(values, "tolerance_each_mm")
    components = positive_int(values, "components")
    clearance = d(values, "clearance_mm")
    worst = each * components
    rss = each * Decimal(str(math.sqrt(components)))
    return {
        "worst_case_mm": v.quantize(worst, "0.0001"),
        "rss_mm": v.quantize(rss, "0.0001"),
        "clearance_mm": v.quantize(clearance, "0.0001"),
        "worst_case_margin_mm": v.quantize(clearance - worst, "0.0001"),
        "rss_margin_mm": v.quantize(clearance - rss, "0.0001"),
        "verdict": "fits_worst_case"
        if clearance >= worst
        else "fits_statistically"
        if clearance >= rss
        else "interference",
    }


def aql_switching(values: Values) -> dict[str, object]:
    """Next inspection severity from consecutive lot outcomes.

    Declared switching rule: five consecutive accepts move normal to
    reduced; two rejects in the last five lots move normal to
    tightened; five consecutive accepts under tightened return to
    normal. Anything else holds the current severity.
    """
    severity = str(values.get("severity", "normal"))
    if severity not in {"normal", "tightened", "reduced"}:
        raise unusable(
            "bad_choice", "severity must be normal, tightened or reduced", field="severity"
        )
    accepts = i(values, "consecutive_accepts")
    rejects = i(values, "rejects_in_last_five")
    if accepts < 0 or not 0 <= rejects <= 5:
        raise unusable("out_of_range", "accepts cannot be negative; rejects are within five lots")
    if severity == "normal" and rejects >= 2:
        nxt, reason = "tightened", "two rejects in five lots"
    elif severity == "normal" and accepts >= 5:
        nxt, reason = "reduced", "five consecutive accepts"
    elif severity == "tightened" and accepts >= 5:
        nxt, reason = "normal", "five consecutive accepts under tightened"
    elif severity == "reduced" and rejects >= 1:
        nxt, reason = "normal", "reject under reduced inspection"
    else:
        nxt, reason = severity, "no switching rule triggered"
    return {"current_severity": severity, "next_severity": nxt, "reason": reason}


def defect_severity_score(values: Values) -> dict[str, object]:
    """Weighted defect score per hundred inspected pieces.

    Critical defects weigh ten, major three, minor one, so a single
    critical defect cannot hide inside a low raw defect count.
    """
    inspected = Decimal(positive_int(values, "inspected"))
    critical = i(values, "critical")
    major = i(values, "major")
    minor = i(values, "minor")
    if min(critical, major, minor) < 0:
        raise unusable("out_of_range", "defect counts cannot be negative")
    weighted = Decimal(critical * 10 + major * 3 + minor)
    score = weighted / inspected * 100
    verdict = (
        "critical_present"
        if critical
        else "major_only"
        if major
        else "minor_only"
        if minor
        else "clean"
    )
    return {
        "weighted_defects": int(weighted),
        "score_per_hundred": v.quantize(score),
        "defects_per_hundred": v.quantize(Decimal(critical + major + minor) / inspected * 100),
        "verdict": verdict,
    }


def sample_lead_time(values: Values) -> dict[str, object]:
    """Approval lead time across expected sample rounds.

    Each round costs making days plus courier plus buyer review; the
    expected rounds (from the historical first-pass approval rate)
    decide whether sampling fits before the fabric booking deadline.
    """
    making = positive_int(values, "making_days")
    courier = i(values, "courier_days")
    review = positive_int(values, "review_days")
    first_pass_bp = i(values, "first_pass_bp")
    available = i(values, "available_days")
    if courier < 0 or available < 0 or not 0 < first_pass_bp <= 10_000:
        raise unusable("out_of_range", "days cannot be negative; first_pass_bp within 1..10000")
    per_round = making + courier + review
    expected_rounds = Decimal(10_000) / Decimal(first_pass_bp)
    expected_days = Decimal(per_round) * expected_rounds
    return {
        "days_per_round": per_round,
        "expected_rounds": v.quantize(expected_rounds, "0.01"),
        "expected_days": ceil(expected_days),
        "slack_days": available - ceil(expected_days),
        "verdict": "fits" if ceil(expected_days) <= available else "overruns",
    }


def approval_buffer(values: Values) -> dict[str, object]:
    """Buffer between PP approval and the cutting start date.

    Cutting cannot wait for approval, so the buffer is stated in days
    and as a share of the remaining production window; a negative
    buffer means the order is already planned to cut unapproved.
    """
    days_to_cutting = i(values, "days_to_cutting")
    approval_days = positive_int(values, "expected_approval_days")
    production_window = positive_int(values, "production_window_days")
    buffer_days = days_to_cutting - approval_days
    return {
        "buffer_days": buffer_days,
        "buffer_pct_of_window": pct(Decimal(buffer_days), Decimal(production_window)),
        "verdict": "safe"
        if buffer_days >= 3
        else ("tight" if buffer_days >= 0 else "cutting_at_risk"),
    }


def fit_iteration_cost(values: Values) -> dict[str, object]:
    """Cost of one fit iteration: sample making, courier and pattern work.

    Charged against the style development budget so a fourth fit round
    is a priced decision, not a free resubmission.
    """
    pieces = positive_int(values, "sample_pieces")
    making_cents = Decimal(positive_int(values, "making_cents_per_piece"))
    courier_cents = Decimal(i(values, "courier_cents"))
    pattern_hours = d(values, "pattern_hours")
    pattern_rate = Decimal(positive_int(values, "pattern_rate_cents_per_hour"))
    if courier_cents < 0 or pattern_hours < 0:
        raise unusable("out_of_range", "courier and pattern hours cannot be negative")
    making = making_cents * pieces
    pattern = pattern_hours * pattern_rate
    total = making + courier_cents + pattern
    return {
        "making_cents": ceil(making),
        "courier_cents": ceil(courier_cents),
        "pattern_cents": ceil(pattern),
        "total_cents": ceil(total),
        "total_usd": v.format_money(ceil(total)),
        "verdict": "priced",
    }


def size_set_coverage(values: Values) -> dict[str, object]:
    """Size-set sample coverage against the order size matrix.

    A size set that misses the extreme sizes hides grading problems;
    coverage counts sampled sizes and names whether both extremes of
    the ordered range were included.
    """
    ordered = positive_int(values, "ordered_sizes")
    sampled = i(values, "sampled_sizes")
    extremes = i(values, "extremes_sampled")
    if sampled < 0 or sampled > ordered or not 0 <= extremes <= 2:
        raise unusable("out_of_range", "sampled within ordered sizes; extremes within 0..2")
    return {
        "coverage_pct": pct(Decimal(sampled), Decimal(ordered)),
        "missing_sizes": ordered - sampled,
        "extremes_sampled": extremes,
        "verdict": "full" if sampled == ordered and extremes == 2 else "partial",
    }


QUALITY_STATS_CALCS: tuple[Calc, ...] = (
    C("p-chart-limits", "total_inspected:int total_defects:int subgroup_size:int", p_chart_limits),
    C("kappa-agreement", "observed_agreement_bp:bp expected_agreement_bp:bp", kappa_agreement),
    C("tolerance-stack", "tolerance_each_mm components:int clearance_mm", tolerance_stack),
    C(
        "aql-switching",
        "severity:text=normal consecutive_accepts:int rejects_in_last_five:int",
        aql_switching,
    ),
    C(
        "defect-severity-score",
        "inspected:int critical:int major:int minor:int",
        defect_severity_score,
    ),
    C(
        "sample-lead-time",
        "making_days:int courier_days:int review_days:int first_pass_bp:bp available_days:int",
        sample_lead_time,
    ),
    C(
        "approval-buffer",
        "days_to_cutting:int expected_approval_days:int production_window_days:int",
        approval_buffer,
    ),
    C(
        "fit-iteration-cost",
        "sample_pieces:int making_cents_per_piece:int courier_cents:int pattern_hours "
        "pattern_rate_cents_per_hour:int",
        fit_iteration_cost,
    ),
    C(
        "size-set-coverage",
        "ordered_sizes:int sampled_sizes:int extremes_sampled:int",
        size_set_coverage,
    ),
    *SPC_CALCS,
)
