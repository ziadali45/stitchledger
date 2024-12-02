"""Rework, audit-score and inspection-cost arithmetic split from quality calculators."""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, d, grouped, i, pct, positive, positive_int
from stitchledger.errors import unusable

C = grouped("quality")


@C("quantity:i minutes_each labour_rate_cents_per_minute:i material_cents_each:i=0")
def rework_cost(values: Values) -> dict[str, object]:
    """Repair loop cost."""
    qty = Decimal(i(values, "quantity"))
    minutes = d(values, "minutes_each")
    rework_cost_rate = Decimal(i(values, "labour_rate_cents_per_minute"))
    material = Decimal(i(values, "material_cents_each"))
    rework_cost_total = qty * (minutes * rework_cost_rate + material)
    return {
        "rework_cost_cents": ceil(rework_cost_total),
        "cost_per_piece_cents": ceil(rework_cost_total / qty) if qty else 0,
    }


@C("points_earned points_possible critical_findings:i=0")
def audit_score(values: Values) -> dict[str, object]:
    """Weighted compliance score; critical findings cap the grade."""
    earned = d(values, "points_earned")
    possible = d(values, "points_possible")
    critical = i(values, "critical_findings")
    audit_score_value = pct(earned, possible)
    if critical > 0:
        grade = "fail_critical"
    elif audit_score_value >= 90:
        grade = "excellent"
    elif audit_score_value >= 75:
        grade = "acceptable"
    elif audit_score_value >= 60:
        grade = "improvement_required"
    else:
        grade = "fail"
    return {"score_pct": audit_score_value, "grade": grade, "critical_findings": critical}


@C("expected_rate_pct margin_pct z=1.96", name="sample-size")
def sample_size_attribute(values: Values) -> dict[str, object]:
    """Sample size to estimate a defect rate within a margin (normal approx)."""
    sample_size_rate = float(d(values, "expected_rate_pct")) / 100
    sample_size_margin = float(d(values, "margin_pct")) / 100
    z = float(d(values, "z"))
    if not 0 < sample_size_rate < 1 or sample_size_margin <= 0:
        raise unusable("out_of_range", "expected rate in (0,100) and margin positive")
    n = (
        z
        * z
        * sample_size_rate
        * (1 - sample_size_rate)
        / (sample_size_margin * sample_size_margin)
    )
    return {"sample_size": math.ceil(n), "exact": v.quantize(Decimal(str(n)))}


@C("sample_size:i minutes_each inspector_rate_cents_per_minute:i lots:i=1")
def inspection_cost(values: Values) -> dict[str, object]:
    """Inspector time and cost."""
    sample = Decimal(i(values, "sample_size"))
    minutes = d(values, "minutes_each")
    inspection_cost_rate = Decimal(i(values, "inspector_rate_cents_per_minute"))
    lots = Decimal(i(values, "lots"))
    inspection_cost_total = sample * minutes * inspection_cost_rate * lots
    return {
        "inspection_minutes": v.quantize(sample * minutes * lots),
        "inspection_cost_cents": ceil(inspection_cost_total),
    }


@C("packed_pieces:i escaped_defects:i")
def escape_rate(values: Values) -> dict[str, object]:
    """Defects escaping endline inspection into packed cartons."""
    packed = Decimal(positive_int(values, "packed_pieces"))
    escaped = Decimal(i(values, "escaped_defects"))
    return {
        "escape_ppm": int((escaped * 1_000_000 / packed).to_integral_value()),
        "escape_pct": pct(escaped, packed),
    }


@C("inspected:i passed_first_time:i")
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


@C("delta_e tolerance=1.5")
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


@C("spec_cm actual_cm tolerance_cm")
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


QUALITY_COST_CALCS: tuple[Calc, ...] = C.calcs
