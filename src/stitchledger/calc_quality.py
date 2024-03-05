"""Quality arithmetic: AQL plans, defect statistics and audit scoring."""

from __future__ import annotations

import math
from decimal import Decimal
from statistics import NormalDist

from stitchledger import validate as v
from stitchledger.engine import Calc, Param, Values, d, i, pct
from stitchledger.errors import unusable
from stitchledger.store import row_int

P = Param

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
            accept = (
                AQL_ACCEPT[sample if sample in AQL_ACCEPT else 1250][aql]
                if sample in AQL_ACCEPT
                else AQL_ACCEPT[1250][aql]
            )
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
    return aql_plan(i(values, "lot_size"), str(d(values, "aql")))


def aql_verdict(values: Values) -> dict[str, object]:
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
    top = Decimal(i(values, "top_defects"))
    total = Decimal(i(values, "total_defects"))
    if total <= 0:
        raise unusable("out_of_range", "total_defects must be positive", field="total_defects")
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
    defects = i(values, "defects")
    opportunities = i(values, "opportunities")
    if opportunities <= 0 or defects > opportunities:
        raise unusable("out_of_range", "defects must be within opportunities")
    dpmo = defects * 1_000_000 / opportunities
    yield_rate = 1 - defects / opportunities
    sigma = NormalDist().inv_cdf(min(max(yield_rate, 1e-9), 1 - 1e-9)) + 1.5
    return {"dpmo": int(dpmo), "sigma_level": v.quantize(Decimal(str(sigma)))}


def rework_cost(values: Values) -> dict[str, object]:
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
    packed = Decimal(i(values, "packed_pieces"))
    escaped = Decimal(i(values, "escaped_defects"))
    if packed <= 0:
        raise unusable("out_of_range", "packed_pieces must be positive", field="packed_pieces")
    return {
        "escape_ppm": int((escaped * 1_000_000 / packed).to_integral_value()),
        "escape_pct": pct(escaped, packed),
    }


QUALITY_CALCS: tuple[Calc, ...] = (
    Calc(
        "aql-plan",
        "quality",
        (P("lot_size", "int"), P("aql", default="2.5")),
        aql,
        "AQL sample and accept numbers",
    ),
    Calc(
        "aql-verdict",
        "quality",
        (P("lot_size", "int"), P("aql", default="2.5"), P("defects_found", "int")),
        aql_verdict,
        "accept or reject a lot",
    ),
    Calc(
        "acceptance-probability",
        "quality",
        (P("sample_size", "int"), P("accept_no", "int"), P("defect_rate_pct")),
        acceptance_probability,
        "Poisson lot acceptance probability",
    ),
    Calc(
        "pareto-share",
        "quality",
        (P("top_defects", "int"), P("total_defects", "int")),
        pareto_share,
        "top defect share of all defects",
    ),
    Calc(
        "defect-rate-ci",
        "quality",
        (P("inspected", "int"), P("defective", "int"), P("z", default="1.96")),
        defect_rate_ci,
        "Wilson interval for defect rate",
    ),
    Calc(
        "process-capability",
        "quality",
        (P("mean"), P("std_dev"), P("lower_spec"), P("upper_spec")),
        process_capability,
        "Cp and Cpk against spec limits",
    ),
    Calc(
        "gauge-rr",
        "quality",
        (P("gauge_std_dev"), P("total_std_dev"), P("tolerance")),
        gauge_rr,
        "measurement system variation share",
    ),
    Calc(
        "rolled-yield",
        "quality",
        (P("stage1_bp", "bp"), P("stage2_bp", "bp"), P("stage3_bp", "bp")),
        rolled_yield,
        "rolled throughput yield",
    ),
    Calc(
        "sigma-level",
        "quality",
        (P("defects", "int"), P("opportunities", "int")),
        sigma_level,
        "DPMO and sigma level",
    ),
    Calc(
        "rework-cost",
        "quality",
        (
            P("quantity", "int"),
            P("minutes_each"),
            P("labour_rate_cents_per_minute", "int"),
            P("material_cents_each", "int", default="0"),
        ),
        rework_cost,
        "repair loop cost",
    ),
    Calc(
        "audit-score",
        "quality",
        (P("points_earned"), P("points_possible"), P("critical_findings", "int", default="0")),
        audit_score,
        "weighted compliance grade",
    ),
    Calc(
        "sample-size",
        "quality",
        (P("expected_rate_pct"), P("margin_pct"), P("z", default="1.96")),
        sample_size_attribute,
        "sample to estimate a defect rate",
    ),
    Calc(
        "inspection-cost",
        "quality",
        (
            P("sample_size", "int"),
            P("minutes_each"),
            P("inspector_rate_cents_per_minute", "int"),
            P("lots", "int", default="1"),
        ),
        inspection_cost,
        "inspector time and cost",
    ),
    Calc(
        "escape-rate",
        "quality",
        (P("packed_pieces", "int"), P("escaped_defects", "int")),
        escape_rate,
        "defects escaping to cartons",
    ),
)
