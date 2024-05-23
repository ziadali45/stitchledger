"""Quality arithmetic: AQL plans, defect statistics and audit scoring."""

from __future__ import annotations

import math
from decimal import Decimal
from statistics import NormalDist

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, d, grouped, i, pct, positive, positive_int
from stitchledger.errors import unusable
from stitchledger.store import row_int

C = grouped("quality")

# Single-sampling normal inspection, general level II (declared factory
# plan table): lot-size ceiling -> (code letter, sample size).
AQL_LOTS: tuple[tuple[int, str, int], ...] = (
    (8, "A", 2),
    (15, "B", 3),
    (25, "C", 5),
    (50, "D", 8),
    (90, "E", 13),
    (150, "F", 20),
    (280, "G", 32),
    (500, "H", 50),
    (1200, "J", 80),
    (3200, "K", 125),
    (10000, "L", 200),
    (35000, "M", 315),
    (150000, "N", 500),
    (500000, "P", 800),
    (10**9, "Q", 1250),
)
# Accept numbers by sample size for AQL 1.0 / 1.5 / 2.5 / 4.0.
AQL_ACCEPT: dict[int, dict[str, int]] = {
    2: {"1.0": 0, "1.5": 0, "2.5": 0, "4.0": 0},
    3: {"1.0": 0, "1.5": 0, "2.5": 0, "4.0": 0},
    5: {"1.0": 0, "1.5": 0, "2.5": 0, "4.0": 1},
    8: {"1.0": 0, "1.5": 0, "2.5": 1, "4.0": 1},
    13: {"1.0": 0, "1.5": 1, "2.5": 1, "4.0": 2},
    20: {"1.0": 1, "1.5": 1, "2.5": 2, "4.0": 3},
    32: {"1.0": 1, "1.5": 2, "2.5": 3, "4.0": 5},
    50: {"1.0": 2, "1.5": 3, "2.5": 5, "4.0": 7},
    80: {"1.0": 3, "1.5": 5, "2.5": 7, "4.0": 10},
    125: {"1.0": 5, "1.5": 7, "2.5": 10, "4.0": 14},
    200: {"1.0": 7, "1.5": 10, "2.5": 14, "4.0": 21},
    315: {"1.0": 10, "1.5": 14, "2.5": 21, "4.0": 21},
    500: {"1.0": 14, "1.5": 21, "2.5": 21, "4.0": 21},
    800: {"1.0": 21, "1.5": 21, "2.5": 21, "4.0": 21},
    1250: {"1.0": 21, "1.5": 21, "2.5": 21, "4.0": 21},
}
AQL_LEVELS = ("1.0", "1.5", "2.5", "4.0")


def aql_plan(lot_size: int, aql: str) -> dict[str, object]:
    if lot_size <= 0:
        raise unusable("out_of_range", "lot_size must be positive", field="lot_size")
    if aql not in AQL_LEVELS:
        raise unusable("bad_choice", f"aql must be one of {AQL_LEVELS}", field="aql")
    for ceiling, letter, sample in AQL_LOTS:
        if lot_size <= ceiling:
            sample = min(sample, lot_size)
            # Samples above the table reuse the largest row's accept number.
            accept = AQL_ACCEPT.get(sample, AQL_ACCEPT[1250])[aql]
            accept = min(accept, sample)
            return {
                "code_letter": letter,
                "sample_size": sample,
                "accept_no": accept,
                "reject_no": accept + 1,
                "aql": aql,
            }
    raise unusable("out_of_range", "lot_size too large", field="lot_size")


def aql(values: Values) -> dict[str, object]:
    """Aql sample and accept numbers."""
    return aql_plan(i(values, "lot_size"), str(d(values, "aql")))


def aql_verdict(values: Values) -> dict[str, object]:
    """Accept or reject a lot."""
    plan = aql_plan(i(values, "lot_size"), str(d(values, "aql")))
    defects = i(values, "defects_found")
    plan["defects_found"] = defects
    plan["verdict"] = "accept" if defects <= row_int(plan, "accept_no") else "reject"
    return plan


