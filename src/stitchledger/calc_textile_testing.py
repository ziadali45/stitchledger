"""Textile testing arithmetic: strength, fastness, dimensional change.

The quality calculators elsewhere judge inspection lots and defect
rates. These judge the fabric itself against buyer test methods:
strip tensile and tear strength, seam slippage, colourfastness and
pilling grades, abrasion mass loss, dimensional change and skew
after washing, bending stiffness, air permeability, spray rating,
hydrostatic head, burn rate, fibre composition against the label,
and Martindale abrasion endpoint. Grade conversions state their
table in the docstring; a grade is an ordinal judgement, so the
delta-E equivalents are labelled approximate, never exact.
"""

from __future__ import annotations

import math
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


@C("breaking_force_n specimen_width_cm min_n_per_cm=15")
def tensile_strength_strip(values: Values) -> dict[str, object]:
    """Strip tensile strength per centimetre of specimen width.

    Buyers specify N/cm (or lbf/inch) so results compare across
    specimen widths; the margin against the stated minimum is the
    pass/fail quantity, stated beside the converted units.
    """
    force = values.positive("breaking_force_n")
    width = values.positive("specimen_width_cm")
    minimum = values.positive("min_n_per_cm")
    per_cm = force / width
    return verdict_payload(
        "pass" if per_cm >= minimum else "fail",
        strength_n_per_cm=v.quantize(per_cm),
        strength_lbf_per_inch=v.quantize(per_cm * Decimal("2.54") / Decimal("4.448")),
        margin_pct=pct(per_cm - minimum, minimum),
        min_n_per_cm=v.quantize(minimum),
    )


@C("scale_reading pendulum_capacity_n plies:i=1")
def tear_strength_elmendorf(values: Values) -> dict[str, object]:
    """Elmendorf tear force from scale reading and pendulum capacity.

    The instrument reads percent of pendulum capacity; with multiple
    plies torn together the force divides by ply count. Reading
    outside 15-85% of capacity is outside the accurate range and
    the verdict says to change pendulum rather than trust the number.
    """
    reading = values.positive("scale_reading")
    capacity = values.positive("pendulum_capacity_n")
    plies = values.positive_int("plies")
    if reading > 100:
        raise out_of_range("scale_reading is a percentage of capacity", field="scale_reading")
    force = reading / 100 * capacity / plies
    return verdict_payload(
        "in_range" if Decimal(15) <= reading <= Decimal(85) else "change_pendulum",
        tear_force_n=v.quantize(force, "0.001"),
        tear_force_gf=v.quantize(force * Decimal("101.97"), "0.1"),
        reading_pct=v.quantize(reading, "0.1"),
    )


@C("load_at_opening_n min_load_n=60 opening_mm=6")
def seam_slippage_load(values: Values) -> dict[str, object]:
    """Seam slippage load at a stated seam opening against its minimum.

    The test pulls a seam until it opens the stated millimetres;
    the load at that opening, not the breaking load, is what a
    wearer feels as a grin-through seam. Margin is stated so a
    borderline pass is visible before bulk fabric is cut.
    """
    load = values.positive("load_at_opening_n")
    minimum = values.positive("min_load_n")
    opening = values.positive("opening_mm")
    return verdict_payload(
        "pass" if load >= minimum else "fail",
        load_n=v.quantize(load, "0.1"),
        opening_mm=v.quantize(opening, "0.1"),
        margin_n=v.quantize(load - minimum, "0.1"),
        margin_pct=pct(load - minimum, minimum),
    )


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


@C("pilling_grade cycles:i min_grade=3")
def pilling_grade_assess(values: Values) -> dict[str, object]:
    """Pilling grade after a stated Martindale cycle count.

    Grade 5 is no pilling, grade 1 severe surface change. The cycle
    count is part of the result -- grade 4 at 2000 cycles and grade
    4 at 7000 cycles are different fabrics -- so cycles per grade
    point lost is stated as a rough durability index.
    """
    grade = values.decimal("pilling_grade")
    cycles = values.positive_int("cycles")
    minimum = values.decimal("min_grade")
    if not Decimal(1) <= grade <= Decimal(5) or (grade * 2) != (grade * 2).to_integral_value():
        raise out_of_range("pilling_grade must be 1 to 5 in half steps", field="pilling_grade")
    points_lost = Decimal(5) - grade
    return verdict_payload(
        "pass" if grade >= minimum else "fail",
        pilling_grade=v.quantize(grade, "0.1"),
        cycles=cycles,
        cycles_per_grade_point=(v.quantize(Decimal(cycles) / points_lost) if points_lost else None),
        grade_margin=v.quantize(grade - minimum, "0.1"),
    )


