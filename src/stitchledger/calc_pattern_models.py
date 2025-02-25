"""Pattern-room arithmetic: darts, pleats, gathers and wearing ease.

The pattern is where fabric consumption is decided before a marker
exists. These calculators price the shaping choices a pattern maker
states on the tech pack: how much intake each dart carries, what a
pleat fold costs in cloth, how much extra width gathering consumes,
and whether wearing ease sits inside the block's stated band.
"""

from __future__ import annotations

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped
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


PATTERN_MODEL_CALCS: tuple[Calc, ...] = C.calcs