def acceptance_probability(values: Values) -> dict[str, object]:
    """Poisson approximation of lot acceptance at a true defect rate."""
    sample = i(values, "sample_size")
    accept = i(values, "accept_no")
    rate = float(d(values, "defect_rate_pct")) / 100
    lam = sample * rate
    prob = sum(math.exp(-lam) * lam**k / math.factorial(k) for k in range(accept + 1))
    return {
        "lambda": v.quantize(Decimal(str(lam)), "0.0001"),
        "acceptance_probability": v.quantize(Decimal(str(prob)), "0.0001"),
        "producer_risk_pct": v.quantize(Decimal(str((1 - prob) * 100))),
    }


def pareto_share(values: Values) -> dict[str, object]:
    """Top defect share of all defects."""
    top = Decimal(i(values, "top_defects"))
    total = Decimal(positive_int(values, "total_defects"))
    return {"top_share_pct": pct(top, total), "remaining": int(total - top)}


def defect_rate_ci(values: Values) -> dict[str, object]:
    """Wilson score interval for an observed defect proportion."""
    inspected = i(values, "inspected")
    defective = i(values, "defective")
    if inspected <= 0 or defective > inspected:
        raise unusable("out_of_range", "defective must be within inspected")
    z = float(d(values, "z"))
    p = defective / inspected
    denom = 1 + z * z / inspected
    centre = (p + z * z / (2 * inspected)) / denom
    half = z * math.sqrt(p * (1 - p) / inspected + z * z / (4 * inspected**2)) / denom
    return {
        "rate_pct": v.quantize(Decimal(str(p * 100))),
        "low_pct": v.quantize(Decimal(str(max(0.0, centre - half) * 100))),
        "high_pct": v.quantize(Decimal(str(min(1.0, centre + half) * 100))),
    }


def process_capability(values: Values) -> dict[str, object]:
    """Cp and cpk against spec limits."""
    mean, sd = d(values, "mean"), d(values, "std_dev")
    lower, upper = d(values, "lower_spec"), d(values, "upper_spec")
    if sd <= 0 or upper <= lower:
        raise unusable("out_of_range", "std_dev positive and upper_spec above lower_spec")
    cp = (upper - lower) / (6 * sd)
    cpk = min(upper - mean, mean - lower) / (3 * sd)
    return {
        "cp": v.quantize(cp, "0.0001"),
        "cpk": v.quantize(cpk, "0.0001"),
        "verdict": "capable"
        if cpk >= Decimal("1.33")
        else "marginal"
        if cpk >= 1
        else "not_capable",
    }


def gauge_rr(values: Values) -> dict[str, object]:
    """Measurement variation as a share of tolerance and of study variation."""
    gauge_sd = d(values, "gauge_std_dev")
    total_sd = d(values, "total_std_dev")
    tolerance = d(values, "tolerance")
    if total_sd <= 0 or tolerance <= 0:
        raise unusable("out_of_range", "total_std_dev and tolerance must be positive")
    study = pct(gauge_sd, total_sd)
    return {
        "pct_study_variation": study,
        "pct_tolerance": pct(6 * gauge_sd, tolerance),
        "verdict": "acceptable" if study < 10 else "marginal" if study <= 30 else "unacceptable",
    }


def rolled_yield(values: Values) -> dict[str, object]:
    """Rolled throughput yield across stages given as basis-point yields."""
    yields = [Decimal(i(values, name)) / 10_000 for name in ("stage1_bp", "stage2_bp", "stage3_bp")]
    rolled = yields[0] * yields[1] * yields[2]
    return {
        "rolled_yield_pct": v.quantize(rolled * 100),
        "defects_per_million": int(((1 - rolled) * 1_000_000).to_integral_value()),
    }


