"""Production arithmetic: SMV, line capacity, cutting and fabric use."""

from __future__ import annotations

from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Param, Values, d, i, pct
from stitchledger.errors import unusable

P = Param


def _positive(values: Values, name: str) -> Decimal:
    value = d(values, name)
    if value <= 0:
        raise unusable("out_of_range", f"{name} must be positive", field=name)
    return value


def smv_from_observed(values: Values) -> dict[str, object]:
    """Standard minute value from observed time, rating and allowances."""
    observed = _positive(values, "observed_minutes")
    rating = _positive(values, "rating_pct")
    allowance = d(values, "allowance_pct")
    basic = observed * rating / 100
    smv = basic * (1 + allowance / 100)
    return {"basic_minutes": v.quantize(basic, "0.0001"), "smv_minutes": v.quantize(smv, "0.0001")}


def line_capacity(values: Values) -> dict[str, object]:
    """Pieces per shift a line can sew at a target efficiency."""
    operators = i(values, "operators")
    minutes = _positive(values, "shift_minutes")
    smv = _positive(values, "smv_minutes")
    efficiency = Decimal(i(values, "efficiency_bp")) / 10_000
    if operators <= 0:
        raise unusable("out_of_range", "operators must be positive", field="operators")
    capacity = Decimal(operators) * minutes * efficiency / smv
    return {
        "capacity_pieces": int(capacity.to_integral_value(rounding="ROUND_FLOOR")),
        "exact_pieces": v.quantize(capacity),
        "earned_minutes": v.quantize(Decimal(operators) * minutes * efficiency),
    }


def efficiency(values: Values) -> dict[str, object]:
    """Earned minutes over attended minutes, as a percentage."""
    produced = Decimal(i(values, "produced"))
    smv = _positive(values, "smv_minutes")
    attended = _positive(values, "attended_minutes")
    earned = produced * smv
    return {"earned_minutes": v.quantize(earned), "efficiency_pct": pct(earned, attended)}


def operators_required(values: Values) -> dict[str, object]:
    """Headcount to hit a daily target at planned efficiency (rounded up)."""
    target = Decimal(i(values, "target_pieces"))
    smv = _positive(values, "smv_minutes")
    minutes = _positive(values, "shift_minutes")
    efficiency = Decimal(i(values, "efficiency_bp")) / 10_000
    if efficiency <= 0:
        raise unusable("out_of_range", "efficiency_bp must be positive", field="efficiency_bp")
    exact = target * smv / (minutes * efficiency)
    return {
        "operators_exact": v.quantize(exact, "0.0001"),
        "operators_required": int(exact.to_integral_value(rounding=ROUND_CEILING)),
    }


def pitch_time(values: Values) -> dict[str, object]:
    """Seconds between finished pieces when the line is balanced."""
    smv = _positive(values, "smv_minutes")
    operators = i(values, "operators")
    if operators <= 0:
        raise unusable("out_of_range", "operators must be positive", field="operators")
    pitch = smv * 60 / operators
    return {"pitch_seconds": v.quantize(pitch), "pieces_per_hour": v.quantize(3600 / pitch)}


def bottleneck(values: Values) -> dict[str, object]:
    """Slowest operation pace versus pitch: how many operators it needs."""
    op_smv = _positive(values, "operation_smv")
    pitch = _positive(values, "pitch_seconds")
    needed = op_smv * 60 / pitch
    return {
        "operators_exact": v.quantize(needed, "0.0001"),
        "operators_assigned": int(needed.to_integral_value(rounding=ROUND_CEILING)),
        "utilisation_pct": pct(
            needed, Decimal(int(needed.to_integral_value(rounding=ROUND_CEILING)))
        ),
    }


def dhu(values: Values) -> dict[str, object]:
    """Defects per hundred units and the right-first-time rate."""
    inspected = Decimal(i(values, "inspected"))
    defects = Decimal(i(values, "defects"))
    defective = Decimal(i(values, "defective_pieces"))
    if inspected <= 0:
        raise unusable("out_of_range", "inspected must be positive", field="inspected")
    return {
        "dhu": v.quantize(defects * 100 / inspected),
        "defective_pct": pct(defective, inspected),
        "right_first_time_pct": v.quantize(100 - defective * 100 / inspected),
    }


def fabric_required(values: Values) -> dict[str, object]:
    """Metres to order: consumption per garment plus wastage, whole rolls."""
    qty = Decimal(i(values, "quantity"))
    consumption = _positive(values, "consumption_m")
    wastage = Decimal(i(values, "wastage_bp")) / 10_000
    roll = _positive(values, "roll_length_m")
    net = qty * consumption
    gross = net * (1 + wastage)
    rolls = (gross / roll).to_integral_value(rounding=ROUND_CEILING)
    return {
        "net_metres": v.quantize(net),
        "gross_metres": v.quantize(gross),
        "rolls_required": int(rolls),
        "leftover_metres": v.quantize(rolls * roll - gross),
    }


