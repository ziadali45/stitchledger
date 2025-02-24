"""Fabric surface testing: colourfastness grey scale, air permeability, spray rating,
hydrostatic head, burn rate, fibre composition."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("quality")

# Grey-scale colourfastness grade to approximate delta-E, the
# conventional paired-comparison equivalents used in lab reports.

GREY_SCALE_DELTA_E = {
    Decimal("5"): Decimal("0.0"),
    Decimal("4.5"): Decimal("0.8"),
    Decimal("4"): Decimal("1.7"),
    Decimal("3.5"): Decimal("2.5"),
    Decimal("3"): Decimal("3.4"),
    Decimal("2.5"): Decimal("4.8"),
    Decimal("2"): Decimal("6.8"),
    Decimal("1.5"): Decimal("9.6"),
    Decimal("1"): Decimal("13.6"),
}


@C("grey_scale_grade min_grade=4")
def colourfastness_grade_convert(values: Values) -> dict[str, object]:
    """Grey-scale fastness grade to approximate delta-E, with pass grade.

    Grades run 1 (severe change) to 5 (none) in half steps. The
    delta-E equivalents are the conventional approximations from
    paired grey-scale assessment; they compare grades across labs,
    they do not turn an ordinal judgement into a measurement.
    """
    grade = values.decimal("grey_scale_grade")
    minimum = values.decimal("min_grade")
    if grade not in GREY_SCALE_DELTA_E:
        raise out_of_range(
            "grey_scale_grade must be 1 to 5 in half steps", field="grey_scale_grade"
        )
    return verdict_payload(
        "pass" if grade >= minimum else "fail",
        grey_scale_grade=v.quantize(grade, "0.1"),
        approx_delta_e=v.quantize(GREY_SCALE_DELTA_E[grade], "0.1"),
        min_grade=v.quantize(minimum, "0.1"),
        grade_margin=v.quantize(grade - minimum, "0.1"),
    )


@C("air_permeability_cm3_cm2_s")
def air_permeability_convert(values: Values) -> dict[str, object]:
    """Air permeability between metric and imperial test units.

    ISO 9237 reports mm/s (numerically cm3/cm2/s x 10); ASTM D737
    reports ft3/ft2/min. The same fabric reads 25.4 in one unit and
    5.0 in the other, so both spellings travel together.
    """
    value = values.decimal("air_permeability_cm3_cm2_s")
    if value < 0:
        raise out_of_range("air permeability must not be negative")
    mm_per_second = value * 10
    cfm = value * Decimal("1.9685")
    return verdict_payload(
        "breathable"
        if mm_per_second >= 100
        else "moderate"
        if mm_per_second >= 25
        else "windproof",
        cm3_per_cm2_s=v.quantize(value, "0.001"),
        mm_per_second=v.quantize(mm_per_second),
        ft3_per_ft2_min=v.quantize(cfm),
    )


@C("spray_rating")
def water_repellency_spray(values: Values) -> dict[str, object]:
    """Spray-test water repellency rating to grade and verdict.

    ISO 4920 spray ratings run 0 (complete wetting) to 100 (no
    wetting) in steps; 80 and above is showerproof for outerwear,
    70 is light-shower resistance, below that the finish is not
    doing repellency work whatever the hangtag claims.
    """
    rating = values.decimal("spray_rating")
    if not Decimal(0) <= rating <= Decimal(100):
        raise out_of_range("spray_rating must be within 0..100", field="spray_rating")
    if rating >= 90:
        grade, verdict = "ISO 5", "showerproof"
    elif rating >= 80:
        grade, verdict = "ISO 4", "showerproof"
    elif rating >= 70:
        grade, verdict = "ISO 3", "light_shower"
    elif rating >= 50:
        grade, verdict = "ISO 2", "poor"
    else:
        grade, verdict = "ISO 1", "not_repellent"
    return verdict_payload(
        verdict,
        spray_rating=v.quantize(rating, "0.1"),
        iso_grade=grade,
        wetting_pct=v.quantize(Decimal(100) - rating, "0.1"),
    )


@C("hydrostatic_head_mm min_head_mm=1000")
def hydrostatic_head_convert(values: Values) -> dict[str, object]:
    """Hydrostatic head in mm water column to pressure, with minimum.

    One metre of water column is 9.80665 kPa. Rainwear claims start
    around 1000 mm; serious waterproof-breathable laminates state
    10000 mm and up, so the margin against the stated minimum is
    the comparable figure across supplier sheets.
    """
    head = values.decimal("hydrostatic_head_mm")
    minimum = values.positive("min_head_mm")
    if head < 0:
        raise out_of_range("hydrostatic_head_mm must not be negative")
    kpa = head / 1000 * Decimal("9.80665")
    return verdict_payload(
        "waterproof" if head >= 10000 else "pass" if head >= minimum else "fail",
        head_mm=v.quantize(head, "0.1"),
        pressure_kpa=v.quantize(kpa, "0.001"),
        pressure_psi=v.quantize(kpa / Decimal("6.8948"), "0.001"),
        margin_pct=pct(head - minimum, minimum),
    )


@C("burn_length_mm burn_time_s max_rate_mm_s=40")
def flammability_burn_rate(values: Values) -> dict[str, object]:
    """Flame spread rate from burn length and time against a maximum.

    General wearing-apparel rules cap flame spread (16 CFR 1610
    class 1 is at most about 88 mm/s for plain fabrics, raised
    fibre surfaces stricter); the caller states the applicable
    maximum, the model states rate and margin on one basis.
    """
    length = values.positive("burn_length_mm")
    seconds = values.positive("burn_time_s")
    maximum = values.positive("max_rate_mm_s")
    rate = length / seconds
    return verdict_payload(
        "pass" if rate <= maximum else "fail",
        burn_rate_mm_s=v.quantize(rate, "0.001"),
        burn_rate_inch_s=v.quantize(rate / Decimal("25.4"), "0.001"),
        margin_pct=pct(maximum - rate, maximum),
        seconds_per_100mm=v.quantize(Decimal(100) / rate, "0.001"),
    )


@C(
    "label_cotton_pct measured_cotton_pct label_polyester_pct measured_polyester_pct "
    "label_elastane_pct=0 measured_elastane_pct=0 tolerance_pct=3"
)
def fibre_composition_check(values: Values) -> dict[str, object]:
    """Measured fibre composition against label percentages per fibre.

    Labelling rules allow a tolerance per fibre (commonly three
    percent); the check is per component, not on the total, because
    cotton five over and polyester five under still sums to a
    hundred while the label is wrong twice. Measured total is
    stated so a missing fourth fibre shows as a short total.
    """
    tolerance = values.positive("tolerance_pct")
    components = []
    worst = Decimal(0)
    measured_total = Decimal(0)
    for fibre in ("cotton", "polyester", "elastane"):
        label = values.decimal(f"label_{fibre}_pct")
        measured = values.decimal(f"measured_{fibre}_pct")
        if not (0 <= label <= 100 and 0 <= measured <= 100):
            raise out_of_range(f"{fibre} percentage must be within 0..100", field=fibre)
        deviation = measured - label
        worst = max(worst, abs(deviation))
        measured_total += measured
        components.append(
            {
                "fibre": fibre,
                "label_pct": str(v.quantize(label, "0.1")),
                "measured_pct": str(v.quantize(measured, "0.1")),
                "deviation_pct": str(v.quantize(deviation, "0.1")),
                "within_tolerance": abs(deviation) <= tolerance,
            }
        )
    return verdict_payload(
        "label_accurate" if worst <= tolerance else "label_inaccurate",
        components=components,
        measured_total_pct=v.quantize(measured_total, "0.1"),
        worst_deviation_pct=v.quantize(worst, "0.1"),
        tolerance_pct=v.quantize(tolerance, "0.1"),
    )


FABRIC_SURFACE_CALCS: tuple[Calc, ...] = C.calcs
