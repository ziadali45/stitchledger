"""Statistical quality arithmetic: control limits, agreement and severity."""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, d, grouped, i, pct, positive, positive_int
from stitchledger.errors import unusable

C = grouped("quality")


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


QUALITY_STATS_CALCS: tuple[Calc, ...] = (
    C(
        "p-chart-limits",
        (("total_inspected", "int"), ("total_defects", "int"), ("subgroup_size", "int")),
        p_chart_limits,
    ),
    C(
        "kappa-agreement",
        (("observed_agreement_bp", "bp"), ("expected_agreement_bp", "bp")),
        kappa_agreement,
    ),
    C(
        "tolerance-stack",
        ("tolerance_each_mm", ("components", "int"), "clearance_mm"),
        tolerance_stack,
    ),
    C(
        "aql-switching",
        (
            ("severity", "text", "normal"),
            ("consecutive_accepts", "int"),
            ("rejects_in_last_five", "int"),
        ),
        aql_switching,
    ),
    C(
        "defect-severity-score",
        (("inspected", "int"), ("critical", "int"), ("major", "int"), ("minor", "int")),
        defect_severity_score,
    ),
)
