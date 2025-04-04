"""Laboratory testing arithmetic: restricted substances and stability.

Buyer restricted-substance lists cap formaldehyde, azo dyes and
nickel release; pH, dimensional change and spirality decide
whether a garment survives washing as sold. These calculators
state margin against the limit, not just pass or fail.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped
from stitchledger.errors import out_of_range

C = grouped("quality")


@C("measured_mg_kg limit_mg_kg")
def formaldehyde_limit_margin(values: Values) -> CalcResult:
    """Formaldehyde result margin under the buyer limit.

    Margin in milligrams and as a share of the limit states how
    much process variation the finish can absorb before a
    shipment fails a restricted-substance test.
    """
    measured = values.positive("measured_mg_kg")
    limit = values.positive("limit_mg_kg")
    margin = limit - measured
    return "formaldehyde_over" if margin < 0 else "formaldehyde_held", {
        "margin_mg_kg": v.quantize(margin),
        "used_pct_of_limit": v.quantize(measured * 100 / limit),
        "measured_mg_kg": v.quantize(measured),
    }


@C("measured_mg_kg limit_mg_kg components:i")
def azo_dye_limit_margin(values: Values) -> CalcResult:
    """Azo amine result margin under the regulatory limit.

    Each component is judged against the same limit; margin on
    the worst stated result, with component count, is the
    compliance figure the test report must defend.
    """
    measured = values.positive("measured_mg_kg")
    limit = values.positive("limit_mg_kg")
    component_count = values.positive_int("components")
    margin = limit - measured
    return "azo_over" if margin < 0 else "azo_held", {
        "margin_mg_kg": v.quantize(margin),
        "used_pct_of_limit": v.quantize(measured * 100 / limit),
        "components": component_count,
    }


@C("release_ug_cm2_week limit_ug_cm2_week")
def nickel_release_margin(values: Values) -> CalcResult:
    """Nickel release from metal trims against the skin-contact limit.

    Release rate margin states whether zips and snaps can touch
    skin for a season; a thin margin is a supplier change away
    from a recall, which the number makes visible.
    """
    release = values.positive("release_ug_cm2_week")
    limit = values.positive("limit_ug_cm2_week")
    margin = limit - release
    return "nickel_over" if margin < 0 else "nickel_held", {
        "margin_ug_cm2_week": v.quantize(margin, "0.0001"),
        "used_pct_of_limit": v.quantize(release * 100 / limit),
        "release_ug_cm2_week": v.quantize(release, "0.0001"),
    }


@C("extract_ph min_ph max_ph")
def ph_extract_margin(values: Values) -> CalcResult:
    """Aqueous extract pH inside the buyer band, margin to edges.

    pH outside the band irritates skin and signals poor rinsing;
    margin to the nearer edge states how much process drift the
    finish tolerates before the next test fails.
    """
    extract_ph = values.positive("extract_ph")
    min_ph = values.positive("min_ph")
    max_ph = values.positive("max_ph")
    if min_ph >= max_ph:
        raise out_of_range("min_ph must be below max_ph", field="min_ph")
    margin = min(extract_ph - min_ph, max_ph - extract_ph)
    return "ph_outside_band" if margin < 0 else "ph_held", {
        "extract_ph": v.quantize(extract_ph),
        "margin_ph": v.quantize(margin),
        "band_width": v.quantize(max_ph - min_ph),
    }


@C("before_cm after_cm tolerance_bp:bp")
def dimensional_change_warp(values: Values) -> CalcResult:
    """Dimensional change after washing against tolerance share.

    Warp shrinkage beyond tolerance changes the size the buyer
    receives; change percent with margin states whether pattern
    compensation or fabric choice must move.
    """
    before_cm = values.positive("before_cm")
    after_cm = values.positive("after_cm")
    tolerance_share = values.bp_frac("tolerance_bp")
    change_share = (after_cm - before_cm) / before_cm
    return "shrinkage_over" if abs(change_share) > tolerance_share else "shrinkage_held", {
        "change_pct": v.quantize(change_share * 100),
        "change_cm": v.quantize(after_cm - before_cm),
        "tolerance_pct": v.quantize(tolerance_share * 100),
    }


@C("twist_cm garment_length_cm tolerance_bp:bp")
def spirality_twist_percent(values: Values) -> CalcResult:
    """Spirality twist as a share of garment length against tolerance.

    Leg twist after washing is measured as displacement over
    length; share against tolerance states whether yarn torque
    or fabric construction must change.
    """
    twist_cm = values.positive("twist_cm")
    length_cm = values.positive("garment_length_cm")
    tolerance_share = values.bp_frac("tolerance_bp")
    twist_share = twist_cm / length_cm
    return "spirality_over" if twist_share > tolerance_share else "spirality_held", {
        "twist_pct": v.quantize(twist_share * 100),
        "twist_cm": v.quantize(twist_cm),
        "tolerance_pct": v.quantize(tolerance_share * 100),
    }


@C("measured_n min_n")
def seam_strength_margin(values: Values) -> CalcResult:
    """Seam strength margin over the buyer minimum in newtons.

    Seam failure is the garment failure buyers test first;
    margin over minimum, as a share, states how much stitch
    density variation production can absorb.
    """
    measured_n = values.positive("measured_n")
    min_n = values.positive("min_n")
    margin_n = measured_n - min_n
    return "seam_weak" if margin_n < 0 else "seam_held", {
        "margin_n": v.quantize(margin_n),
        "margin_pct_of_min": v.quantize(margin_n * 100 / min_n),
        "measured_n": v.quantize(measured_n),
    }


@C("cycles:i min_cycles:i")
def abrasion_cycle_margin(values: Values) -> CalcResult:
    """Abrasion cycles survived against the buyer minimum.

    Martindale cycles to endpoint decide whether fabric pills
    and thins in wear; margin in cycles and share states the
    durability headroom behind the claim.
    """
    cycle_count = values.positive_int("cycles")
    min_cycles = values.positive_int("min_cycles")
    margin_cycles = cycle_count - min_cycles
    return "abrasion_weak" if margin_cycles < 0 else "abrasion_held", {
        "margin_cycles": margin_cycles,
        "margin_pct_of_min": v.quantize(Decimal(margin_cycles) * 100 / min_cycles),
        "cycles": cycle_count,
    }


@C("grade min_grade")
def pilling_grade_margin(values: Values) -> CalcResult:
    """Pilling grade margin over the buyer minimum grade.

    Pilling grades run one to five; margin in grade points is
    what a retest dispute is settled with, stated before the
    buyer laboratory states it instead.
    """
    grade = values.positive("grade")
    min_grade = values.positive("min_grade")
    margin = grade - min_grade
    return "pilling_below" if margin < 0 else "pilling_held", {
        "margin_grade": v.quantize(margin),
        "grade": v.quantize(grade),
        "min_grade": v.quantize(min_grade),
    }


@C("measured_mm min_mm")
def water_repellency_margin(values: Values) -> CalcResult:
    """Hydrostatic head margin over the repellency minimum.

    Millimetres of water column held before penetration is the
    rainwear claim; margin states whether coating variation
    still leaves the garment waterproof as sold.
    """
    measured_mm = values.positive("measured_mm")
    min_mm = values.positive("min_mm")
    margin_mm = measured_mm - min_mm
    return "repellency_weak" if margin_mm < 0 else "repellency_held", {
        "margin_mm": v.quantize(margin_mm),
        "margin_pct_of_min": v.quantize(margin_mm * 100 / min_mm),
        "measured_mm": v.quantize(measured_mm),
    }


@C("stretched_cm original_cm recovery_bp:bp")
def elastic_recovery_check(values: Values) -> CalcResult:
    """Elastic recovery after stretch against the recovery floor.

    Waistband elastic that does not recover changes the size;
    recovered share of stretch against the floor states
    whether the trim survives a season of wear.
    """
    stretched_cm = values.positive("stretched_cm")
    original_cm = values.positive("original_cm")
    recovery_floor = values.bp_frac("recovery_bp")
    if stretched_cm <= original_cm:
        raise out_of_range("stretched_cm must exceed original_cm", field="stretched_cm")
    extension = stretched_cm - original_cm
    return "recovery_floor_stated", {
        "extension_cm": v.quantize(extension),
        "extension_pct": v.quantize(extension * 100 / original_cm),
        "max_residual_cm": v.quantize(extension * (1 - recovery_floor)),
    }


@C("tests:i passed:i retests:i")
def lab_first_pass_rate(values: Values) -> CalcResult:
    """Laboratory first-pass rate with retest load stated.

    Tests passing first time over all tests, with retests
    counted, is the laboratory version of right-first-time;
    a low rate is production variation measured at the bench.
    """
    test_count = values.positive_int("tests")
    passed_count = values.positive_int("passed")
    retest_count = values.positive_int("retests")
    if passed_count > test_count:
        raise out_of_range("passed cannot exceed tests", field="passed")
    pass_share = Decimal(passed_count) / test_count
    return "lab_pass_low" if pass_share < Decimal("0.9") else "lab_pass_held", {
        "first_pass_pct": v.quantize(pass_share * 100),
        "failed_tests": test_count - passed_count,
        "retests": retest_count,
    }


LAB_TESTING_MODEL_CALCS: tuple[Calc, ...] = C.calcs
