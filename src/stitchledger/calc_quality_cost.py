"""Rework, audit-score and inspection-cost arithmetic split from quality calculators."""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("quality")


@C("quantity:i minutes_each labour_rate_cents_per_minute:i material_cents_each:i=0")
def rework_cost(values: Values) -> dict[str, object]:
    """Repair loop cost."""
    qty = Decimal(values.integer("quantity"))
    minutes = values.decimal("minutes_each")
    rework_cost_rate = Decimal(values.integer("labour_rate_cents_per_minute"))
    material = Decimal(values.integer("material_cents_each"))
    rework_cost_total = qty * (minutes * rework_cost_rate + material)
    return {
        "rework_cost_cents": ceil(rework_cost_total),
        "cost_per_piece_cents": ceil(rework_cost_total / qty) if qty else 0,
    }


@C("points_earned points_possible critical_findings:i=0")
def audit_score(values: Values) -> dict[str, object]:
    """Weighted compliance score; critical findings cap the grade."""
    earned = values.decimal("points_earned")
    possible = values.decimal("points_possible")
    critical = values.integer("critical_findings")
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
    sample_size_rate = float(values.decimal("expected_rate_pct")) / 100
    sample_size_margin = float(values.decimal("margin_pct")) / 100
    z = float(values.decimal("z"))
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
    sample = Decimal(values.integer("sample_size"))
    minutes = values.decimal("minutes_each")
    inspection_cost_rate = Decimal(values.integer("inspector_rate_cents_per_minute"))
    lots = Decimal(values.integer("lots"))
    inspection_cost_total = sample * minutes * inspection_cost_rate * lots
    return {
        "inspection_minutes": v.quantize(sample * minutes * lots),
        "inspection_cost_cents": ceil(inspection_cost_total),
    }


@C("packed_pieces:i escaped_defects:i")
def escape_rate(values: Values) -> dict[str, object]:
    """Defects escaping endline inspection into packed cartons."""
    packed = Decimal(values.positive_int("packed_pieces"))
    escaped = Decimal(values.integer("escaped_defects"))
    return {
        "escape_ppm": int((escaped * 1_000_000 / packed).to_integral_value()),
        "escape_pct": pct(escaped, packed),
    }


@C("inspected:i passed_first_time:i")
def first_pass_yield(values: Values) -> dict[str, object]:
    """Share of units passing inspection without rework, with rework load."""
    inspected = values.integer("inspected")
    passed_first = values.integer("passed_first_time")
    if inspected <= 0 or passed_first > inspected:
        raise unusable("out_of_range", "passed_first_time must be within inspected")
    rework = inspected - passed_first
    return verdict_payload(
        "good"
        if passed_first * 100 >= inspected * 95
        else "watch"
        if passed_first * 100 >= inspected * 90
        else "poor",
        first_pass_yield_pct=pct(Decimal(passed_first), Decimal(inspected)),
        rework_units=rework,
        rework_pct=pct(Decimal(rework), Decimal(inspected)),
    )


@C("delta_e tolerance=1.5")
def shade_band(values: Values) -> dict[str, object]:
    """Delta-E shade verdict against buyer tolerance bands."""
    delta = values.decimal("delta_e")
    tolerance = values.positive("tolerance")
    ratio = delta / tolerance
    return verdict_payload(
        "pass" if ratio <= 1 else "borderline" if ratio <= Decimal("1.25") else "fail",
        delta_e=v.quantize(delta, "0.01"),
        tolerance=v.quantize(tolerance, "0.01"),
        utilisation_pct=pct(delta, tolerance),
        band="invisible"
        if delta < 1
        else "slight"
        if delta < 2
        else "visible"
        if delta < 3.5
        else "obvious",
    )


@C("spec_cm actual_cm tolerance_cm")
def measurement_tolerance(values: Values) -> dict[str, object]:
    """One measurement against spec plus/minus tolerance, exact deviation."""
    spec = values.positive("spec_cm")
    actual = values.decimal("actual_cm")
    tolerance = values.positive("tolerance_cm")
    deviation = actual - spec
    return verdict_payload(
        "pass" if abs(deviation) <= tolerance else "fail",
        deviation_cm=v.quantize(deviation, "0.01"),
        deviation_pct=pct(deviation, spec),
        within_tolerance=abs(deviation) <= tolerance,
        margin_cm=v.quantize(tolerance - abs(deviation), "0.01"),
    )


QUALITY_COST_CALCS: tuple[Calc, ...] = C.calcs