def marker_efficiency(values: Values) -> dict[str, object]:
    """Pattern area over marker area; waste is the complement."""
    pattern = _positive(values, "pattern_area_m2")
    marker = _positive(values, "marker_area_m2")
    if pattern > marker:
        raise unusable("out_of_range", "pattern area cannot exceed marker area")
    eff = pct(pattern, marker)
    return {"efficiency_pct": eff, "waste_pct": v.quantize(Decimal(100) - eff)}


def lay_quantity(values: Values) -> dict[str, object]:
    """Pieces from a lay: garments per marker times plies, less defects."""
    per_marker = i(values, "garments_per_marker")
    plies = i(values, "plies")
    defect_bp = Decimal(i(values, "defect_bp")) / 10_000
    gross = per_marker * plies
    good = Decimal(gross) * (1 - defect_bp)
    return {
        "gross_pieces": gross,
        "good_pieces": int(good.to_integral_value(rounding="ROUND_FLOOR")),
        "fabric_metres": v.quantize(d(values, "marker_length_m") * plies),
    }


def four_point(values: Values) -> dict[str, object]:
    """Four-point inspection score per 100 square yards of fabric."""
    points = Decimal(i(values, "points"))
    length_yd = _positive(values, "length_yards")
    width_in = _positive(values, "width_inches")
    score = points * 3600 / (length_yd * width_in)
    limit = d(values, "limit_points")
    return {
        "points_per_100_sq_yd": v.quantize(score),
        "verdict": "accept" if score <= limit else "reject",
        "limit_points": limit,
    }


def shrinkage(values: Values) -> dict[str, object]:
    """Dimensional change after washing, signed percent per direction."""
    before_l = _positive(values, "before_length_cm")
    after_l = d(values, "after_length_cm")
    before_w = _positive(values, "before_width_cm")
    after_w = d(values, "after_width_cm")
    return {
        "length_change_pct": v.quantize((after_l - before_l) * 100 / before_l),
        "width_change_pct": v.quantize((after_w - before_w) * 100 / before_w),
    }


def gsm_check(values: Values) -> dict[str, object]:
    """Fabric weight from a cut swatch, against its specification band."""
    grams = _positive(values, "swatch_grams")
    area_cm2 = _positive(values, "swatch_area_cm2")
    spec = _positive(values, "spec_gsm")
    tolerance = Decimal(i(values, "tolerance_bp")) / 10_000
    gsm = grams * 10_000 / area_cm2
    low, high = spec * (1 - tolerance), spec * (1 + tolerance)
    return {
        "gsm": v.quantize(gsm),
        "low_gsm": v.quantize(low),
        "high_gsm": v.quantize(high),
        "verdict": "within" if low <= gsm <= high else "outside",
    }


def bundle_wip_days(values: Values) -> dict[str, object]:
    """Days of work in progress sitting between cutting and packing."""
    wip = Decimal(i(values, "wip_pieces"))
    daily = _positive(values, "daily_output")
    return {"wip_days": v.quantize(wip / daily), "wip_pieces": int(wip)}


def overtime_cost(values: Values) -> dict[str, object]:
    """Overtime premium over base pay for a line and period."""
    hours = d(values, "overtime_hours")
    rate = Decimal(i(values, "hourly_rate_cents"))
    multiplier = _positive(values, "multiplier")
    operators = Decimal(i(values, "operators"))
    total = hours * rate * multiplier * operators
    premium = hours * rate * (multiplier - 1) * operators
    return {
        "overtime_cost_cents": int(total.to_integral_value(rounding=ROUND_CEILING)),
        "premium_cents": int(premium.to_integral_value(rounding=ROUND_CEILING)),
        "overtime_cost_usd": v.format_money(int(total.to_integral_value(rounding=ROUND_CEILING))),
    }


def cut_to_ship(values: Values) -> dict[str, object]:
    """Shortage between pieces cut and pieces shipped, with verdict."""
    cut = i(values, "cut_pieces")
    shipped = i(values, "shipped_pieces")
    allowed_bp = Decimal(i(values, "allowed_short_bp")) / 10_000
    short = cut - shipped
    short_pct = pct(Decimal(short), Decimal(cut)) if cut else Decimal(0)
    return {
        "short_pieces": short,
        "short_pct": short_pct,
        "verdict": "within_allowance"
        if Decimal(short) <= Decimal(cut) * allowed_bp
        else "excess_shortage",
    }


def remnant_usable(values: Values) -> dict[str, object]:
    """Whether a fabric remnant can still cut whole garments."""
    remnant = d(values, "remnant_m")
    consumption = _positive(values, "consumption_m")
    min_piece = d(values, "min_piece_m")
    garments = int((remnant / consumption).to_integral_value(rounding="ROUND_FLOOR"))
    leftover = remnant - garments * consumption
    return {
        "garments": garments,
        "leftover_m": v.quantize(leftover),
        "leftover_usable": leftover >= min_piece,
    }


