"""Quality arithmetic: AQL plans, defect statistics and audit scoring."""

from __future__ import annotations

import math
from decimal import Decimal
from statistics import NormalDist

from stitchledger import validate as v
from stitchledger.calc_capa import CAPA_CALCS
from stitchledger.calc_compliance_models import COMPLIANCE_MODEL_CALCS
from stitchledger.calc_cycling_ergonomics_models import CYCLING_ERGONOMICS_CALCS
from stitchledger.calc_ergonomics_models import ERGONOMICS_MODEL_CALCS
from stitchledger.calc_fabric_physical_models import FABRIC_PHYSICAL_CALCS
from stitchledger.calc_fabric_surface_models import FABRIC_SURFACE_CALCS
from stitchledger.calc_fastness_models import FASTNESS_MODEL_CALCS
from stitchledger.calc_field_safety_models import FIELD_SAFETY_CALCS
from stitchledger.calc_fire_safety_models import FIRE_SAFETY_MODEL_CALCS
from stitchledger.calc_hivis_models import HIVIS_MODELS_CALCS
from stitchledger.calc_lab_models import LAB_MODEL_CALCS
from stitchledger.calc_lab_testing_models import LAB_TESTING_MODEL_CALCS
from stitchledger.calc_metrology_models import METROLOGY_MODEL_CALCS
from stitchledger.calc_quality_analytics import QUALITY_ANALYTICS_CALCS
from stitchledger.calc_quality_cost import QUALITY_COST_CALCS
from stitchledger.calc_quality_stats import QUALITY_STATS_CALCS
from stitchledger.calc_safety_models import SAFETY_MODEL_CALCS
from stitchledger.calc_switching import SWITCHING_CALCS
from stitchledger.calc_workplace_models import WORKPLACE_MODEL_CALCS
from stitchledger.engine import Calc, CalcResult, Values, grouped, pct, poisson_acceptance
from stitchledger.errors import out_of_range, unusable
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
        raise out_of_range("lot_size must be positive", field="lot_size")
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
    raise out_of_range("lot_size too large", field="lot_size")


@C("lot_size:i aql=2.5", name="aql-plan")
def aql(values: Values) -> dict[str, object]:
    """Aql sample and accept numbers."""
    return aql_plan(values.integer("lot_size"), str(values.decimal("aql")))


@C("lot_size:i aql=2.5 defects_found:i")
def aql_verdict(values: Values) -> dict[str, object]:
    """Accept or reject a lot."""
    plan = aql_plan(values.integer("lot_size"), str(values.decimal("aql")))
    defects = values.integer("defects_found")
    plan["defects_found"] = defects
    plan["verdict"] = "accept" if defects <= row_int(plan, "accept_no") else "reject"
    return plan


@C("sample_size:i accept_no:i defect_rate_pct")
def acceptance_probability(values: Values) -> dict[str, object]:
    """Poisson approximation of lot acceptance at a true defect rate."""
    sample = values.integer("sample_size")
    accept = values.integer("accept_no")
    acceptance_probability_rate = values.decimal("defect_rate_pct") / 100
    lam = Decimal(sample) * acceptance_probability_rate
    prob = poisson_acceptance(sample, accept, acceptance_probability_rate)
    return {
        "lambda": v.quantize(lam, "0.0001"),
        "acceptance_probability": v.quantize(prob, "0.0001"),
        "producer_risk_pct": v.quantize((1 - prob) * 100),
    }


@C("top_defects:i total_defects:i")
def pareto_share(values: Values) -> dict[str, object]:
    """Top defect share of all defects."""
    top = Decimal(values.integer("top_defects"))
    pareto_share_total = Decimal(values.positive_int("total_defects"))
    return {
        "top_share_pct": pct(top, pareto_share_total),
        "remaining": int(pareto_share_total - top),
    }


