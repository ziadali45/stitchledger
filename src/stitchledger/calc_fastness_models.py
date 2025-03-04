"""Fastness and durability arithmetic for the testing laboratory.

Colour fastness, zipper cycles, elastic recovery and dimensional
stability are graded against buyer minima. These calculators state
the margin over the minimum and the cycles or washes a specimen
survives, so a borderline result is a number before it is a claim.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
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


FASTNESS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