def sigma_level(values: Values) -> dict[str, object]:
    """Dpmo and sigma level."""
    defects = i(values, "defects")
    opportunities = i(values, "opportunities")
    if opportunities <= 0 or defects > opportunities:
        raise unusable("out_of_range", "defects must be within opportunities")
    dpmo = defects * 1_000_000 / opportunities
    yield_rate = 1 - defects / opportunities
    sigma = NormalDist().inv_cdf(min(max(yield_rate, 1e-9), 1 - 1e-9)) + 1.5
    return {"dpmo": int(dpmo), "sigma_level": v.quantize(Decimal(str(sigma)))}


def rework_cost(values: Values) -> dict[str, object]:
    """Repair loop cost."""
    qty = Decimal(i(values, "quantity"))
    minutes = d(values, "minutes_each")
    rate = Decimal(i(values, "labour_rate_cents_per_minute"))
    material = Decimal(i(values, "material_cents_each"))
    total = qty * (minutes * rate + material)
    return {
        "rework_cost_cents": int(total.to_integral_value(rounding="ROUND_CEILING")),
        "cost_per_piece_cents": int((total / qty).to_integral_value(rounding="ROUND_CEILING"))
        if qty
        else 0,
    }


def audit_score(values: Values) -> dict[str, object]:
    """Weighted compliance score; critical findings cap the grade."""
    earned = d(values, "points_earned")
    possible = d(values, "points_possible")
    critical = i(values, "critical_findings")
    score = pct(earned, possible)
    if critical > 0:
        grade = "fail_critical"
    elif score >= 90:
        grade = "excellent"
    elif score >= 75:
        grade = "acceptable"
    elif score >= 60:
        grade = "improvement_required"
    else:
        grade = "fail"
    return {"score_pct": score, "grade": grade, "critical_findings": critical}


def sample_size_attribute(values: Values) -> dict[str, object]:
    """Sample size to estimate a defect rate within a margin (normal approx)."""
    rate = float(d(values, "expected_rate_pct")) / 100
    margin = float(d(values, "margin_pct")) / 100
    z = float(d(values, "z"))
    if not 0 < rate < 1 or margin <= 0:
        raise unusable("out_of_range", "expected rate in (0,100) and margin positive")
    n = z * z * rate * (1 - rate) / (margin * margin)
    return {"sample_size": math.ceil(n), "exact": v.quantize(Decimal(str(n)))}


def inspection_cost(values: Values) -> dict[str, object]:
    """Inspector time and cost."""
    sample = Decimal(i(values, "sample_size"))
    minutes = d(values, "minutes_each")
    rate = Decimal(i(values, "inspector_rate_cents_per_minute"))
    lots = Decimal(i(values, "lots"))
    total = sample * minutes * rate * lots
    return {
        "inspection_minutes": v.quantize(sample * minutes * lots),
        "inspection_cost_cents": int(total.to_integral_value(rounding="ROUND_CEILING")),
    }


def escape_rate(values: Values) -> dict[str, object]:
    """Defects escaping endline inspection into packed cartons."""
    packed = Decimal(positive_int(values, "packed_pieces"))
    escaped = Decimal(i(values, "escaped_defects"))
    return {
        "escape_ppm": int((escaped * 1_000_000 / packed).to_integral_value()),
        "escape_pct": pct(escaped, packed),
    }


def first_pass_yield(values: Values) -> dict[str, object]:
    """Share of units passing inspection without rework, with rework load."""
    inspected = i(values, "inspected")
    passed_first = i(values, "passed_first_time")
    if inspected <= 0 or passed_first > inspected:
        raise unusable("out_of_range", "passed_first_time must be within inspected")
    rework = inspected - passed_first
    return {
        "first_pass_yield_pct": pct(Decimal(passed_first), Decimal(inspected)),
        "rework_units": rework,
        "rework_pct": pct(Decimal(rework), Decimal(inspected)),
        "verdict": "good"
        if passed_first * 100 >= inspected * 95
        else "watch"
        if passed_first * 100 >= inspected * 90
        else "poor",
    }


