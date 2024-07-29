"""Production arithmetic: SMV, line capacity, cutting and fabric use."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    ceil,
    d,
    floor,
    grouped,
    i,
    pct,
    positive,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("production")

from stitchledger.calc_cutting import CUTTING_CALCS  # noqa: E402


def smv_from_observed(values: Values) -> dict[str, object]:
    """Standard minute value from observed time, rating and allowances."""
    observed = positive(values, "observed_minutes")
    rating = positive(values, "rating_pct")
    allowance = d(values, "allowance_pct")
    basic = observed * rating / 100
    smv = basic * (1 + allowance / 100)
    return {"basic_minutes": v.quantize(basic, "0.0001"), "smv_minutes": v.quantize(smv, "0.0001")}


def line_capacity(values: Values) -> dict[str, object]:
    """Pieces per shift a line can sew at a target efficiency."""
    operators = positive_int(values, "operators")
    minutes = positive(values, "shift_minutes")
    smv = positive(values, "smv_minutes")
    efficiency = bp_frac(values, "efficiency_bp")
    capacity = Decimal(operators) * minutes * efficiency / smv
    return {
        "capacity_pieces": floor(capacity),
        "exact_pieces": v.quantize(capacity),
        "earned_minutes": v.quantize(Decimal(operators) * minutes * efficiency),
    }


def efficiency(values: Values) -> dict[str, object]:
    """Earned minutes over attended minutes, as a percentage."""
    produced = Decimal(i(values, "produced"))
    smv = positive(values, "smv_minutes")
    attended = positive(values, "attended_minutes")
    earned = produced * smv
    return {"earned_minutes": v.quantize(earned), "efficiency_pct": pct(earned, attended)}


def operators_required(values: Values) -> dict[str, object]:
    """Headcount to hit a daily target at planned efficiency (rounded up)."""
    target = Decimal(i(values, "target_pieces"))
    smv = positive(values, "smv_minutes")
    minutes = positive(values, "shift_minutes")
    efficiency = Decimal(positive_int(values, "efficiency_bp")) / 10_000
    exact = target * smv / (minutes * efficiency)
    return {"operators_exact": v.quantize(exact, "0.0001"), "operators_required": ceil(exact)}


def pitch_time(values: Values) -> dict[str, object]:
    """Seconds between finished pieces when the line is balanced."""
    smv = positive(values, "smv_minutes")
    operators = positive_int(values, "operators")
    pitch = smv * 60 / operators
    return {"pitch_seconds": v.quantize(pitch), "pieces_per_hour": v.quantize(3600 / pitch)}


def bottleneck(values: Values) -> dict[str, object]:
    """Slowest operation pace versus pitch: how many operators it needs."""
    op_smv = positive(values, "operation_smv")
    pitch = positive(values, "pitch_seconds")
    needed = op_smv * 60 / pitch
    return {
        "operators_exact": v.quantize(needed, "0.0001"),
        "operators_assigned": ceil(needed),
        "utilisation_pct": pct(needed, Decimal(ceil(needed))),
    }


def dhu(values: Values) -> dict[str, object]:
    """Defects per hundred units and the right-first-time rate."""
    inspected = Decimal(positive_int(values, "inspected"))
    defects = Decimal(i(values, "defects"))
    defective = Decimal(i(values, "defective_pieces"))
    return {
        "dhu": v.quantize(defects * 100 / inspected),
        "defective_pct": pct(defective, inspected),
        "right_first_time_pct": v.quantize(100 - defective * 100 / inspected),
    }


def fabric_required(values: Values) -> dict[str, object]:
    """Metres to order: consumption per garment plus wastage, whole rolls."""
    qty = Decimal(i(values, "quantity"))
    consumption = positive(values, "consumption_m")
    wastage = bp_frac(values, "wastage_bp")
    roll = positive(values, "roll_length_m")
    net = qty * consumption
    gross = net * (1 + wastage)
    rolls = ceil(gross / roll)
    return {
        "net_metres": v.quantize(net),
        "gross_metres": v.quantize(gross),
        "rolls_required": int(rolls),
        "leftover_metres": v.quantize(rolls * roll - gross),
    }


def marker_efficiency(values: Values) -> dict[str, object]:
    """Pattern area over marker area; waste is the complement."""
    pattern = positive(values, "pattern_area_m2")
    marker = positive(values, "marker_area_m2")
    if pattern > marker:
        raise unusable("out_of_range", "pattern area cannot exceed marker area")
    eff = pct(pattern, marker)
    return {"efficiency_pct": eff, "waste_pct": v.quantize(Decimal(100) - eff)}


def lay_quantity(values: Values) -> dict[str, object]:
    """Pieces from a lay: garments per marker times plies, less defects."""
    per_marker = i(values, "garments_per_marker")
    plies = i(values, "plies")
    defect_bp = bp_frac(values, "defect_bp")
    gross = per_marker * plies
    good = Decimal(gross) * (1 - defect_bp)
    return {
        "gross_pieces": gross,
        "good_pieces": floor(good),
        "fabric_metres": v.quantize(d(values, "marker_length_m") * plies),
    }


def four_point(values: Values) -> dict[str, object]:
    """Four-point inspection score per 100 square yards of fabric."""
    points = Decimal(i(values, "points"))
    length_yd = positive(values, "length_yards")
    width_in = positive(values, "width_inches")
    score = points * 3600 / (length_yd * width_in)
    limit = d(values, "limit_points")
    return {
        "points_per_100_sq_yd": v.quantize(score),
        "verdict": "accept" if score <= limit else "reject",
        "limit_points": limit,
    }


def shrinkage(values: Values) -> dict[str, object]:
    """Dimensional change after washing, signed percent per direction."""
    before_l = positive(values, "before_length_cm")
    after_l = d(values, "after_length_cm")
    before_w = positive(values, "before_width_cm")
    after_w = d(values, "after_width_cm")
    return {
        "length_change_pct": v.quantize((after_l - before_l) * 100 / before_l),
        "width_change_pct": v.quantize((after_w - before_w) * 100 / before_w),
    }


def gsm_check(values: Values) -> dict[str, object]:
    """Fabric weight from a cut swatch, against its specification band."""
    grams = positive(values, "swatch_grams")
    area_cm2 = positive(values, "swatch_area_cm2")
    spec = positive(values, "spec_gsm")
    tolerance = bp_frac(values, "tolerance_bp")
    gsm = grams * 10_000 / area_cm2
    low, high = spec * (1 - tolerance), spec * (1 + tolerance)
    return {
        "gsm": v.quantize(gsm),
        "low_gsm": v.quantize(low),
        "high_gsm": v.quantize(high),
        "verdict": "within" if low <= gsm <= high else "outside",
    }


def incentive_tier(values: Values) -> dict[str, object]:
    """Tiered piece rate: base rate to threshold, premium rate above.

    The premium applies only to pieces above the threshold count, so
    crossing the tier never reprices work already done.
    """
    pieces = positive_int(values, "pieces")
    threshold = i(values, "threshold_pieces")
    base = Decimal(positive_int(values, "base_rate_cents"))
    premium = Decimal(positive_int(values, "premium_rate_cents"))
    if threshold < 0:
        raise unusable("out_of_range", "threshold cannot be negative")
    base_pieces = min(pieces, threshold)
    premium_pieces = pieces - base_pieces
    total = base * base_pieces + premium * premium_pieces
    return {
        "base_pieces": base_pieces,
        "premium_pieces": premium_pieces,
        "total_cents": ceil(total),
        "average_rate_cents": v.quantize(total / pieces, "0.01"),
        "verdict": "premium_reached" if premium_pieces else "base_only",
    }


def bonus_pool_split(values: Values) -> dict[str, object]:
    """Split a line bonus pool by efficiency-weighted operator share.

    Shares floor to whole cents and the remainder stays unallocated,
    stated explicitly so the pool always reconciles.
    """
    pool = positive_int(values, "pool_cents")
    weights = [i(values, name) for name in ("weight_a", "weight_b", "weight_c")]
    if min(weights) < 0 or sum(weights) == 0:
        raise unusable("out_of_range", "weights cannot be negative or all zero")
    total_weight = sum(weights)
    shares = [pool * weight // total_weight for weight in weights]
    return {
        "shares_cents": shares,
        "allocated_cents": sum(shares),
        "remainder_cents": pool - sum(shares),
        "verdict": "split",
    }


def dhu_gate(values: Values) -> dict[str, object]:
    """Defects per hundred units against an incentive quality gate.

    The gate is binary by design: above the DHU limit the bonus is
    withheld entirely, which is what makes operators stop the line
    for quality instead of sewing through defects.
    """
    produced = positive_int(values, "produced")
    defects = i(values, "defects")
    limit = d(values, "dhu_limit")
    if defects < 0 or limit < 0:
        raise unusable("out_of_range", "defects and limit cannot be negative")
    dhu = Decimal(defects) * 100 / produced
    return {
        "dhu": v.quantize(dhu, "0.01"),
        "defect_rate_pct": pct(Decimal(defects), Decimal(produced)),
        "headroom_defects": int(limit * produced / 100) - defects,
        "verdict": "gate_passed" if dhu <= limit else "gate_failed",
    }


def operator_share(values: Values) -> dict[str, object]:
    """One operator's efficiency-weighted share of line output.

    Weighting by demonstrated efficiency rewards faster operators
    without needing piece counts per operator, which most lines do
    not capture.
    """
    produced = positive_int(values, "line_produced")
    own = i(values, "own_efficiency_bp")
    total = positive_int(values, "total_efficiency_bp")
    if own < 0 or own > total:
        raise unusable("out_of_range", "own efficiency must be within total efficiency")
    share = produced * own // total
    return {
        "share_pieces": share,
        "share_pct": pct(Decimal(own), Decimal(total)),
        "unallocated_pieces": produced - share,
        "verdict": "shared",
    }


PRODUCTION_CALCS: tuple[Calc, ...] = (
    C("smv", "observed_minutes rating_pct allowance_pct:decimal=15", smv_from_observed),
    C("line-capacity", "operators:int shift_minutes smv_minutes efficiency_bp:bp", line_capacity),
    C("efficiency", "produced:int smv_minutes attended_minutes", efficiency),
    C(
        "operators-required",
        "target_pieces:int smv_minutes shift_minutes efficiency_bp:bp",
        operators_required,
    ),
    C("pitch-time", "smv_minutes operators:int", pitch_time),
    C("bottleneck", "operation_smv pitch_seconds", bottleneck),
    C("dhu", "inspected:int defects:int defective_pieces:int", dhu),
    C("fabric-required", "quantity:int consumption_m wastage_bp:bp roll_length_m", fabric_required),
    C("marker-efficiency", "pattern_area_m2 marker_area_m2", marker_efficiency),
    C(
        "lay-quantity",
        "garments_per_marker:int plies:int marker_length_m defect_bp:bp=0",
        lay_quantity,
    ),
    C("four-point", "points:int length_yards width_inches limit_points:decimal=40", four_point),
    C("shrinkage", "before_length_cm after_length_cm before_width_cm after_width_cm", shrinkage),
    C("gsm-check", "swatch_grams swatch_area_cm2 spec_gsm tolerance_bp:bp=500", gsm_check),
    C(
        "incentive-tier",
        "pieces:int threshold_pieces:int base_rate_cents:int premium_rate_cents:int",
        incentive_tier,
    ),
    C(
        "bonus-pool-split",
        "pool_cents:int weight_a:int weight_b:int weight_c:int",
        bonus_pool_split,
    ),
    C("dhu-gate", "produced:int defects:int dhu_limit", dhu_gate),
    C(
        "operator-share",
        "line_produced:int own_efficiency_bp:int total_efficiency_bp:int",
        operator_share,
    ),
    *CUTTING_CALCS,
)
