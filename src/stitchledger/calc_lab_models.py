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


_LAB_ROWS_1 = model_rows(
    "quality",
    "lab-dip-delta-e|l_standard:s l_batch:s a_standard:s a_batch:s b_standard:s "
    "b_batch:s tolerance=1|l_standard:decimal,l_batch:decimal,a_standard:decimal,"
    "a_batch:decimal,b_standard:decimal,b_batch:decimal,tolerance:positive|"
    "delta_l=l_batch - l_standard;delta_a=a_batch - a_standard;delta_b=b_batch - "
    "b_standard;delta_e=(delta_l ** 2 + delta_a ** 2 + delta_b ** 2).sqrt()|"
    "='shade_within_tolerance' if delta_e <= tolerance else 'shade_outside_tolerance'|"
    "delta_e~0.001;tolerance~0.001;delta_l~;delta_a~;delta_b~;"
    "lightness_direction='lighter' if delta_l > 0 else 'darker' if delta_l < 0 else "
    "'level';red_green_direction='redder' if delta_a > 0 else 'greener' if delta_a < 0 "
    "else 'level';yellow_blue_direction='yellower' if delta_b > 0 else 'bluer' if "
    "delta_b < 0 else 'level'|Lab-dip colour difference as CIELAB delta-E against "
    "tolerance.",
    "moisture-regain|conditioned_mass_g oven_dry_mass_g target_regain_bp:bp=850|"
    "conditioned:positive,dry:positive,target:bp_frac|"
    "!2:out_of_range:conditioned_mass_g must be at least oven_dry_mass_g:conditioned < "
    "dry;!2:out_of_range:target_regain_bp must be inside 0..10000:target < 0 or target "
    "> 1;regain=(conditioned - dry) / dry;content=(conditioned - dry) / conditioned;"
    "corrected=dry * (1 + target)|regain_at_target regain_off_target abs(regain - "
    "target) <= Decimal('0.005')|regain_pct~=regain * 100;"
    "moisture_content_pct~=content * 100;target_regain_pct~=target * 100;"
    "corrected_mass_g~=corrected;mass_difference_g~=conditioned - corrected|Moisture "
    "regain and content, with mass corrected to target regain.~Regain is water over "
    "oven-dry mass, moisture content is water over conditioned mass. Commercial weight "
    "answers to regain, so the corrected mass at target regain is the figure an "
    "invoice quantity should be checked against.",
    "yarn-evenness-cv|mean_tex std_dev_tex limit_cv_bp:bp=1400|mean:positive,"
    "std_dev:decimal,limit:bp_frac|!2:out_of_range:std_dev_tex not negative, "
    "limit_cv_bp inside 1..10000:std_dev < 0 or limit <= 0 or limit > 1;cv=std_dev / "
    "mean|evenness_within_limit evenness_over_limit cv <= limit|cv_pct~=cv * 100;"
    "limit_cv_pct~=limit * 100;margin_pct_points~=(limit - cv) * 100;mean_tex~=mean;"
    "std_dev_tex~=std_dev|Yarn evenness as coefficient of variation against a stated "
    "limit.~CV percent is standard deviation over mean count, it is the figure that "
    "predicts barré and weak places. The limit is a parameter because carded and "
    "combed yarns are judged differently.",
    "seam-efficiency|seam_strength_n fabric_strength_n min_efficiency_bp:bp=8000|"
    "seam:positive,fabric:positive,minimum:bp_frac|!2:out_of_range:min_efficiency_bp "
    "must be inside 1..10000:minimum <= 0 or minimum > 1;efficiency=seam / fabric|"
    "seam_efficient seam_weak efficiency >= minimum|efficiency_pct~=efficiency * 100;"
    "min_efficiency_pct~=minimum * 100;margin_n~0.1=seam - fabric * minimum;"
    "fabric_margin_n~0.1=fabric - seam|Seam strength as a share of the fabric it "
    "joins.~A seam stronger than the fabric is wasted thread and needle damage, a seam "
    "far weaker is the failure point. Efficiency against a stated minimum names which "
    "side of the trade a seam specification sits on.",
    "button-pull-strength|min_pull_force_n required_n=90 samples:i failures:i|"
    "minimum_force:positive,required:positive,samples:positive_int,failures:integer|"
    "!2:out_of_range:failures must be inside 0..samples:failures:failures < 0 or "
    "failures > samples|='attachment_failed' if failures else 'attachment_strong' if "
    "minimum_force >= required else 'attachment_weak'|"
    "min_pull_force_n~0.1=minimum_force;required_n~0.1=required;"
    "margin_n~0.1=minimum_force - required;failure_rate_pct=pct(Decimal(failures), "
    "Decimal(samples));samples;failures|Button attachment pull strength: weakest "
    "sample against requirement.~Childrenswear codes judge the weakest button, not the "
    "average: one detached button is the hazard. Any failure in sample fails the lot "
    "verdict however strong the minimum force looks.",
    "zipper-strength-margin|crosswise_strength_n required_crosswise_n slider_pull_n "
    "max_slider_pull_n|crosswise:positive,required:positive,slider:positive,"
    "max_slider:positive|strong=crosswise >= required;smooth=slider <= max_slider|"
    "='zipper_pass' if strong and smooth else 'zipper_weak' if not strong and smooth "
    "else 'zipper_stiff' if strong and (not smooth) else 'zipper_failed'|"
    "crosswise_margin_n~0.1=crosswise - required;crosswise_margin_pct=pct(crosswise - "
    "required, required);slider_margin_n~0.1=max_slider - slider;"
    "slider_share_of_max_pct=pct(slider, max_slider)|Zipper crosswise strength and "
    "slider pull against their limits.~A zipper must be strong across the chain and "
    "easy along it: crosswise strength has a floor, slider pull has a ceiling. Both "
    "margins are stated because passing one while failing the other is a different "
    "defect with a different fix.",
)