def shade_band(values: Values) -> dict[str, object]:
    """Delta-E shade verdict against buyer tolerance bands."""
    delta = d(values, "delta_e")
    tolerance = positive(values, "tolerance")
    ratio = delta / tolerance
    return {
        "delta_e": v.quantize(delta, "0.01"),
        "tolerance": v.quantize(tolerance, "0.01"),
        "utilisation_pct": pct(delta, tolerance),
        "band": "invisible"
        if delta < 1
        else "slight"
        if delta < 2
        else "visible"
        if delta < 3.5
        else "obvious",
        "verdict": "pass" if ratio <= 1 else "borderline" if ratio <= Decimal("1.25") else "fail",
    }


def measurement_tolerance(values: Values) -> dict[str, object]:
    """One measurement against spec plus/minus tolerance, exact deviation."""
    spec = positive(values, "spec_cm")
    actual = d(values, "actual_cm")
    tolerance = positive(values, "tolerance_cm")
    deviation = actual - spec
    return {
        "deviation_cm": v.quantize(deviation, "0.01"),
        "deviation_pct": pct(deviation, spec),
        "within_tolerance": abs(deviation) <= tolerance,
        "margin_cm": v.quantize(tolerance - abs(deviation), "0.01"),
        "verdict": "pass" if abs(deviation) <= tolerance else "fail",
    }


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


QUALITY_CALCS: tuple[Calc, ...] = (
    C("aql-plan", (("lot_size", "int"), ("aql", "decimal", "2.5")), aql),
    C(
        "aql-verdict",
        (("lot_size", "int"), ("aql", "decimal", "2.5"), ("defects_found", "int")),
        aql_verdict,
    ),
    C(
        "acceptance-probability",
        (("sample_size", "int"), ("accept_no", "int"), "defect_rate_pct"),
        acceptance_probability,
    ),
    C("pareto-share", (("top_defects", "int"), ("total_defects", "int")), pareto_share),
    C(
        "defect-rate-ci",
        (("inspected", "int"), ("defective", "int"), ("z", "decimal", "1.96")),
        defect_rate_ci,
    ),
    C("process-capability", ("mean", "std_dev", "lower_spec", "upper_spec"), process_capability),
    C("gauge-rr", ("gauge_std_dev", "total_std_dev", "tolerance"), gauge_rr),
    C(
        "rolled-yield",
        (("stage1_bp", "bp"), ("stage2_bp", "bp"), ("stage3_bp", "bp")),
        rolled_yield,
    ),
    C("sigma-level", (("defects", "int"), ("opportunities", "int")), sigma_level),
    C(
        "rework-cost",
        (
            ("quantity", "int"),
            "minutes_each",
            ("labour_rate_cents_per_minute", "int"),
            ("material_cents_each", "int", "0"),
        ),
        rework_cost,
    ),
    C(
        "audit-score",
        ("points_earned", "points_possible", ("critical_findings", "int", "0")),
        audit_score,
    ),
    C(
        "sample-size",
        ("expected_rate_pct", "margin_pct", ("z", "decimal", "1.96")),
        sample_size_attribute,
    ),
    C(
        "inspection-cost",
        (
            ("sample_size", "int"),
            "minutes_each",
            ("inspector_rate_cents_per_minute", "int"),
            ("lots", "int", "1"),
        ),
        inspection_cost,
    ),
    C("escape-rate", (("packed_pieces", "int"), ("escaped_defects", "int")), escape_rate),
    C("first-pass-yield", (("inspected", "int"), ("passed_first_time", "int")), first_pass_yield),
    C("shade-band", ("delta_e", ("tolerance", "decimal", "1.5")), shade_band),
    C("measurement-tolerance", ("spec_cm", "actual_cm", "tolerance_cm"), measurement_tolerance),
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