@C("inspected:i defective:i z=1.96")
def defect_rate_ci(values: Values) -> dict[str, object]:
    """Wilson score interval for an observed defect proportion."""
    inspected = values.integer("inspected")
    defective = values.integer("defective")
    if inspected <= 0 or defective > inspected:
        raise out_of_range("defective must be within inspected")
    z = float(values.decimal("z"))
    p = defective / inspected
    denom = 1 + z * z / inspected
    centre = (p + z * z / (2 * inspected)) / denom
    half = z * math.sqrt(p * (1 - p) / inspected + z * z / (4 * inspected**2)) / denom
    return {
        "rate_pct": v.quantize(Decimal(str(p * 100))),
        "low_pct": v.quantize(Decimal(str(max(0.0, centre - half) * 100))),
        "high_pct": v.quantize(Decimal(str(min(1.0, centre + half) * 100))),
    }


@C("mean std_dev lower_spec upper_spec")
def process_capability(values: Values) -> CalcResult:
    """Cp and cpk against spec limits."""
    mean, sd = values.decimal("mean"), values.decimal("std_dev")
    lower, upper = values.decimal("lower_spec"), values.decimal("upper_spec")
    if sd <= 0 or upper <= lower:
        raise out_of_range("std_dev positive and upper_spec above lower_spec")
    cp = (upper - lower) / (6 * sd)
    cpk = min(upper - mean, mean - lower) / (3 * sd)
    return "capable" if cpk >= Decimal("1.33") else "marginal" if cpk >= 1 else "not_capable", {
        "cp": v.quantize(cp, "0.0001"),
        "cpk": v.quantize(cpk, "0.0001"),
    }


@C("gauge_std_dev total_std_dev tolerance")
def gauge_rr(values: Values) -> CalcResult:
    """Measurement variation as a share of tolerance and of study variation."""
    gauge_sd = values.decimal("gauge_std_dev")
    total_sd = values.decimal("total_std_dev")
    tolerance = values.decimal("tolerance")
    if total_sd <= 0 or tolerance <= 0:
        raise out_of_range("total_std_dev and tolerance must be positive")
    study = pct(gauge_sd, total_sd)
    return "acceptable" if study < 10 else "marginal" if study <= 30 else "unacceptable", {
        "pct_study_variation": study,
        "pct_tolerance": pct(6 * gauge_sd, tolerance),
    }


@C("stage1_bp:bp stage2_bp:bp stage3_bp:bp")
def rolled_yield(values: Values) -> dict[str, object]:
    """Rolled throughput yield across stages given as basis-point yields."""
    yields = [
        Decimal(values.integer(name)) / 10_000 for name in ("stage1_bp", "stage2_bp", "stage3_bp")
    ]
    rolled = yields[0] * yields[1] * yields[2]
    return {
        "rolled_yield_pct": v.quantize(rolled * 100),
        "defects_per_million": int(((1 - rolled) * 1_000_000).to_integral_value()),
    }


@C("defects:i opportunities:i")
def sigma_level(values: Values) -> dict[str, object]:
    """Dpmo and sigma level."""
    defects = values.integer("defects")
    opportunities = values.integer("opportunities")
    if opportunities <= 0 or defects > opportunities:
        raise out_of_range("defects must be within opportunities")
    dpmo = defects * 1_000_000 / opportunities
    yield_rate = 1 - defects / opportunities
    sigma = NormalDist().inv_cdf(min(max(yield_rate, 1e-9), 1 - 1e-9)) + 1.5
    return {"dpmo": int(dpmo), "sigma_level": v.quantize(Decimal(str(sigma)))}


QUALITY_CALCS: tuple[Calc, ...] = (
    C.calcs
    + QUALITY_COST_CALCS
    + QUALITY_STATS_CALCS
    + SWITCHING_CALCS
    + CAPA_CALCS
    + QUALITY_ANALYTICS_CALCS
    + COMPLIANCE_MODEL_CALCS
    + FABRIC_PHYSICAL_CALCS
    + FABRIC_SURFACE_CALCS
    + WORKPLACE_MODEL_CALCS
    + SAFETY_MODEL_CALCS
    + FIELD_SAFETY_CALCS
    + LAB_MODEL_CALCS
    + FASTNESS_MODEL_CALCS
    + FIRE_SAFETY_MODEL_CALCS
    + LAB_TESTING_MODEL_CALCS
    + METROLOGY_MODEL_CALCS
    + ERGONOMICS_MODEL_CALCS
    + CYCLING_ERGONOMICS_CALCS
    + HIVIS_MODELS_CALCS
)