def thread_consumption(values: Values) -> dict[str, object]:
    """Thread metres per garment from seam length and stitch density."""
    seam_m = _positive(values, "seam_length_m")
    ratio_factor = _positive(values, "thread_ratio")
    qty = Decimal(i(values, "quantity"))
    per_garment = seam_m * ratio_factor
    cones = (per_garment * qty / _positive(values, "cone_metres")).to_integral_value(
        rounding=ROUND_CEILING
    )
    return {
        "thread_per_garment_m": v.quantize(per_garment),
        "total_thread_m": v.quantize(per_garment * qty),
        "cones_required": int(cones),
    }


PRODUCTION_CALCS: tuple[Calc, ...] = (
    Calc(
        "smv",
        "production",
        (P("observed_minutes"), P("rating_pct"), P("allowance_pct", default="15")),
        smv_from_observed,
        "SMV from observed time and rating",
    ),
    Calc(
        "line-capacity",
        "production",
        (P("operators", "int"), P("shift_minutes"), P("smv_minutes"), P("efficiency_bp", "bp")),
        line_capacity,
        "pieces per shift at target efficiency",
    ),
    Calc(
        "efficiency",
        "production",
        (P("produced", "int"), P("smv_minutes"), P("attended_minutes")),
        efficiency,
        "earned over attended minutes",
    ),
    Calc(
        "operators-required",
        "production",
        (P("target_pieces", "int"), P("smv_minutes"), P("shift_minutes"), P("efficiency_bp", "bp")),
        operators_required,
        "headcount for a daily target",
    ),
    Calc(
        "pitch-time",
        "production",
        (P("smv_minutes"), P("operators", "int")),
        pitch_time,
        "seconds between finished pieces",
    ),
    Calc(
        "bottleneck",
        "production",
        (P("operation_smv"), P("pitch_seconds")),
        bottleneck,
        "operators a slow operation needs",
    ),
    Calc(
        "dhu",
        "production",
        (P("inspected", "int"), P("defects", "int"), P("defective_pieces", "int")),
        dhu,
        "defects per hundred units",
    ),
    Calc(
        "fabric-required",
        "production",
        (P("quantity", "int"), P("consumption_m"), P("wastage_bp", "bp"), P("roll_length_m")),
        fabric_required,
        "metres and rolls to order",
    ),
    Calc(
        "marker-efficiency",
        "production",
        (P("pattern_area_m2"), P("marker_area_m2")),
        marker_efficiency,
        "pattern over marker area",
    ),
    Calc(
        "lay-quantity",
        "production",
        (
            P("garments_per_marker", "int"),
            P("plies", "int"),
            P("marker_length_m"),
            P("defect_bp", "bp", default="0"),
        ),
        lay_quantity,
        "pieces and fabric from a lay",
    ),
    Calc(
        "four-point",
        "production",
        (P("points", "int"), P("length_yards"), P("width_inches"), P("limit_points", default="40")),
        four_point,
        "four-point fabric inspection score",
    ),
    Calc(
        "shrinkage",
        "production",
        (P("before_length_cm"), P("after_length_cm"), P("before_width_cm"), P("after_width_cm")),
        shrinkage,
        "wash dimensional change percent",
    ),
    Calc(
        "gsm-check",
        "production",
        (
            P("swatch_grams"),
            P("swatch_area_cm2"),
            P("spec_gsm"),
            P("tolerance_bp", "bp", default="500"),
        ),
        gsm_check,
        "fabric GSM against specification",
    ),
    Calc(
        "wip-days",
        "production",
        (P("wip_pieces", "int"), P("daily_output")),
        bundle_wip_days,
        "days of work in progress",
    ),
    Calc(
        "overtime-cost",
        "production",
        (
            P("overtime_hours"),
            P("hourly_rate_cents", "int"),
            P("multiplier", default="1.5"),
            P("operators", "int"),
        ),
        overtime_cost,
        "overtime pay and premium",
    ),
    Calc(
        "cut-to-ship",
        "production",
        (
            P("cut_pieces", "int"),
            P("shipped_pieces", "int"),
            P("allowed_short_bp", "bp", default="100"),
        ),
        cut_to_ship,
        "cut versus shipped shortage",
    ),
    Calc(
        "remnant-usable",
        "production",
        (P("remnant_m"), P("consumption_m"), P("min_piece_m", default="0.5")),
        remnant_usable,
        "garments left in a remnant",
    ),
    Calc(
        "thread-consumption",
        "production",
        (P("seam_length_m"), P("thread_ratio"), P("quantity", "int"), P("cone_metres")),
        thread_consumption,
        "thread metres and cones",
    ),
)
