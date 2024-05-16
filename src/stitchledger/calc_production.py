"""Production arithmetic: SMV, line capacity, cutting and fabric use."""

from __future__ import annotations

from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, d, grouped, i, pct, positive, positive_int
from stitchledger.errors import unusable

C = grouped("production")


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
    efficiency = Decimal(i(values, "efficiency_bp")) / 10_000
    capacity = Decimal(operators) * minutes * efficiency / smv
    return {
        "capacity_pieces": int(capacity.to_integral_value(rounding="ROUND_FLOOR")),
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
    return {
        "operators_exact": v.quantize(exact, "0.0001"),
        "operators_required": int(exact.to_integral_value(rounding=ROUND_CEILING)),
    }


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
        "operators_assigned": int(needed.to_integral_value(rounding=ROUND_CEILING)),
        "utilisation_pct": pct(
            needed, Decimal(int(needed.to_integral_value(rounding=ROUND_CEILING)))
        ),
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
    wastage = Decimal(i(values, "wastage_bp")) / 10_000
    roll = positive(values, "roll_length_m")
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
    daily = positive(values, "daily_output")
    return {"wip_days": v.quantize(wip / daily), "wip_pieces": int(wip)}


def overtime_cost(values: Values) -> dict[str, object]:
    """Overtime premium over base pay for a line and period."""
    hours = d(values, "overtime_hours")
    rate = Decimal(i(values, "hourly_rate_cents"))
    multiplier = positive(values, "multiplier")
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
    consumption = positive(values, "consumption_m")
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
    seam_m = positive(values, "seam_length_m")
    ratio_factor = positive(values, "thread_ratio")
    qty = Decimal(i(values, "quantity"))
    per_garment = seam_m * ratio_factor
    cones = (per_garment * qty / positive(values, "cone_metres")).to_integral_value(
        rounding=ROUND_CEILING
    )
    return {
        "thread_per_garment_m": v.quantize(per_garment),
        "total_thread_m": v.quantize(per_garment * qty),
        "cones_required": int(cones),
    }


def bundle_throughput(values: Values) -> dict[str, object]:
    """Bundles and pieces a line clears per shift at a given pitch."""
    pitch = positive(values, "pitch_minutes")
    bundle_size = positive_int(values, "bundle_size")
    minutes = positive(values, "shift_minutes")
    efficiency = Decimal(i(values, "efficiency_bp")) / 10_000
    pieces = minutes / pitch * efficiency
    return {
        "pieces_per_shift": v.quantize(pieces, "0.01"),
        "bundles_per_shift": v.quantize(pieces / bundle_size, "0.01"),
        "minutes_per_bundle": v.quantize(pitch * bundle_size, "0.01"),
    }


def cutting_waste(values: Values) -> dict[str, object]:
    """Marker waste: fabric area laid versus garment pattern area."""
    marker_area = positive(values, "marker_length_m") * positive(values, "fabric_width_m")
    pattern_area = positive(values, "pattern_area_m2") * Decimal(i(values, "garments_in_marker"))
    if pattern_area > marker_area:
        raise unusable("out_of_range", "pattern area exceeds marker area")
    waste = marker_area - pattern_area
    return {
        "marker_area_m2": v.quantize(marker_area, "0.0001"),
        "pattern_area_m2": v.quantize(pattern_area, "0.0001"),
        "waste_m2": v.quantize(waste, "0.0001"),
        "waste_pct": pct(waste, marker_area),
        "efficiency_pct": pct(pattern_area, marker_area),
    }


def balance_loss(values: Values) -> dict[str, object]:
    """Output lost to line imbalance: theoretical versus bottleneck pitch."""
    total_smv = positive(values, "total_smv")
    operators = positive_int(values, "operators")
    pitch = positive(values, "pitch_minutes")
    minutes = positive(values, "shift_minutes")
    theoretical = total_smv / operators
    if pitch < theoretical:
        raise unusable("out_of_range", "pitch cannot beat the theoretical pitch")
    ideal = minutes / theoretical
    actual = minutes / pitch
    return {
        "theoretical_pitch_minutes": v.quantize(theoretical, "0.0001"),
        "ideal_pieces": v.quantize(ideal, "0.01"),
        "actual_pieces": v.quantize(actual, "0.01"),
        "lost_pieces": v.quantize(ideal - actual, "0.01"),
        "balance_efficiency_pct": pct(theoretical, pitch),
    }


def needle_break_rate(values: Values) -> dict[str, object]:
    """Needle breaks per thousand pieces and per operator hour."""
    breaks = i(values, "breaks")
    pieces = positive_int(values, "pieces")
    hours = positive(values, "operator_hours")
    return {
        "breaks_per_thousand_pieces": v.quantize(Decimal(breaks * 1000) / pieces, "0.0001"),
        "breaks_per_operator_hour": v.quantize(Decimal(breaks) / hours, "0.0001"),
        "pieces_between_breaks": v.quantize(Decimal(pieces) / breaks, "0.01") if breaks else None,
        "verdict": "investigate" if breaks * 1000 > pieces else "normal",
    }


def machine_utilisation(values: Values) -> dict[str, object]:
    """Running share of available machine-minutes after downtime."""
    machines = positive_int(values, "machines")
    shift = positive(values, "shift_minutes")
    downtime = d(values, "downtime_minutes_per_machine")
    if downtime > shift:
        raise unusable(
            "out_of_range", "downtime cannot exceed the shift", field="downtime_minutes_per_machine"
        )
    available = Decimal(machines) * shift
    lost = Decimal(machines) * downtime
    running = available - lost
    return {
        "available_machine_minutes": v.quantize(available, "0.01"),
        "running_machine_minutes": v.quantize(running, "0.01"),
        "lost_machine_minutes": v.quantize(lost, "0.01"),
        "utilisation_pct": pct(running, available),
    }


def changeover_loss(values: Values) -> dict[str, object]:
    """Pieces lost to style changeovers inside one shift.

    Each changeover stops the line for its stated minutes; at the
    balanced pitch those minutes convert directly to pieces that
    cannot be sewn, which is the number planning must recover.
    """
    changeovers = i(values, "changeovers")
    minutes_each = positive(values, "minutes_per_changeover")
    shift = positive(values, "shift_minutes")
    pitch = positive(values, "pitch_minutes")
    lost = Decimal(changeovers) * minutes_each
    if lost > shift:
        raise unusable("out_of_range", "changeover minutes exceed the shift", field="changeovers")
    return {
        "lost_minutes": v.quantize(lost, "0.01"),
        "productive_minutes": v.quantize(shift - lost, "0.01"),
        "pieces_lost": v.quantize(lost / pitch, "0.01"),
        "pieces_remaining_capacity": v.quantize((shift - lost) / pitch, "0.01"),
        "loss_pct": pct(lost, shift),
    }


def sewing_speed(values: Values) -> dict[str, object]:
    """Cycle time and hourly output for one sewn seam."""
    seam_cm = positive(values, "seam_length_cm")
    density = positive(values, "stitches_per_cm")
    spm = positive(values, "machine_spm")
    handling = d(values, "handling_seconds")
    if handling < 0:
        raise unusable(
            "out_of_range", "handling_seconds cannot be negative", field="handling_seconds"
        )
    stitches = seam_cm * density
    sewing_seconds = stitches / spm * 60
    cycle = sewing_seconds + handling
    return {
        "stitches": v.quantize(stitches, "1"),
        "sewing_seconds": v.quantize(sewing_seconds),
        "cycle_seconds": v.quantize(cycle),
        "pieces_per_hour": v.quantize(Decimal(3600) / cycle),
    }


def lay_fabric_cost(values: Values) -> dict[str, object]:
    """Fabric cost of one lay and per garment, wastage included."""
    marker = positive(values, "marker_length_m")
    plies = Decimal(positive_int(values, "plies"))
    garments_per_marker = Decimal(positive_int(values, "garments_per_marker"))
    price = Decimal(positive_int(values, "price_cents_per_m"))
    wastage = Decimal(i(values, "wastage_bp")) / 10_000
    demand = marker * plies * (1 + wastage)
    garments = garments_per_marker * plies
    cost = demand * price
    return {
        "demand_m": v.quantize(demand),
        "garments": int(garments),
        "lay_cost_cents": int(v.quantize(cost, "1")),
        "cost_per_garment_cents": v.quantize(cost / garments),
    }


PRODUCTION_CALCS: tuple[Calc, ...] = (
    C(
        "smv",
        ("observed_minutes", "rating_pct", ("allowance_pct", "decimal", "15")),
        smv_from_observed,
    ),
    C(
        "line-capacity",
        (("operators", "int"), "shift_minutes", "smv_minutes", ("efficiency_bp", "bp")),
        line_capacity,
    ),
    C("efficiency", (("produced", "int"), "smv_minutes", "attended_minutes"), efficiency),
    C(
        "operators-required",
        (("target_pieces", "int"), "smv_minutes", "shift_minutes", ("efficiency_bp", "bp")),
        operators_required,
    ),
    C("pitch-time", ("smv_minutes", ("operators", "int")), pitch_time),
    C("bottleneck", ("operation_smv", "pitch_seconds"), bottleneck),
    C("dhu", (("inspected", "int"), ("defects", "int"), ("defective_pieces", "int")), dhu),
    C(
        "fabric-required",
        (("quantity", "int"), "consumption_m", ("wastage_bp", "bp"), "roll_length_m"),
        fabric_required,
    ),
    C("marker-efficiency", ("pattern_area_m2", "marker_area_m2"), marker_efficiency),
    C(
        "lay-quantity",
        (
            ("garments_per_marker", "int"),
            ("plies", "int"),
            "marker_length_m",
            ("defect_bp", "bp", "0"),
        ),
        lay_quantity,
    ),
    C(
        "four-point",
        (("points", "int"), "length_yards", "width_inches", ("limit_points", "decimal", "40")),
        four_point,
    ),
    C(
        "shrinkage",
        ("before_length_cm", "after_length_cm", "before_width_cm", "after_width_cm"),
        shrinkage,
    ),
    C(
        "gsm-check",
        ("swatch_grams", "swatch_area_cm2", "spec_gsm", ("tolerance_bp", "bp", "500")),
        gsm_check,
    ),
    C("wip-days", (("wip_pieces", "int"), "daily_output"), bundle_wip_days),
    C(
        "overtime-cost",
        (
            "overtime_hours",
            ("hourly_rate_cents", "int"),
            ("multiplier", "decimal", "1.5"),
            ("operators", "int"),
        ),
        overtime_cost,
    ),
    C(
        "cut-to-ship",
        (("cut_pieces", "int"), ("shipped_pieces", "int"), ("allowed_short_bp", "bp", "100")),
        cut_to_ship,
    ),
    C(
        "remnant-usable",
        ("remnant_m", "consumption_m", ("min_piece_m", "decimal", "0.5")),
        remnant_usable,
    ),
    C(
        "thread-consumption",
        ("seam_length_m", "thread_ratio", ("quantity", "int"), "cone_metres"),
        thread_consumption,
    ),
    C(
        "bundle-throughput",
        (
            "pitch_minutes",
            ("bundle_size", "int"),
            ("shift_minutes", "decimal", "480"),
            ("efficiency_bp", "bp", "10000"),
        ),
        bundle_throughput,
    ),
    C(
        "cutting-waste",
        ("marker_length_m", "fabric_width_m", "pattern_area_m2", ("garments_in_marker", "int")),
        cutting_waste,
    ),
    C(
        "balance-loss",
        ("total_smv", ("operators", "int"), "pitch_minutes", ("shift_minutes", "decimal", "480")),
        balance_loss,
    ),
    C(
        "needle-break-rate",
        (("breaks", "int"), ("pieces", "int"), "operator_hours"),
        needle_break_rate,
    ),
    C(
        "machine-utilisation",
        (("machines", "int"), ("shift_minutes", "decimal", "480"), "downtime_minutes_per_machine"),
        machine_utilisation,
    ),
    C(
        "changeover-loss",
        (
            ("changeovers", "int"),
            "minutes_per_changeover",
            ("shift_minutes", "decimal", "480"),
            "pitch_minutes",
        ),
        changeover_loss,
    ),
    C(
        "sewing-speed",
        ("seam_length_cm", "stitches_per_cm", "machine_spm", "handling_seconds"),
        sewing_speed,
    ),
    C(
        "lay-fabric-cost",
        (
            "marker_length_m",
            ("plies", "int"),
            ("garments_per_marker", "int"),
            ("price_cents_per_m", "int"),
            ("wastage_bp", "bp", "0"),
        ),
        lay_fabric_cost,
    ),
)