LAB_MODEL_CALCS = calcs_from(__name__) + _LAB_ROWS_1

LAB_TESTING_MODEL_CALCS = model_rows(
    "quality",
    "elastic-recovery-check|stretched_cm original_cm recovery_bp:bp|"
    "stretched_cm:positive,original_cm:positive,recovery_floor:bp_frac|"
    "!2:out_of_range:stretched_cm must exceed original_cm:stretched_cm:stretched_cm <= "
    "original_cm;extension=stretched_cm - original_cm|='recovery_floor_stated'|"
    "extension_cm~=extension;extension_pct~=extension * 100 / original_cm;"
    "max_residual_cm~=extension * (1 - recovery_floor)|Elastic recovery after stretch "
    "against the recovery floor.",
    "formaldehyde-limit-margin|measured_mg_kg limit_mg_kg|measured:positive,"
    "limit:positive|margin=limit - measured|formaldehyde_over formaldehyde_held margin "
    "< 0|margin_mg_kg~=margin;used_pct_of_limit~=measured * 100 / limit;"
    "measured_mg_kg~=measured|Formaldehyde result margin under the buyer limit.~Margin "
    "in milligrams and as a share of the limit states how much process variation the "
    "finish can absorb before a shipment fails a restricted-substance test.",
    "azo-dye-limit-margin|measured_mg_kg limit_mg_kg components:i|measured:positive,"
    "limit:positive,component_count:positive_int|margin=limit - measured|azo_over "
    "azo_held margin < 0|margin_mg_kg~=margin;used_pct_of_limit~=measured * 100 / "
    "limit;components=component_count|Azo amine result margin under the regulatory "
    "limit.~Each component is judged against the same limit, margin on the worst "
    "stated result, with component count, is the compliance figure the test report "
    "must defend.",
    "nickel-release-margin|release_ug_cm2_week limit_ug_cm2_week|release:positive,"
    "limit:positive|margin=limit - release|nickel_over nickel_held margin < 0|"
    "margin_ug_cm2_week~0.0001=margin;used_pct_of_limit~=release * 100 / limit;"
    "release_ug_cm2_week~0.0001=release|Nickel release from metal trims against the "
    "skin-contact limit.~Release rate margin states whether zips and snaps can touch "
    "skin for a season, a thin margin is a supplier change away from a recall, which "
    "the number makes visible.",
    "dimensional-change-warp|before_cm after_cm tolerance_bp:bp|before_cm:positive,"
    "after_cm:positive,tolerance_share:bp_frac|change_share=(after_cm - before_cm) / "
    "before_cm|shrinkage_over shrinkage_held abs(change_share) > tolerance_share|"
    "change_pct~=change_share * 100;change_cm~=after_cm - before_cm;"
    "tolerance_pct~=tolerance_share * 100|Dimensional change after washing against "
    "tolerance share.~Warp shrinkage beyond tolerance changes the size the buyer "
    "receives, change percent with margin states whether pattern compensation or "
    "fabric choice must move.",
    "spirality-twist-percent|twist_cm garment_length_cm tolerance_bp:bp|"
    "twist_cm:positive,length_cm:positive,tolerance_share:bp_frac|twist_share=twist_cm "
    "/ length_cm|spirality_over spirality_held twist_share > tolerance_share|"
    "twist_pct~=twist_share * 100;twist_cm~;tolerance_pct~=tolerance_share * 100|"
    "Spirality twist as a share of garment length against tolerance.~Leg twist after "
    "washing is measured as displacement over length, share against tolerance states "
    "whether yarn torque or fabric construction must change.",
    "seam-strength-margin|measured_n min_n|measured_n:positive,min_n:positive|"
    "margin_n=measured_n - min_n|seam_weak seam_held margin_n < 0|margin_n~;"
    "margin_pct_of_min~=margin_n * 100 / min_n;measured_n~|Seam strength margin over "
    "the buyer minimum in newtons.~Seam failure is the garment failure buyers test "
    "first, margin over minimum, as a share, states how much stitch density variation "
    "production can absorb.",
    "abrasion-cycle-margin|cycles:i min_cycles:i|cycle_count:positive_int,"
    "min_cycles:positive_int|margin_cycles=cycle_count - min_cycles|abrasion_weak "
    "abrasion_held margin_cycles < 0|margin_cycles=margin_cycles;"
    "margin_pct_of_min~=Decimal(margin_cycles) * 100 / min_cycles;cycles=cycle_count|"
    "Abrasion cycles survived against the buyer minimum.~Martindale cycles to endpoint "
    "decide whether fabric pills and thins in wear, margin in cycles and share states "
    "the durability headroom behind the claim.",
    "pilling-grade-margin|grade min_grade|grade:positive,min_grade:positive|"
    "margin=grade - min_grade|pilling_below pilling_held margin < 0|"
    "margin_grade~=margin;grade~;min_grade~|Pilling grade margin over the buyer "
    "minimum grade.~Pilling grades run one to five, margin in grade points is what a "
    "retest dispute is settled with, stated before the buyer laboratory states it "
    "instead.",
    "water-repellency-margin|measured_mm min_mm|measured_mm:positive,min_mm:positive|"
    "margin_mm=measured_mm - min_mm|repellency_weak repellency_held margin_mm < 0|"
    "margin_mm~;margin_pct_of_min~=margin_mm * 100 / min_mm;measured_mm~|Hydrostatic "
    "head margin over the repellency minimum.~Millimetres of water column held before "
    "penetration is the rainwear claim, margin states whether coating variation still "
    "leaves the garment waterproof as sold.",
    "ph-extract-margin|extract_ph min_ph max_ph|extract_ph:positive,min_ph:positive,"
    "max_ph:positive|!2:out_of_range:min_ph must be below max_ph:min_ph:min_ph >= "
    "max_ph;margin=min(extract_ph - min_ph, max_ph - extract_ph)|ph_outside_band "
    "ph_held margin < 0|extract_ph~;margin_ph~=margin;band_width~=max_ph - min_ph|"
    "Aqueous extract pH inside the buyer band, margin to edges.~pH outside the band "
    "irritates skin and signals poor rinsing, margin to the nearer edge states how "
    "much process drift the finish tolerates before the next test fails.",
    "lab-first-pass-rate|tests:i passed:i retests:i|test_count:positive_int,"
    "passed_count:positive_int,retest_count:positive_int|!2:out_of_range:passed cannot "
    "exceed tests:passed:passed_count > test_count;pass_share=Decimal(passed_count) / "
    "test_count|lab_pass_low lab_pass_held pass_share < Decimal('0.9')|"
    "first_pass_pct~=pass_share * 100;failed_tests=test_count - passed_count;"
    "retests=retest_count|Laboratory first-pass rate with retest load stated.~Tests "
    "passing first time over all tests, with retests counted, is the laboratory "
    "version of right-first-time, a low rate is production variation measured at the "
    "bench.",
)
