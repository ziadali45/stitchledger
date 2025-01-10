"""Production arithmetic: SMV, line capacity, cutting and fabric use."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_cutting import CUTTING_CALCS
from stitchledger.calc_material_models import MATERIAL_MODEL_CALCS
from stitchledger.calc_operations_models import OPERATIONS_MODEL_CALCS
from stitchledger.calc_people import PEOPLE_CALCS
from stitchledger.calc_people_models import PEOPLE_MODEL_CALCS
from stitchledger.calc_reliability import RELIABILITY_CALCS
from stitchledger.calc_sustainability_models import SUSTAINABILITY_MODEL_CALCS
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
from stitchledger.render import verdict_payload

C = grouped("production")


@C("observed_minutes rating_pct allowance_pct=15", name="smv")
def smv_from_observed(values: Values) -> dict[str, object]:
    """Standard minute value from observed time, rating and allowances."""
    observed = positive(values, "observed_minutes")
    rating = positive(values, "rating_pct")
    allowance = d(values, "allowance_pct")
    basic = observed * rating / 100
    smv = basic * (1 + allowance / 100)
    return {"basic_minutes": v.quantize(basic, "0.0001"), "smv_minutes": v.quantize(smv, "0.0001")}


@C("operators:i shift_minutes smv_minutes efficiency_bp:bp")
def line_capacity(values: Values) -> dict[str, object]:
    """Pieces per shift a line can sew at a target efficiency."""
    line_capacity_operators = positive_int(values, "operators")
    minutes = positive(values, "shift_minutes")
    smv = positive(values, "smv_minutes")
    efficiency = bp_frac(values, "efficiency_bp")
    line_capacity_value = Decimal(line_capacity_operators) * minutes * efficiency / smv
    return {
        "capacity_pieces": floor(line_capacity_value),
        "exact_pieces": v.quantize(line_capacity_value),
        "earned_minutes": v.quantize(Decimal(line_capacity_operators) * minutes * efficiency),
    }


@C("produced:i smv_minutes attended_minutes")
def efficiency(values: Values) -> dict[str, object]:
    """Earned minutes over attended minutes, as a percentage."""
    produced = Decimal(i(values, "produced"))
    smv = positive(values, "smv_minutes")
    attended = positive(values, "attended_minutes")
    earned = produced * smv
    return {"earned_minutes": v.quantize(earned), "efficiency_pct": pct(earned, attended)}


@C("target_pieces:i smv_minutes shift_minutes efficiency_bp:bp")
def operators_required(values: Values) -> dict[str, object]:
    """Headcount to hit a daily target at planned efficiency (rounded up)."""
    target = Decimal(i(values, "target_pieces"))
    smv = positive(values, "smv_minutes")
    minutes = positive(values, "shift_minutes")
    efficiency = Decimal(positive_int(values, "efficiency_bp")) / 10_000
    exact = target * smv / (minutes * efficiency)
    return {"operators_exact": v.quantize(exact, "0.0001"), "operators_required": ceil(exact)}


@C("smv_minutes operators:i")
def pitch_time(values: Values) -> dict[str, object]:
    """Seconds between finished pieces when the line is balanced."""
    smv = positive(values, "smv_minutes")
    pitch_time_operators = positive_int(values, "operators")
    pitch = smv * 60 / pitch_time_operators
    return {"pitch_seconds": v.quantize(pitch), "pieces_per_hour": v.quantize(3600 / pitch)}


@C("operation_smv pitch_seconds")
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


@C("inspected:i defects:i defective_pieces:i")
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


@C("quantity:i consumption_m wastage_bp:bp roll_length_m")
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


@C("pattern_area_m2 marker_area_m2")
def marker_efficiency(values: Values) -> dict[str, object]:
    """Pattern area over marker area; waste is the complement."""
    pattern = positive(values, "pattern_area_m2")
    marker = positive(values, "marker_area_m2")
    if pattern > marker:
        raise unusable("out_of_range", "pattern area cannot exceed marker area")
    eff = pct(pattern, marker)
    return {"efficiency_pct": eff, "waste_pct": v.quantize(Decimal(100) - eff)}


@C("garments_per_marker:i plies:i marker_length_m defect_bp:bp=0")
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


@C("points:i length_yards width_inches limit_points=40")
def four_point(values: Values) -> dict[str, object]:
    """Four-point inspection score per 100 square yards of fabric."""
    points = Decimal(i(values, "points"))
    length_yd = positive(values, "length_yards")
    width_in = positive(values, "width_inches")
    four_point_score = points * 3600 / (length_yd * width_in)
    four_point_limit = d(values, "limit_points")
    return verdict_payload(
        "accept" if four_point_score <= four_point_limit else "reject",
        points_per_100_sq_yd=v.quantize(four_point_score),
        limit_points=four_point_limit,
    )


@C("before_length_cm after_length_cm before_width_cm after_width_cm")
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


@C("swatch_grams swatch_area_cm2 spec_gsm tolerance_bp:bp=500")
def gsm_check(values: Values) -> dict[str, object]:
    """Fabric weight from a cut swatch, against its specification band."""
    grams = positive(values, "swatch_grams")
    area_cm2 = positive(values, "swatch_area_cm2")
    spec = positive(values, "spec_gsm")
    tolerance = bp_frac(values, "tolerance_bp")
    gsm = grams * 10_000 / area_cm2
    low, high = spec * (1 - tolerance), spec * (1 + tolerance)
    return verdict_payload(
        "within" if low <= gsm <= high else "outside",
        gsm=v.quantize(gsm),
        low_gsm=v.quantize(low),
        high_gsm=v.quantize(high),
    )


@C("pieces:i threshold_pieces:i base_rate_cents:i premium_rate_cents:i")
def incentive_tier(values: Values) -> dict[str, object]:
    """Tiered piece rate: base rate to threshold, premium rate above.

    The premium applies only to pieces above the threshold count, so
    crossing the tier never reprices work already done.
    """
    incentive_tier_pieces = positive_int(values, "pieces")
    threshold = i(values, "threshold_pieces")
    base = Decimal(positive_int(values, "base_rate_cents"))
    premium = Decimal(positive_int(values, "premium_rate_cents"))
    if threshold < 0:
        raise unusable("out_of_range", "threshold cannot be negative")
    base_pieces = min(incentive_tier_pieces, threshold)
    premium_pieces = incentive_tier_pieces - base_pieces
    incentive_tier_total = base * base_pieces + premium * premium_pieces
    return verdict_payload(
        "premium_reached" if premium_pieces else "base_only",
        base_pieces=base_pieces,
        premium_pieces=premium_pieces,
        total_cents=ceil(incentive_tier_total),
        average_rate_cents=v.quantize(incentive_tier_total / incentive_tier_pieces, "0.01"),
    )


@C("pool_cents:i weight_a:i weight_b:i weight_c:i")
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
    return verdict_payload(
        "split",
        shares_cents=shares,
        allocated_cents=sum(shares),
        remainder_cents=pool - sum(shares),
    )


@C("produced:i defects:i dhu_limit")
def dhu_gate(values: Values) -> dict[str, object]:
    """Defects per hundred units against an incentive quality gate.

    The gate is binary by design: above the DHU limit the bonus is
    withheld entirely, which is what makes operators stop the line
    for quality instead of sewing through defects.
    """
    produced = positive_int(values, "produced")
    defects = i(values, "defects")
    dhu_gate_limit = d(values, "dhu_limit")
    if defects < 0 or dhu_gate_limit < 0:
        raise unusable("out_of_range", "defects and limit cannot be negative")
    dhu = Decimal(defects) * 100 / produced
    return verdict_payload(
        "gate_passed" if dhu <= dhu_gate_limit else "gate_failed",
        dhu=v.quantize(dhu, "0.01"),
        defect_rate_pct=pct(Decimal(defects), Decimal(produced)),
        headroom_defects=int(dhu_gate_limit * produced / 100) - defects,
    )


@C("line_produced:i own_efficiency_bp:i total_efficiency_bp:i")
def operator_share(values: Values) -> dict[str, object]:
    """One operator's efficiency-weighted share of line output.

    Weighting by demonstrated efficiency rewards faster operators
    without needing piece counts per operator, which most lines do
    not capture.
    """
    produced = positive_int(values, "line_produced")
    own = i(values, "own_efficiency_bp")
    operator_share_total = positive_int(values, "total_efficiency_bp")
    if own < 0 or own > operator_share_total:
        raise unusable("out_of_range", "own efficiency must be within total efficiency")
    operator_share_value = produced * own // operator_share_total
    return verdict_payload(
        "shared",
        share_pieces=operator_share_value,
        share_pct=pct(Decimal(own), Decimal(operator_share_total)),
        unallocated_pieces=produced - operator_share_value,
    )


PRODUCTION_CALCS: tuple[Calc, ...] = (
    C.calcs
    + CUTTING_CALCS
    + MATERIAL_MODEL_CALCS
    + PEOPLE_CALCS
    + PEOPLE_MODEL_CALCS
    + RELIABILITY_CALCS
    + OPERATIONS_MODEL_CALCS
    + SUSTAINABILITY_MODEL_CALCS
)
