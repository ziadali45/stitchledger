"""Laboratory arithmetic: regain, evenness, seam and fastener strength.

Fabric physical and surface tests judge cloth; these models judge
conditioning, yarn uniformity, seam efficiency against the fabric it
joins, button and zipper strength against stated requirements,
colour rub fastness grades, and lab-dip colour difference from
CIELAB coordinates. Grades are ordinal half-steps and are validated
as such; delta-E is exact Decimal square root of squared component
differences, never a float approximation dressed as a measurement.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, model_rows
from stitchledger.engine import quality as C
from stitchledger.errors import out_of_range


def _grade(values: Values, name: str) -> Decimal:
    grade = values.decimal(name)
    if grade < 1 or grade > 5 or (grade * 2) != (grade * 2).to_integral_value():
        raise out_of_range(f"{name} must be a grey-scale grade 1..5 in half steps", field=name)
    return grade


@C("dry_grade wet_grade min_dry_grade=4 min_wet_grade=3")
def colour_rub_fastness_grade(values: Values) -> CalcResult:
    """Dry and wet rub fastness grades against stated minima.

    Wet rub is almost always the weaker result and the one that
    marks other garments in the wash, so dry and wet are judged
    separately against their own minima rather than averaged into
    a grade that hides the wet failure.
    """
    dry = _grade(values, "dry_grade")
    wet = _grade(values, "wet_grade")
    min_dry = _grade(values, "min_dry_grade")
    min_wet = _grade(values, "min_wet_grade")
    dry_pass = dry >= min_dry
    wet_pass = wet >= min_wet
    return (
        "rub_fastness_pass"
        if dry_pass and wet_pass
        else "wet_rub_failed"
        if dry_pass and not wet_pass
        else "dry_rub_failed"
        if wet_pass and not dry_pass
        else "rub_fastness_failed"
    ), {
        "dry_grade": v.quantize(dry, "0.1"),
        "wet_grade": v.quantize(wet, "0.1"),
        "dry_margin_grades": v.quantize(dry - min_dry, "0.1"),
        "wet_margin_grades": v.quantize(wet - min_wet, "0.1"),
        "worst_grade": v.quantize(min(dry, wet), "0.1"),
    }


@C("l_standard:s l_batch:s a_standard:s a_batch:s b_standard:s b_batch:s tolerance=1")
def lab_dip_delta_e(values: Values) -> CalcResult:
    """Lab-dip colour difference as CIELAB delta-E against tolerance.

    Component differences are signed inside the calculation so the
    direction of the miss is reported -- lighter or darker, redder
    or greener, yellower or bluer -- because the correction a dyer
    makes depends on direction, not only distance. Delta-E is the
    exact Decimal root of squared components.
    """
    tolerance = values.positive("tolerance")
    delta_l = values.decimal("l_batch") - values.decimal("l_standard")
    delta_a = values.decimal("a_batch") - values.decimal("a_standard")
    delta_b = values.decimal("b_batch") - values.decimal("b_standard")
    delta_e = (delta_l**2 + delta_a**2 + delta_b**2).sqrt()
    return "shade_within_tolerance" if delta_e <= tolerance else "shade_outside_tolerance", {
        "delta_e": v.quantize(delta_e, "0.001"),
        "tolerance": v.quantize(tolerance, "0.001"),
        "delta_l": v.quantize(delta_l),
        "delta_a": v.quantize(delta_a),
        "delta_b": v.quantize(delta_b),
        "lightness_direction": "lighter" if delta_l > 0 else "darker" if delta_l < 0 else "level",
        "red_green_direction": "redder" if delta_a > 0 else "greener" if delta_a < 0 else "level",
        "yellow_blue_direction": "yellower" if delta_b > 0 else "bluer" if delta_b < 0 else "level",
    }


_LAB_MODELS_MODELS_1 = model_rows("quality",
    "moisture-regain|conditioned_mass_g oven_dry_mass_g target_regain_bp:bp=850|"
    "conditioned:positive:conditioned_mass_g,dry:positive:oven_dry_mass_g,"
    "target:bp_frac:target_regain_bp|!2:out_of_range:conditioned_mass_g must be at least "
    "oven_dry_mass_g:conditioned < dry;!2:out_of_range:target_regain_bp must be inside "
    "0..10000:target < 0 or target > 1;regain=(conditioned - dry) / dry;content=(conditioned - "
    "dry) / conditioned;corrected=dry * (1 + target)|regain_at_target regain_off_target "
    "abs(regain - target) <= Decimal('0.005')|regain_pct=v.quantize(regain * 100);"
    "moisture_content_pct=v.quantize(content * 100);target_regain_pct=v.quantize(target * 100);"
    "corrected_mass_g=v.quantize(corrected);mass_difference_g=v.quantize(conditioned - "
    "corrected)|Moisture regain and content, with mass corrected to target regain.~Regain is "
    "water over oven-dry mass, moisture content is water over conditioned mass. Commercial "
    "weight answers to regain, so the corrected mass at target regain is the figure an invoice "
    "quantity should be checked against.",
    "yarn-evenness-cv|mean_tex std_dev_tex limit_cv_bp:bp=1400|mean:positive:mean_tex,"
    "std_dev:decimal:std_dev_tex,limit:bp_frac:limit_cv_bp|!2:out_of_range:std_dev_tex not "
    "negative, limit_cv_bp inside 1..10000:std_dev < 0 or limit <= 0 or limit > 1;cv=std_dev / "
    "mean|evenness_within_limit evenness_over_limit cv <= limit|cv_pct=v.quantize(cv * 100);"
    "limit_cv_pct=v.quantize(limit * 100);margin_pct_points=v.quantize((limit - cv) * 100);"
    "mean_tex=v.quantize(mean);std_dev_tex=v.quantize(std_dev)|Yarn evenness as coefficient of "
    "variation against a stated limit.~CV percent is standard deviation over mean count, it is "
    "the figure that predicts barré and weak places. The limit is a parameter because carded "
    "and combed yarns are judged differently.",
    "seam-efficiency|seam_strength_n fabric_strength_n min_efficiency_bp:bp=8000|"
    "seam:positive:seam_strength_n,fabric:positive:fabric_strength_n,"
    "minimum:bp_frac:min_efficiency_bp|!2:out_of_range:min_efficiency_bp must be inside "
    "1..10000:minimum <= 0 or minimum > 1;efficiency=seam / fabric|seam_efficient seam_weak "
    "efficiency >= minimum|efficiency_pct=v.quantize(efficiency * 100);"
    "min_efficiency_pct=v.quantize(minimum * 100);margin_n=v.quantize(seam - fabric * minimum, "
    "'0.1');fabric_margin_n=v.quantize(fabric - seam, '0.1')|Seam strength as a share of the "
    "fabric it joins.~A seam stronger than the fabric is wasted thread and needle damage, a "
    "seam far weaker is the failure point. Efficiency against a stated minimum names which "
    "side of the trade a seam specification sits on.",
    "button-pull-strength|min_pull_force_n required_n=90 samples:i failures:i|"
    "minimum_force:positive:min_pull_force_n,required:positive:required_n,"
    "samples:positive_int:samples,failures:integer:failures|!2:out_of_range:failures must be "
    "inside 0..samples:failures:failures < 0 or failures > samples|='attachment_failed' if "
    "failures else 'attachment_strong' if minimum_force >= required else 'attachment_weak'|"
    "min_pull_force_n=v.quantize(minimum_force, '0.1');required_n=v.quantize(required, '0.1');"
    "margin_n=v.quantize(minimum_force - required, '0.1');"
    "failure_rate_pct=pct(Decimal(failures), Decimal(samples));samples;failures|Button "
    "attachment pull strength: weakest sample against requirement.~Childrenswear codes judge "
    "the weakest button, not the average: one detached button is the hazard. Any failure in "
    "sample fails the lot verdict however strong the minimum force looks.",
    "zipper-strength-margin|crosswise_strength_n required_crosswise_n slider_pull_n "
    "max_slider_pull_n|crosswise:positive:crosswise_strength_n,"
    "required:positive:required_crosswise_n,slider:positive:slider_pull_n,"
    "max_slider:positive:max_slider_pull_n|strong=crosswise >= required;smooth=slider <= "
    "max_slider|='zipper_pass' if strong and smooth else 'zipper_weak' if not strong and "
    "smooth else 'zipper_stiff' if strong and (not smooth) else 'zipper_failed'|"
    "crosswise_margin_n=v.quantize(crosswise - required, '0.1');"
    "crosswise_margin_pct=pct(crosswise - required, required);"
    "slider_margin_n=v.quantize(max_slider - slider, '0.1');slider_share_of_max_pct=pct(slider,"
    " max_slider)|Zipper crosswise strength and slider pull against their limits.~A zipper "
    "must be strong across the chain and easy along it: crosswise strength has a floor, slider "
    "pull has a ceiling. Both margins are stated because passing one while failing the other "
    "is a different defect with a different fix.",
)

LAB_MODEL_CALCS = calcs_from(__name__) + _LAB_MODELS_MODELS_1

LAB_TESTING_MODEL_CALCS = model_rows("quality",
    "elastic-recovery-check|stretched_cm original_cm recovery_bp:bp|"
    "stretched_cm:positive:stretched_cm,original_cm:positive:original_cm,"
    "recovery_floor:bp_frac:recovery_bp|"
    "!2:out_of_range:stretched_cm must exceed original_cm:stretched_cm:stretched_cm <= original_cm;"
    "extension=stretched_cm - original_cm|='recovery_floor_stated'|"
    "extension_cm=v.quantize(extension);"
    "extension_pct=v.quantize(extension * 100 / original_cm);"
    "max_residual_cm=v.quantize(extension * (1 - recovery_floor))|"
    "Elastic recovery after stretch against the recovery floor.",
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
    "ph-extract-margin|extract_ph min_ph max_ph|extract_ph:positive:extract_ph,"
    "min_ph:positive:min_ph,max_ph:positive:max_ph|!2:out_of_range:min_ph must be below "
    "max_ph:min_ph:min_ph >= max_ph;margin=min(extract_ph - min_ph, max_ph - extract_ph)|"
    "ph_outside_band ph_held margin < 0|extract_ph=v.quantize(extract_ph);"
    "margin_ph=v.quantize(margin);band_width=v.quantize(max_ph - min_ph)|Aqueous extract pH "
    "inside the buyer band, margin to edges.~pH outside the band irritates skin and signals "
    "poor rinsing, margin to the nearer edge states how much process drift the finish "
    "tolerates before the next test fails.",
    "lab-first-pass-rate|tests:i passed:i retests:i|test_count:positive_int:tests,"
    "passed_count:positive_int:passed,retest_count:positive_int:retests|!2:out_of_range:passed "
    "cannot exceed tests:passed:passed_count > test_count;pass_share=Decimal(passed_count) / "
    "test_count|lab_pass_low lab_pass_held pass_share < Decimal('0.9')|"
    "first_pass_pct=v.quantize(pass_share * 100);failed_tests=test_count - passed_count;"
    "retests=retest_count|Laboratory first-pass rate with retest load stated.~Tests passing "
    "first time over all tests, with retests counted, is the laboratory version of "
    "right-first-time, a low rate is production variation measured at the bench.",
)