@C("initial_mass_g final_mass_g cycles:i")
def abrasion_mass_loss(values: Values) -> dict[str, object]:
    """Abrasion mass loss percent and milligrams per thousand cycles."""
    initial = values.positive("initial_mass_g")
    final = values.decimal("final_mass_g")
    cycles = values.positive_int("cycles")
    if final < 0 or final > initial:
        raise out_of_range("final_mass_g must be within initial_mass_g", field="final_mass_g")
    loss_g = initial - final
    loss_pct = pct(loss_g, initial)
    return verdict_payload(
        "low_loss" if loss_pct <= 2 else "moderate_loss" if loss_pct <= 5 else "high_loss",
        mass_loss_g=v.quantize(loss_g, "0.001"),
        mass_loss_pct=loss_pct,
        mg_per_1000_cycles=v.quantize(loss_g * 1000 / cycles * 1000, "0.001"),
        remaining_pct=pct(final, initial),
    )


@C("length_before_cm length_after_cm width_before_cm width_after_cm tolerance_pct=3")
def dimensional_change(values: Values) -> dict[str, object]:
    """Length and width dimensional change after washing, with area change.

    Negative is shrinkage, positive is growth; the sign is kept
    because a fabric that grows in width and shrinks in length
    twists garments even when both numbers look small. Area change
    compounds the two directions exactly, not by adding percents.
    """
    length_before = values.positive("length_before_cm")
    length_after = values.positive("length_after_cm")
    width_before = values.positive("width_before_cm")
    width_after = values.positive("width_after_cm")
    tolerance = values.positive("tolerance_pct")
    length_pct = pct(length_after - length_before, length_before)
    width_pct = pct(width_after - width_before, width_before)
    area_before = length_before * width_before
    area_after = length_after * width_after
    within = abs(length_pct) <= tolerance and abs(width_pct) <= tolerance
    return verdict_payload(
        "within_tolerance" if within else "outside_tolerance",
        length_change_pct=length_pct,
        width_change_pct=width_pct,
        area_change_pct=pct(area_after - area_before, area_before),
        tolerance_pct=v.quantize(tolerance),
        worst_direction="length" if abs(length_pct) >= abs(width_pct) else "width",
    )


@C("skew_cm width_cm tolerance_pct=3 direction:t=right")
def spirality_skew(values: Values) -> dict[str, object]:
    """Garment twist (spirality) as skew percent and angle over width.

    Skew is the sideways displacement of a side seam after washing,
    measured over the garment width. Percent is the buyer figure;
    the angle is stated for pattern correction, where the block is
    rotated by the twist angle to pre-compensate.
    """
    skew = values.decimal("skew_cm")
    width = values.positive("width_cm")
    tolerance = values.positive("tolerance_pct")
    direction = str(values["direction"])
    if direction not in ("right", "left", "none"):
        raise out_of_range("direction must be right, left or none", field="direction")
    if skew == 0:
        direction = "none"
    skew_pct = pct(skew, width)
    angle = Decimal(str(math.degrees(math.atan(float(skew / width)))))
    return verdict_payload(
        "within_tolerance" if skew_pct <= tolerance else "outside_tolerance",
        skew_cm=v.quantize(skew),
        skew_pct=skew_pct,
        twist_angle_degrees=v.quantize(angle, "0.001"),
        direction=direction,
    )


@C("bending_length_cm gsm")
def fabric_bending_stiffness(values: Values) -> dict[str, object]:
    """Flexural rigidity from bending length and fabric weight.

    Shirley stiffness: rigidity G = 0.1 x GSM x bending length cubed
    (mg.cm), the cantilever relation behind drape judgement. The
    cube is why a small bending-length change transforms hand feel;
    the verdict bands separate limp, standard and boardy cloth.
    """
    bending = values.positive("bending_length_cm")
    gsm = values.positive("gsm")
    rigidity = Decimal("0.1") * gsm * bending**3
    return verdict_payload(
        "limp" if rigidity < 100 else "standard" if rigidity <= 1000 else "boardy",
        bending_length_cm=v.quantize(bending),
        flexural_rigidity_mg_cm=v.quantize(rigidity, "0.1"),
        drape_index=v.quantize(Decimal(1000) / (1000 + rigidity) * 100),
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


@C("cycles_to_endpoint spec_cycles:i")
def martindale_endpoint_margin(values: Values) -> dict[str, object]:
    """Martindale abrasion cycles to endpoint against specification.

    Endpoint is two broken threads in woven cloth; the margin over
    spec separates upholstery-grade cloth (tens of thousands of
    cycles) from apparel that merely passes. Cycles are counted,
    never estimated from mass loss.
    """
    cycles = values.positive_int("cycles_to_endpoint")
    spec = values.positive_int("spec_cycles")
    margin_pct = pct(Decimal(cycles - spec), Decimal(spec))
    return verdict_payload(
        "pass" if cycles >= spec else "fail",
        cycles_to_endpoint=cycles,
        spec_cycles=spec,
        margin_cycles=cycles - spec,
        margin_pct=margin_pct,
        grade="upholstery" if cycles >= 20000 else "apparel" if cycles >= 5000 else "light",
    )


TEXTILE_TESTING_CALCS: tuple[Calc, ...] = C.calcs
