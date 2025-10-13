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


C.models(
    "formaldehyde-limit-margin|measured_mg_kg limit_mg_kg|measured:positive:measured_mg_kg,"
    "limit:positive:limit_mg_kg|margin=limit - measured|formaldehyde_over formaldehyde_held "
    "margin < 0|margin_mg_kg=v.quantize(margin);used_pct_of_limit=v.quantize(measured * 100 / "
    "limit);measured_mg_kg=v.quantize(measured)|Formaldehyde result margin under the buyer "
    "limit.~Margin in milligrams and as a share of the limit states how much process variation "
    "the finish can absorb before a shipment fails a restricted-substance test.",
    "azo-dye-limit-margin|measured_mg_kg limit_mg_kg components:i|"
    "measured:positive:measured_mg_kg,limit:positive:limit_mg_kg,"
    "component_count:positive_int:components|margin=limit - measured|azo_over azo_held margin "
    "< 0|margin_mg_kg=v.quantize(margin);used_pct_of_limit=v.quantize(measured * 100 / limit);"
    "components=component_count|Azo amine result margin under the regulatory limit.~Each "
    "component is judged against the same limit, margin on the worst stated result, with "
    "component count, is the compliance figure the test report must defend.",
    "nickel-release-margin|release_ug_cm2_week limit_ug_cm2_week|"
    "release:positive:release_ug_cm2_week,limit:positive:limit_ug_cm2_week|margin=limit - "
    "release|nickel_over nickel_held margin < 0|margin_ug_cm2_week=v.quantize(margin, "
    "'0.0001');used_pct_of_limit=v.quantize(release * 100 / limit);"
    "release_ug_cm2_week=v.quantize(release, '0.0001')|Nickel release from metal trims against "
    "the skin-contact limit.~Release rate margin states whether zips and snaps can touch skin "
    "for a season, a thin margin is a supplier change away from a recall, which the number "
    "makes visible.",
    "dimensional-change-warp|before_cm after_cm tolerance_bp:bp|before_cm:positive:before_cm,"
    "after_cm:positive:after_cm,tolerance_share:bp_frac:tolerance_bp|change_share=(after_cm - "
    "before_cm) / before_cm|shrinkage_over shrinkage_held abs(change_share) > tolerance_share|"
    "change_pct=v.quantize(change_share * 100);change_cm=v.quantize(after_cm - before_cm);"
    "tolerance_pct=v.quantize(tolerance_share * 100)|Dimensional change after washing against "
    "tolerance share.~Warp shrinkage beyond tolerance changes the size the buyer receives, "
    "change percent with margin states whether pattern compensation or fabric choice must move.",
    "spirality-twist-percent|twist_cm garment_length_cm tolerance_bp:bp|"
    "twist_cm:positive:twist_cm,length_cm:positive:garment_length_cm,"
    "tolerance_share:bp_frac:tolerance_bp|twist_share=twist_cm / length_cm|spirality_over "
    "spirality_held twist_share > tolerance_share|twist_pct=v.quantize(twist_share * 100);"
    "twist_cm=v.quantize(twist_cm);tolerance_pct=v.quantize(tolerance_share * 100)|Spirality "
    "twist as a share of garment length against tolerance.~Leg twist after washing is measured "
    "as displacement over length, share against tolerance states whether yarn torque or fabric "
    "construction must change.",
    "seam-strength-margin|measured_n min_n|measured_n:positive:measured_n,min_n:positive:min_n|"
    "margin_n=measured_n - min_n|seam_weak seam_held margin_n < 0|"
    "margin_n=v.quantize(margin_n);margin_pct_of_min=v.quantize(margin_n * 100 / min_n);"
    "measured_n=v.quantize(measured_n)|Seam strength margin over the buyer minimum in "
    "newtons.~Seam failure is the garment failure buyers test first, margin over minimum, as a "
    "share, states how much stitch density variation production can absorb.",
    "abrasion-cycle-margin|cycles:i min_cycles:i|cycle_count:positive_int:cycles,"
    "min_cycles:positive_int:min_cycles|margin_cycles=cycle_count - min_cycles|abrasion_weak "
    "abrasion_held margin_cycles < 0|margin_cycles=margin_cycles;"
    "margin_pct_of_min=v.quantize(Decimal(margin_cycles) * 100 / min_cycles);"
    "cycles=cycle_count|Abrasion cycles survived against the buyer minimum.~Martindale cycles "
    "to endpoint decide whether fabric pills and thins in wear, margin in cycles and share "
    "states the durability headroom behind the claim.",
    "pilling-grade-margin|grade min_grade|grade:positive:grade,min_grade:positive:min_grade|"
    "margin=grade - min_grade|pilling_below pilling_held margin < 0|"
    "margin_grade=v.quantize(margin);grade=v.quantize(grade);min_grade=v.quantize(min_grade)|"
    "Pilling grade margin over the buyer minimum grade.~Pilling grades run one to five, margin "
    "in grade points is what a retest dispute is settled with, stated before the buyer "
    "laboratory states it instead.",
    "water-repellency-margin|measured_mm min_mm|measured_mm:positive:measured_mm,"
    "min_mm:positive:min_mm|margin_mm=measured_mm - min_mm|repellency_weak repellency_held "
    "margin_mm < 0|margin_mm=v.quantize(margin_mm);margin_pct_of_min=v.quantize(margin_mm * "
    "100 / min_mm);measured_mm=v.quantize(measured_mm)|Hydrostatic head margin over the "
    "repellency minimum.~Millimetres of water column held before penetration is the rainwear "
    "claim, margin states whether coating variation still leaves the garment waterproof as "
    "sold.",
)

LAB_TESTING_MODEL_CALCS: tuple[Calc, ...] = C.calcs
