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
from stitchledger.engine import Calc, Values, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("quality")


@C("conditioned_mass_g oven_dry_mass_g target_regain_bp:bp=850")
def moisture_regain(values: Values) -> dict[str, object]:
    """Moisture regain and content, with mass corrected to target regain.

    Regain is water over oven-dry mass; moisture content is water
    over conditioned mass. Commercial weight answers to regain, so
    the corrected mass at target regain is the figure an invoice
    quantity should be checked against.
    """
    conditioned = values.positive("conditioned_mass_g")
    dry = values.positive("oven_dry_mass_g")
    target = values.bp_frac("target_regain_bp")
    if conditioned < dry:
        raise out_of_range("conditioned_mass_g must be at least oven_dry_mass_g")
    if target < 0 or target > 1:
        raise out_of_range("target_regain_bp must be inside 0..10000")
    regain = (conditioned - dry) / dry
    content = (conditioned - dry) / conditioned
    corrected = dry * (1 + target)
    return verdict_payload(
        "regain_at_target" if abs(regain - target) <= Decimal("0.005") else "regain_off_target",
        regain_pct=v.quantize(regain * 100),
        moisture_content_pct=v.quantize(content * 100),
        target_regain_pct=v.quantize(target * 100),
        corrected_mass_g=v.quantize(corrected),
        mass_difference_g=v.quantize(conditioned - corrected),
    )


@C("mean_tex std_dev_tex limit_cv_bp:bp=1400")
def yarn_evenness_cv(values: Values) -> dict[str, object]:
    """Yarn evenness as coefficient of variation against a stated limit.

    CV percent is standard deviation over mean count; it is the
    figure that predicts barré and weak places. The limit is a
    parameter because carded and combed yarns are judged differently.
    """
    mean = values.positive("mean_tex")
    std_dev = values.decimal("std_dev_tex")
    limit = values.bp_frac("limit_cv_bp")
    if std_dev < 0 or limit <= 0 or limit > 1:
        raise out_of_range("std_dev_tex not negative, limit_cv_bp inside 1..10000")
    cv = std_dev / mean
    return verdict_payload(
        "evenness_within_limit" if cv <= limit else "evenness_over_limit",
        cv_pct=v.quantize(cv * 100),
        limit_cv_pct=v.quantize(limit * 100),
        margin_pct_points=v.quantize((limit - cv) * 100),
        mean_tex=v.quantize(mean),
        std_dev_tex=v.quantize(std_dev),
    )


@C("seam_strength_n fabric_strength_n min_efficiency_bp:bp=8000")
def seam_efficiency(values: Values) -> dict[str, object]:
    """Seam strength as a share of the fabric it joins.

    A seam stronger than the fabric is wasted thread and needle
    damage; a seam far weaker is the failure point. Efficiency
    against a stated minimum names which side of the trade a seam
    specification sits on.
    """
    seam = values.positive("seam_strength_n")
    fabric = values.positive("fabric_strength_n")
    minimum = values.bp_frac("min_efficiency_bp")
    if minimum <= 0 or minimum > 1:
        raise out_of_range("min_efficiency_bp must be inside 1..10000")
    efficiency = seam / fabric
    return verdict_payload(
        "seam_efficient" if efficiency >= minimum else "seam_weak",
        efficiency_pct=v.quantize(efficiency * 100),
        min_efficiency_pct=v.quantize(minimum * 100),
        margin_n=v.quantize(seam - fabric * minimum, "0.1"),
        fabric_margin_n=v.quantize(fabric - seam, "0.1"),
    )


