"""Pattern-room arithmetic: darts, pleats, gathers and wearing ease.

The pattern is where fabric consumption is decided before a marker
exists. These calculators price the shaping choices a pattern maker
states on the tech pack: how much intake each dart carries, what a
pleat fold costs in cloth, how much extra width gathering consumes,
and whether wearing ease sits inside the block's stated band.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range

C = grouped("production")


@C("hip_cm waist_cm darts:i")
def dart_intake_distribution(values: Values) -> CalcResult:
    """Hip-to-waist intake shared across the stated darts.

    One deep dart distorts the cloth around its point; pattern rooms
    split intake so no single dart carries more than about four
    centimetres, and the per-dart figure is that decision in numbers.
    """
    hip = values.positive("hip_cm")
    waist = values.positive("waist_cm")
    dart_count = values.positive_int("darts")
    intake = hip - waist
    if intake <= 0:
        raise out_of_range("hip_cm must exceed waist_cm for dart intake", field="hip_cm")
    per_dart = intake / dart_count
    return "split_darts" if per_dart > 4 else "balanced", {
        "intake_cm": v.quantize(intake),
        "per_dart_cm": v.quantize(per_dart),
        "dart_point_allowance_cm": v.quantize(per_dart / 2),
    }


@C("finished_width_cm pleats:i pleat_depth_cm fabric_width_cm")
def pleat_fabric_allowance(values: Values) -> CalcResult:
    """Cloth width a pleated panel consumes against the fabric width.

    Each pleat folds twice its depth of cloth under the face, so a
    panel that finishes narrow can still need a full fabric width;
    the verdict names whether one width carries the panel at all.
    """
    panel_finished = values.positive("finished_width_cm")
    pleat_count = values.positive_int("pleats")
    pleat_depth = values.positive("pleat_depth_cm")
    fabric_width = values.positive("fabric_width_cm")
    consumed = panel_finished + 2 * pleat_depth * pleat_count
    return "exceeds_width" if consumed > fabric_width else "within_width", {
        "consumed_width_cm": v.quantize(consumed),
        "fold_cloth_cm": v.quantize(consumed - panel_finished),
        "width_use_pct": v.quantize(consumed * 100 / fabric_width),
    }


@C("finished_width_cm gather_ratio seam_allowance_cm=1.5 panels:i=1")
def gather_ratio_consumption(values: Values) -> CalcResult:
    """Cut width for a gathered panel at a stated fullness ratio.

    Gathering pulls a wide cut down to the finished width; the ratio
    is the fullness the buyer sees, and the seam allowance is added
    per panel edge before the cloth is costed, not after.
    """
    gather_finished = values.positive("finished_width_cm")
    gather_ratio = values.positive("gather_ratio")
    allowance = values.decimal("seam_allowance_cm")
    panel_count = values.positive_int("panels")
    if gather_ratio < 1:
        raise out_of_range("gather_ratio below 1 is easing, not gathering", field="gather_ratio")
    cut_width = gather_finished * gather_ratio + 2 * allowance
    return "full_gather" if gather_ratio >= 2 else "soft_gather", {
        "cut_width_cm": v.quantize(cut_width),
        "total_cut_cm": v.quantize(cut_width * panel_count),
        "fullness_cloth_cm": v.quantize(gather_finished * (gather_ratio - 1) * panel_count),
    }


@C("body_cm garment_cm min_ease_cm max_ease_cm")
def ease_allowance_check(values: Values) -> CalcResult:
    """Wearing ease of a garment measurement against its stated band.

    Ease below the band binds on the body and above it reads as a
    size up; the tech pack states both bounds so the check is a
    measurement verdict, not a fit-session opinion.
    """
    body = values.positive("body_cm")
    garment = values.positive("garment_cm")
    min_ease = values.decimal("min_ease_cm")
    max_ease = values.decimal("max_ease_cm")
    if max_ease < min_ease:
        raise out_of_range("max_ease_cm must not be below min_ease_cm", field="max_ease_cm")
    ease = garment - body
    verdict = "tight" if ease < min_ease else "oversized" if ease > max_ease else "in_band"
    return verdict, {
        "ease_cm": v.quantize(ease),
        "ease_pct_of_body": v.quantize(ease * 100 / body),
        "band_width_cm": v.quantize(max_ease - min_ease),
    }


@C("armhole_cm sleeve_cap_cm ease_target_cm=2.5")
def sleeve_cap_ease(values: Values) -> CalcResult:
    """Sleeve-cap ease over the armhole against the stated target.

    A set-in sleeve cap is cut longer than the armhole and eased in;
    too little pulls the armhole, too much puckers the cap, so the
    difference is checked against the block target before cutting.
    """
    armhole = values.positive("armhole_cm")
    sleeve_cap = values.positive("sleeve_cap_cm")
    ease_target = values.decimal("ease_target_cm")
    cap_ease = sleeve_cap - armhole
    verdict = (
        "cap_short" if cap_ease < 0 else "cap_full" if cap_ease > ease_target * 2 else "set_in"
    )
    return verdict, {
        "cap_ease_cm": v.quantize(cap_ease),
        "ease_over_target_cm": v.quantize(cap_ease - ease_target),
        "ease_pct_of_armhole": v.quantize(cap_ease * 100 / armhole),
    }


@C("neck_cm collar_stand_cm collar_fall_cm seam_allowance_cm=1")
def collar_roll_allowance(values: Values) -> CalcResult:
    """Collar cloth length with stand, fall and roll allowance.

    The collar rolls over the stand, so its cut length is the neck
    measure plus twice the stand height it folds over; understating
    the roll is why collars stand away from the neck in wear.
    """
    neck = values.positive("neck_cm")
    stand = values.positive("collar_stand_cm")
    fall = values.positive("collar_fall_cm")
    allowance = values.decimal("seam_allowance_cm")
    cut_length = neck + 2 * stand + 2 * allowance
    return "fall_covers_stand" if fall > stand else "stand_shows", {
        "cut_length_cm": v.quantize(cut_length),
        "roll_allowance_cm": v.quantize(2 * stand),
        "fall_over_stand_cm": v.quantize(fall - stand),
    }


@C("waist_cm band_rest_cm stretch_bp:bp")
def waistband_stretch_fit(values: Values) -> CalcResult:
    """Elastic waistband rest length stretched to the waist measure.

    The band is cut shorter than the waist and stretches to fit; the
    working stretch must stay inside the elastic's stated recovery
    range or the waistband grows loose within a few wears.
    """
    waist = values.positive("waist_cm")
    band_rest = values.positive("band_rest_cm")
    stretch_limit = values.bp_frac("stretch_bp")
    if band_rest >= waist:
        raise out_of_range("band_rest_cm must be below waist_cm to grip", field="band_rest_cm")
    working_stretch = (waist - band_rest) / band_rest
    return "overstretched" if working_stretch > stretch_limit else "grips", {
        "working_stretch_pct": v.quantize(working_stretch * 100),
        "stretch_headroom_pct": v.quantize((stretch_limit - working_stretch) * 100),
        "negative_ease_cm": v.quantize(waist - band_rest),
    }


@C("hem_circumference_cm hem_depth_cm garments:i fabric_price_per_m:m")
def hem_allowance_cost(values: Values) -> CalcResult:
    """Cloth and cost turned up in hems across an order.

    A deep hem on a wide skirt is real fabric: circumference times
    twice the depth for the double turn, priced per garment so the
    buyer sees what the hem specification costs the order.
    """
    circumference = values.positive("hem_circumference_cm")
    hem_depth = values.positive("hem_depth_cm")
    garment_count = values.positive_int("garments")
    price_per_m = values.positive_int("fabric_price_per_m")
    hem_area_m2 = circumference * 2 * hem_depth / 10_000
    return "deep_hem" if hem_depth >= 5 else "standard_hem", {
        "hem_cloth_m2_per_garment": v.quantize(hem_area_m2, "0.0001"),
        "order_hem_cloth_m2": v.quantize(hem_area_m2 * garment_count),
        "hem_cost_cents_per_garment": ceil(hem_area_m2 * price_per_m),
    }


@C("pocket_width_cm pocket_depth_cm pockets:i seam_allowance_cm=1")
def pocket_bag_consumption(values: Values) -> CalcResult:
    """Pocket-bag cloth per garment from width, depth and allowance.

    Pocketing is bought as its own cloth and costed by area; the bag
    is two layers plus seam allowance on every edge, so the stated
    pocket size understates the cut size by the allowance frame.
    """
    pocket_width = values.positive("pocket_width_cm")
    pocket_depth = values.positive("pocket_depth_cm")
    pocket_count = values.positive_int("pockets")
    allowance = values.decimal("seam_allowance_cm")
    cut_area = (pocket_width + 2 * allowance) * (pocket_depth + 2 * allowance) * 2
    return "deep_pocket" if pocket_depth >= 18 else "standard_pocket", {
        "cut_area_cm2_per_pocket": v.quantize(cut_area),
        "garment_pocketing_m2": v.quantize(cut_area * pocket_count / 10_000, "0.0001"),
        "allowance_area_cm2": v.quantize(cut_area - pocket_width * pocket_depth * 2),
    }


@C("placket_length_cm overlap_cm buttons:i button_diameter_mm")
def placket_overlap_plan(values: Values) -> CalcResult:
    """Button spacing and overlap cover along a placket.

    Buttons share the placket length between first and last hole;
    the overlap must cover the button diameter with cloth to spare
    or the placket gapes between buttons under strain.
    """
    placket_length = values.positive("placket_length_cm")
    overlap = values.positive("overlap_cm")
    button_count = values.positive_int("buttons")
    button_diameter = values.positive("button_diameter_mm")
    if button_count < 2:
        raise out_of_range("buttons must be at least 2 to space a placket", field="buttons")
    spacing = placket_length / (button_count - 1)
    cover_margin = overlap * 10 - button_diameter
    return "gapes" if cover_margin < 5 else "covered", {
        "button_spacing_cm": v.quantize(spacing),
        "cover_margin_mm": v.quantize(cover_margin),
        "holes_per_metre": v.quantize(Decimal(button_count) * 100 / placket_length),
    }


@C("seam_length_cm notches:i min_spacing_cm=8")
def notch_spacing_plan(values: Values) -> CalcResult:
    """Alignment notch spacing along a seam against the minimum.

    Notches guide the machinist matching two plies; crowded notches
    tear the allowance and sparse ones let the seam drift, so the
    spacing is stated and checked against the pattern-room minimum.
    """
    seam_length = values.positive("seam_length_cm")
    notch_count = values.positive_int("notches")
    min_spacing = values.decimal("min_spacing_cm")
    spacing = seam_length / (notch_count + 1)
    return "crowded" if spacing < min_spacing else "guided", {
        "notch_spacing_cm": v.quantize(spacing),
        "segments": notch_count + 1,
        "spacing_over_minimum_cm": v.quantize(spacing - min_spacing),
    }


@C("base_cm grade_increment_cm sizes:i size_step:i=1")
def grade_rule_stack(values: Values) -> CalcResult:
    """Measurement at a graded size from the base and increment.

    Grading moves each point of measure by a stated increment per
    size; the stack from the smallest to the largest size is where
    a small increment error becomes a fit failure at the extremes.
    """
    base_measure = values.positive("base_cm")
    increment = values.decimal("grade_increment_cm")
    size_count = values.positive_int("sizes")
    size_step = values.integer("size_step")
    if size_step >= size_count:
        raise out_of_range("size_step must land inside the size range", field="size_step")
    graded = base_measure + increment * size_step
    return "extreme_size" if size_step in (0, size_count - 1) else "core_size", {
        "graded_cm": v.quantize(graded),
        "smallest_cm": v.quantize(base_measure),
        "largest_cm": v.quantize(base_measure + increment * (size_count - 1)),
        "total_spread_cm": v.quantize(increment * (size_count - 1)),
    }


@C("bust_cm underbust_cm")
def bra_cup_difference(values: Values) -> CalcResult:
    """Cup size from bust minus underbust circumference."""
    bust = values.positive("bust_cm")
    underbust = values.positive("underbust_cm")
    diff = bust - underbust
    return "cup_full" if diff >= 15 else "cup_standard", {
        "difference_cm": v.quantize(diff, "0.1"),
        "cup_steps": int(diff // Decimal("2.5")),
    }


@C("band_length_cm underbust_cm stretch_bp:bp")
def bra_band_stretch(values: Values) -> CalcResult:
    """Band length at stated stretch against underbust measurement."""
    band = values.positive("band_length_cm")
    underbust = values.positive("underbust_cm")
    stretch = values.integer("stretch_bp")
    stretched = band * (1 + Decimal(stretch) / 10000)
    return "band_fits" if stretched >= underbust else "band_tight", {
        "stretched_cm": v.quantize(stretched, "0.1"),
        "margin_cm": v.quantize(stretched - underbust, "0.1"),
    }


@C("strap_width_mm load_n")
def bra_strap_pressure(values: Values) -> CalcResult:
    """Shoulder strap pressure from load over strap width."""
    width = values.positive("strap_width_mm")
    load = values.positive("load_n")
    pressure = load / width
    return "strap_comfortable" if pressure <= Decimal("0.5") else "strap_digs", {
        "pressure_n_per_mm": v.quantize(pressure, "0.001")
    }


@C("wire_length_cm cup_width_cm")
def underwire_fit(values: Values) -> CalcResult:
    """Underwire length against cup width for encasement."""
    wire = values.positive("wire_length_cm")
    cup = values.positive("cup_width_cm")
    return "wire_encases" if wire >= cup * Decimal("1.8") else "wire_short", {
        "length_ratio": v.quantize(wire / cup, "0.001")
    }


@C("lace_width_cm panel_width_cm repeats:i")
def lace_panel_consumption(values: Values) -> CalcResult:
    """Lace repeats across the panel width with margin stated."""
    lace = values.positive("lace_width_cm")
    panel = values.positive("panel_width_cm")
    repeats = values.positive_int("repeats")
    used = lace * repeats
    return "lace_fits" if used <= panel else "lace_overflows", {
        "used_cm": v.quantize(used, "0.1"),
        "margin_cm": v.quantize(panel - used, "0.1"),
    }


@C("elastic_length_cm waist_cm recovery_bp:bp")
def brief_elastic_tension(values: Values) -> CalcResult:
    """Waist elastic extension at recovery against waist measurement."""
    elastic = values.positive("elastic_length_cm")
    waist = values.positive("waist_cm")
    recovery = values.integer("recovery_bp")
    extended = elastic * (1 + Decimal(recovery) / 10000)
    return "elastic_holds" if extended >= waist else "elastic_slips", {
        "extended_cm": v.quantize(extended, "0.1"),
        "extension_pct": pct(waist - elastic, elastic),
    }


@C("hook_rows:i adjustment_cm")
def hook_eye_adjustment(values: Values) -> CalcResult:
    """Band adjustment range from hook rows and step size."""
    rows = values.positive_int("hook_rows")
    step = values.positive("adjustment_cm")
    total = step * (rows - 1)
    return "adjustment_wide" if total >= 4 else "adjustment_standard", {
        "range_cm": v.quantize(total, "0.1"),
        "positions": rows,
    }


@C("mould_depth_cm cup_depth_cm")
def moulded_cup_depth(values: Values) -> CalcResult:
    """Moulded cup depth against the graded cup depth."""
    mould = values.positive("mould_depth_cm")
    cup = values.positive("cup_depth_cm")
    return "mould_matches" if abs(mould - cup) <= Decimal("0.5") else "mould_off", {
        "depth_margin_cm": v.quantize(mould - cup, "0.01")
    }


PATTERN_MODEL_CALCS: tuple[Calc, ...] = C.calcs
