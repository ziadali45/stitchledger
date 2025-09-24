"""Fastness and durability arithmetic for the testing laboratory.

Colour fastness, zipper cycles, elastic recovery and dimensional
stability are graded against buyer minima. These calculators state
the margin over the minimum and the cycles or washes a specimen
survives, so a borderline result is a number before it is a claim.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range

C = grouped("quality")


@C("grade min_grade washes:i")
def wash_fastness_margin(values: Values) -> CalcResult:
    """Colour-change grade margin over the buyer minimum after washing.

    Fastness grades run one to five in half steps; the margin in
    grade points over the minimum, held over the stated wash count,
    is what a retest dispute is settled with.
    """
    grade = values.positive("grade")
    min_grade = values.positive("min_grade")
    wash_count = values.positive_int("washes")
    if grade > 5 or min_grade > 5:
        raise out_of_range("fastness grades run to 5 at most", field="grade")
    grade_margin = grade - min_grade
    return "fastness_fail" if grade_margin < 0 else "fastness_pass", {
        "grade_margin": v.quantize(grade_margin),
        "half_steps_over_minimum": ceil(grade_margin * 2),
        "washes_tested": wash_count,
    }


@C("acid_grade alkaline_grade min_grade")
def perspiration_fastness_margin(values: Values) -> CalcResult:
    """Worst of acid and alkaline perspiration grades against minimum.

    Perspiration fastness is tested in acid and alkaline solutions
    and the worse result governs; averaging the two would pass
    cloth that fails on the skin chemistry it actually meets.
    """
    acid_grade = values.positive("acid_grade")
    alkaline_grade = values.positive("alkaline_grade")
    min_grade = values.positive("min_grade")
    worst_grade = min(acid_grade, alkaline_grade)
    return "perspiration_fail" if worst_grade < min_grade else "perspiration_pass", {
        "worst_grade": v.quantize(worst_grade),
        "grade_spread": v.quantize(abs(acid_grade - alkaline_grade)),
        "margin_over_minimum": v.quantize(worst_grade - min_grade),
    }


@C("exposure_hours grade_loss_per_100h min_grade start_grade=5")
def light_fastness_exposure(values: Values) -> CalcResult:
    """Grade remaining after stated light exposure at a fading rate.

    Display and window exposure fade cloth by the hour; projecting
    the grade at the stated exposure against the minimum states how
    long a garment can hang before the colour claim expires.
    """
    exposure_hours = values.positive("exposure_hours")
    loss_rate = values.positive("grade_loss_per_100h")
    min_grade = values.positive("min_grade")
    start_grade = values.positive("start_grade")
    remaining = start_grade - loss_rate * exposure_hours / 100
    hours_to_minimum = (start_grade - min_grade) * 100 / loss_rate
    return "faded_below_minimum" if remaining < min_grade else "colour_holds", {
        "remaining_grade": v.quantize(remaining),
        "hours_to_minimum": v.quantize(hours_to_minimum, "1"),
        "grade_lost": v.quantize(start_grade - remaining),
    }


@C("cycles_tested required_cycles:i failures:i")
def zipper_cycle_life(values: Values) -> CalcResult:
    """Zipper cycle life margin and failure share in the sample.

    A zip is cycled open and closed to the buyer requirement; the
    margin over required cycles and the failures in sample together
    state whether the slider or the teeth end the garment's life.
    """
    cycles_tested = values.positive("cycles_tested")
    required_cycles = values.positive_int("required_cycles")
    failure_count = values.integer("failures")
    cycle_margin = cycles_tested - required_cycles
    return "zipper_short_lived" if cycle_margin < 0 or failure_count else "zipper_durable", {
        "cycle_margin": v.quantize(cycle_margin, "1"),
        "life_multiple": v.quantize(cycles_tested / required_cycles, "0.0001"),
        "failures_in_sample": failure_count,
    }


@C("stretched_cm recovered_cm original_cm cycles:i")
def elastic_recovery_cycles(values: Values) -> CalcResult:
    """Elastic recovery share after the stated stretch cycles.

    Elastic that does not recover leaves waistbands loose; recovery
    is the regained length over the stretch applied, measured after
    cycling rather than on the first pull.
    """
    stretched = values.positive("stretched_cm")
    recovered = values.positive("recovered_cm")
    original = values.positive("original_cm")
    cycle_count = values.positive_int("cycles")
    if stretched <= original:
        raise out_of_range("stretched_cm must exceed original_cm", field="stretched_cm")
    recovery_share = (stretched - recovered) / (stretched - original)
    return "elastic_tired" if recovery_share < Decimal("0.9") else "elastic_recovers", {
        "recovery_pct": v.quantize(recovery_share * 100),
        "permanent_growth_cm": v.quantize(recovered - original),
        "cycles_tested": cycle_count,
    }


@C("before_cm after_cm washes:i tolerance_bp:bp=300")
def dimensional_stability_cycles(values: Values) -> CalcResult:
    """Dimensional change after washing against the tolerance.

    Shrinkage or growth after the stated wash count is the fit the
    customer keeps; change beyond tolerance in either direction is
    a returns reason, not a laboratory footnote.
    """
    before = values.positive("before_cm")
    after = values.positive("after_cm")
    wash_count = values.positive_int("washes")
    tolerance = values.bp_frac("tolerance_bp")
    change_share = (after - before) / before
    verdict = (
        "shrunk" if change_share < -tolerance else "grown" if change_share > tolerance else "stable"
    )
    return verdict, {
        "change_pct": v.quantize(change_share * 100),
        "change_cm": v.quantize(after - before),
        "change_per_wash_pct": v.quantize(change_share * 100 / wash_count, "0.0001"),
    }


@C("skew_cm width_cm bow_cm tolerance_bp:bp=300")
def skew_bow_percent(values: Values) -> CalcResult:
    """Skew and bow as shares of cloth width against tolerance.

    Skewed weft twists garments after washing and bowed weft bends
    stripes; both are measured as displacement over width and the
    worse of the two governs the fabric acceptance.
    """
    skew = values.decimal("skew_cm")
    cloth_width = values.positive("width_cm")
    bow = values.decimal("bow_cm")
    tolerance = values.bp_frac("tolerance_bp")
    skew_share = abs(skew) / cloth_width
    bow_share = abs(bow) / cloth_width
    worst_share = max(skew_share, bow_share)
    return "skew_bow_fail" if worst_share > tolerance else "grain_straight", {
        "skew_pct": v.quantize(skew_share * 100),
        "bow_pct": v.quantize(bow_share * 100),
        "worst_pct": v.quantize(worst_share * 100),
    }


@C("burst_pressure_kpa required_kpa specimen_area_cm2")
def bursting_strength_ball(values: Values) -> CalcResult:
    """Ball-burst pressure margin over the buyer requirement.

    Knitted cloth fails by bursting, not tearing; pressure margin
    and the force over the specimen area state whether the fabric
    weight or the yarn strength is the limiting choice.
    """
    burst_pressure = values.positive("burst_pressure_kpa")
    required_pressure = values.positive("required_kpa")
    specimen_area = values.positive("specimen_area_cm2")
    pressure_margin = burst_pressure - required_pressure
    return "burst_weak" if pressure_margin < 0 else "burst_holds", {
        "pressure_margin_kpa": v.quantize(pressure_margin),
        "margin_pct": v.quantize(pressure_margin * 100 / required_pressure),
        "burst_force_n": v.quantize(burst_pressure * specimen_area / 10),
    }


@C("cycles_to_endpoint required_cycles:i mass_loss_bp:bp")
def abrasion_endpoint_margin(values: Values) -> CalcResult:
    """Abrasion cycles to endpoint against the required cycles.

    Martindale abrasion runs to a stated endpoint of broken threads;
    cycles beyond requirement with the mass lost on the way state
    whether the cloth surface or its weight carries the result.
    """
    endpoint_cycles = values.positive("cycles_to_endpoint")
    required_cycles = values.positive_int("required_cycles")
    mass_loss = values.bp_frac("mass_loss_bp")
    cycle_margin = endpoint_cycles - required_cycles
    return "abrades_early" if cycle_margin < 0 else "abrasion_durable", {
        "cycle_margin": v.quantize(cycle_margin, "1"),
        "life_multiple": v.quantize(endpoint_cycles / required_cycles, "0.0001"),
        "mass_loss_pct": v.quantize(mass_loss * 100),
    }


@C("pilling_grade min_grade box_cycles:i")
def pilling_box_cycles(values: Values) -> CalcResult:
    """Pilling grade after the stated box cycles against minimum.

    Pilling is graded after tumbling in the pilling box; grade
    margin at the stated cycles is the appearance the garment keeps
    after the wear the box simulates.
    """
    pilling_grade = values.positive("pilling_grade")
    min_grade = values.positive("min_grade")
    box_cycles = values.positive_int("box_cycles")
    if pilling_grade > 5:
        raise out_of_range("pilling grades run to 5 at most", field="pilling_grade")
    return "pills" if pilling_grade < min_grade else "surface_clean", {
        "grade_margin": v.quantize(pilling_grade - min_grade),
        "box_cycles": box_cycles,
        "grade_per_1000_cycles": v.quantize(pilling_grade * 1000 / box_cycles),
    }


@C("snags_per_100cm2 max_snags_per_100cm2")
def snagging_resistance(values: Values) -> CalcResult:
    """Snag density against the buyer maximum per stated area.

    Snagged loops show on filament fabrics after wear; density over
    the inspected area against the maximum states whether the yarn
    choice or the weave density needs to change.
    """
    snag_density = values.decimal("snags_per_100cm2")
    max_snags = values.positive("max_snags_per_100cm2")
    snag_margin = max_snags - snag_density
    return "snags" if snag_margin < 0 else "snag_resistant", {
        "snag_margin_per_100cm2": v.quantize(snag_margin),
        "density_share_of_max_pct": v.quantize(snag_density * 100 / max_snags),
        "snags_per_m2": v.quantize(snag_density * 100, "1"),
    }


@C("impact_energy_j required_energy_j buttons:i")
def button_impact_margin(values: Values) -> CalcResult:
    """Button impact energy margin against the breakage requirement.

    Buttons crack under impact in laundering and pressing; energy
    margin over the requirement across the garment's buttons states
    whether the button material survives the wash plant.
    """
    impact_energy = values.positive("impact_energy_j")
    required_energy = values.positive("required_energy_j")
    button_count = values.positive_int("buttons")
    energy_margin = impact_energy - required_energy
    return "button_cracks" if energy_margin < 0 else "button_survives", {
        "energy_margin_j": v.quantize(energy_margin, "0.0001"),
        "margin_pct": v.quantize(energy_margin * 100 / required_energy),
        "garment_buttons": button_count,
    }


@C("spray_rating:i required_rating:i washes:i")
def rain_spray_rating(values: Values) -> CalcResult:
    """Spray-test rating after washing against the rainwear requirement."""
    rating = values.positive_int("spray_rating")
    required = values.positive_int("required_rating")
    washes = values.nonnegative_int("washes")
    return "spray_held" if rating >= required else "spray_wet_out", {
        "rating_margin": rating - required,
        "washes": washes,
    }


@C("head_before_mm:i head_after_mm:i")
def rain_head_retention(values: Values) -> CalcResult:
    """Hydrostatic head retained after washing and abrasion."""
    before = values.positive_int("head_before_mm")
    after = values.nonnegative_int("head_after_mm")
    retained = pct(Decimal(after), Decimal(before))
    return "head_retained" if retained >= 80 else "head_degraded", {
        "retained_pct": retained,
        "loss_mm": before - after,
    }


@C("seam_leak_minutes:i required_minutes:i pressure_mm:i")
def rain_seam_leak(values: Values) -> CalcResult:
    """Minutes to first seam leak under the stated water pressure."""
    minutes = values.nonnegative_int("seam_leak_minutes")
    required = values.positive_int("required_minutes")
    pressure = values.positive_int("pressure_mm")
    return "seam_sealed" if minutes >= required else "seam_leaks", {
        "margin_minutes": minutes - required,
        "pressure_mm": pressure,
    }


@C("dwr_grade:i initial_grade:i")
def dwr_repellency_decay(values: Values) -> CalcResult:
    """Durable water repellency grade decay from the initial finish."""
    grade = values.nonnegative_int("dwr_grade")
    initial = values.positive_int("initial_grade")
    return "dwr_held" if grade >= initial - 1 else "dwr_decayed", {"grade_loss": initial - grade}


@C("membrane_mvtr:i required_mvtr:i")
def rain_membrane_breathability(values: Values) -> CalcResult:
    """Membrane vapour transmission against the activity requirement."""
    mvtr = values.positive_int("membrane_mvtr")
    required = values.positive_int("required_mvtr")
    return "membrane_breathes" if mvtr >= required else "membrane_clammy", {
        "surplus": mvtr - required,
        "ratio": v.quantize(Decimal(mvtr) / required, "0.001"),
    }


@C("hood_brim_cm face_width_cm")
def rain_hood_coverage(values: Values) -> CalcResult:
    """Hood brim projection against face width for rain shedding."""
    brim = values.positive("hood_brim_cm")
    face = values.positive("face_width_cm")
    return "hood_sheds" if brim >= face / 2 else "hood_short", {
        "coverage_ratio": v.quantize(brim / face, "0.001")
    }


@C("cuff_circumference_cm wrist_circumference_cm")
def rain_cuff_seal(values: Values) -> CalcResult:
    """Cuff circumference against wrist for a rain seal without binding."""
    cuff = values.positive("cuff_circumference_cm")
    wrist = values.positive("wrist_circumference_cm")
    ease = cuff - wrist
    return "cuff_sealed" if Decimal(0) <= ease <= 3 else "cuff_open", {
        "ease_cm": v.quantize(ease, "0.1")
    }


@C("garment_weight_g rain_uptake_g")
def rain_weight_gain(values: Values) -> CalcResult:
    """Wet weight gain of the shell after rain exposure."""
    weight = values.positive("garment_weight_g")
    uptake = values.decimal("rain_uptake_g")
    gain = pct(uptake, weight)
    return "shell_sheds" if gain <= 10 else "shell_soaks", {
        "gain_pct": gain,
        "wet_weight_g": v.quantize(weight + uptake, "0.1"),
    }


FASTNESS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