@C("min_pull_force_n required_n=90 samples:i failures:i")
def button_pull_strength(values: Values) -> dict[str, object]:
    """Button attachment pull strength: weakest sample against requirement.

    Childrenswear codes judge the weakest button, not the average:
    one detached button is the hazard. Any failure in sample fails
    the lot verdict however strong the minimum force looks.
    """
    minimum_force = values.positive("min_pull_force_n")
    required = values.positive("required_n")
    samples = values.positive_int("samples")
    failures = values.integer("failures")
    if failures < 0 or failures > samples:
        raise out_of_range("failures must be inside 0..samples", field="failures")
    return verdict_payload(
        "attachment_failed"
        if failures
        else "attachment_strong"
        if minimum_force >= required
        else "attachment_weak",
        min_pull_force_n=v.quantize(minimum_force, "0.1"),
        required_n=v.quantize(required, "0.1"),
        margin_n=v.quantize(minimum_force - required, "0.1"),
        failure_rate_pct=pct(Decimal(failures), Decimal(samples)),
        samples=samples,
        failures=failures,
    )


@C("crosswise_strength_n required_crosswise_n slider_pull_n max_slider_pull_n")
def zipper_strength_margin(values: Values) -> dict[str, object]:
    """Zipper crosswise strength and slider pull against their limits.

    A zipper must be strong across the chain and easy along it:
    crosswise strength has a floor, slider pull has a ceiling.
    Both margins are stated because passing one while failing the
    other is a different defect with a different fix.
    """
    crosswise = values.positive("crosswise_strength_n")
    required = values.positive("required_crosswise_n")
    slider = values.positive("slider_pull_n")
    max_slider = values.positive("max_slider_pull_n")
    strong = crosswise >= required
    smooth = slider <= max_slider
    return verdict_payload(
        "zipper_pass"
        if strong and smooth
        else "zipper_weak"
        if not strong and smooth
        else "zipper_stiff"
        if strong and not smooth
        else "zipper_failed",
        crosswise_margin_n=v.quantize(crosswise - required, "0.1"),
        crosswise_margin_pct=pct(crosswise - required, required),
        slider_margin_n=v.quantize(max_slider - slider, "0.1"),
        slider_share_of_max_pct=pct(slider, max_slider),
    )


def _grade(values: Values, name: str) -> Decimal:
    grade = values.decimal(name)
    if grade < 1 or grade > 5 or (grade * 2) != (grade * 2).to_integral_value():
        raise out_of_range(f"{name} must be a grey-scale grade 1..5 in half steps", field=name)
    return grade


@C("dry_grade wet_grade min_dry_grade=4 min_wet_grade=3")
def colour_rub_fastness_grade(values: Values) -> dict[str, object]:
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
    return verdict_payload(
        "rub_fastness_pass"
        if dry_pass and wet_pass
        else "wet_rub_failed"
        if dry_pass and not wet_pass
        else "dry_rub_failed"
        if wet_pass and not dry_pass
        else "rub_fastness_failed",
        dry_grade=v.quantize(dry, "0.1"),
        wet_grade=v.quantize(wet, "0.1"),
        dry_margin_grades=v.quantize(dry - min_dry, "0.1"),
        wet_margin_grades=v.quantize(wet - min_wet, "0.1"),
        worst_grade=v.quantize(min(dry, wet), "0.1"),
    )


@C("l_standard:s l_batch:s a_standard:s a_batch:s b_standard:s b_batch:s tolerance=1")
def lab_dip_delta_e(values: Values) -> dict[str, object]:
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
    return verdict_payload(
        "shade_within_tolerance" if delta_e <= tolerance else "shade_outside_tolerance",
        delta_e=v.quantize(delta_e, "0.001"),
        tolerance=v.quantize(tolerance, "0.001"),
        delta_l=v.quantize(delta_l),
        delta_a=v.quantize(delta_a),
        delta_b=v.quantize(delta_b),
        lightness_direction="lighter" if delta_l > 0 else "darker" if delta_l < 0 else "level",
        red_green_direction="redder" if delta_a > 0 else "greener" if delta_a < 0 else "level",
        yellow_blue_direction="yellower" if delta_b > 0 else "bluer" if delta_b < 0 else "level",
    )


LAB_MODEL_CALCS: tuple[Calc, ...] = C.calcs
