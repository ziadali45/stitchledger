"""Cutting, fabric-use and machine arithmetic split from production calculators."""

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
        "overtime_cost_cents": ceil(total),
        "premium_cents": ceil(premium),
        "overtime_cost_usd": v.format_money(ceil(total)),
    }


def cut_to_ship(values: Values) -> dict[str, object]:
    """Shortage between pieces cut and pieces shipped, with verdict."""
    cut = i(values, "cut_pieces")
    shipped = i(values, "shipped_pieces")
    allowed_bp = bp_frac(values, "allowed_short_bp")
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
    garments = floor(remnant / consumption)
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
    cones = ceil(per_garment * qty / positive(values, "cone_metres"))
    return {
        "thread_per_garment_m": v.quantize(per_garment),
        "total_thread_m": v.quantize(per_garment * qty),
        "cones_required": cones,
    }


def bundle_throughput(values: Values) -> dict[str, object]:
    """Bundles and pieces a line clears per shift at a given pitch."""
    pitch = positive(values, "pitch_minutes")
    bundle_size = positive_int(values, "bundle_size")
    minutes = positive(values, "shift_minutes")
    efficiency = bp_frac(values, "efficiency_bp")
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
    wastage = bp_frac(values, "wastage_bp")
    demand = marker * plies * (1 + wastage)
    garments = garments_per_marker * plies
    cost = demand * price
    return {
        "demand_m": v.quantize(demand),
        "garments": int(garments),
        "lay_cost_cents": int(v.quantize(cost, "1")),
        "cost_per_garment_cents": v.quantize(cost / garments),
    }


def liquor_volume(values: Values) -> dict[str, object]:
    """Wash liquor volume and chemical dose from garment weight.

    The liquor ratio (litres per kilogram) is the recipe constant;
    chemical follows from dose per litre, so both scale together when
    batch weight changes.
    """
    weight = positive(values, "garment_weight_kg")
    ratio = positive(values, "liquor_ratio")
    dose = d(values, "dose_g_per_litre")
    if dose < 0:
        raise unusable("out_of_range", "dose cannot be negative", field="dose_g_per_litre")
    liquor = weight * ratio
    return {
        "liquor_litres": v.quantize(liquor, "0.1"),
        "chemical_kg": v.quantize(liquor * dose / 1000, "0.001"),
        "water_m3": v.quantize(liquor / 1000, "0.0001"),
        "verdict": "planned",
    }


def wash_energy(values: Values) -> dict[str, object]:
    """Heating energy for wash liquor from ambient to process temperature.

    Uses the specific heat of water; steam and electricity prices then
    apply to the same kilowatt-hour figure.
    """
    liquor = positive(values, "liquor_litres")
    temp = i(values, "temp_c")
    ambient = i(values, "ambient_c")
    if not 0 <= ambient <= temp <= 100:
        raise unusable("out_of_range", "temperatures must satisfy 0 <= ambient <= temp <= 100")
    kwh = liquor * Decimal(temp - ambient) * Decimal("4.186") / 3600
    return {
        "heat_kwh": v.quantize(kwh, "0.01"),
        "heat_mj": v.quantize(kwh * Decimal("3.6"), "0.01"),
        "verdict": "priced",
    }


def shrinkage_compensation(values: Values) -> dict[str, object]:
    """Pattern allowance so the washed garment lands on measurement.

    Cutting long by the shrinkage share of the *washed* length, not of
    the cut length: allowance = target x s/(1-s), which is why high
    shrinkage needs disproportionately more cloth.
    """
    target = positive(values, "target_cm")
    shrinkage = bp_frac(values, "shrinkage_bp")
    if not 0 <= shrinkage < 1:
        raise unusable("out_of_range", "shrinkage_bp must be within 0..9999")
    cut = target / (1 - shrinkage)
    return {
        "cut_cm": v.quantize(cut, "0.01"),
        "allowance_cm": v.quantize(cut - target, "0.01"),
        "extra_cloth_pct": pct(cut - target, target),
        "verdict": "compensated",
    }


def wash_cycle_capacity(values: Values) -> dict[str, object]:
    """Batches and pieces a washer completes in a shift.

    Load/unload time is part of the cycle; ignoring it overstates
    capacity by exactly the handling share.
    """
    cycle = positive_int(values, "cycle_minutes")
    handling = i(values, "handling_minutes")
    shift = positive_int(values, "shift_minutes")
    load_kg = positive(values, "load_kg")
    garment_kg = positive(values, "garment_weight_kg")
    if handling < 0:
        raise unusable("out_of_range", "handling cannot be negative")
    batches = shift // (cycle + handling)
    pieces_per_batch = floor(load_kg / garment_kg)
    return {
        "batches_per_shift": batches,
        "pieces_per_batch": pieces_per_batch,
        "pieces_per_shift": batches * pieces_per_batch,
        "utilisation_pct": pct(Decimal(batches * (cycle + handling)), Decimal(shift)),
        "verdict": "planned" if batches else "cycle_exceeds_shift",
    }


def marker_loss_cost(values: Values) -> dict[str, object]:
    """Fabric cost of marker inefficiency against the achievable marker.

    Each efficiency point lost is metres bought and thrown away; the
    cost is stated per garment so marker making is priced like sewing.
    """
    consumption = positive(values, "consumption_m_per_garment")
    actual_bp = bp_frac(values, "actual_efficiency_bp")
    achievable_bp = bp_frac(values, "achievable_efficiency_bp")
    price = Decimal(positive_int(values, "fabric_cents_per_m"))
    quantity = positive_int(values, "quantity")
    if not 0 < actual_bp <= achievable_bp <= 1:
        raise unusable(
            "out_of_range", "efficiencies must satisfy 0 < actual <= achievable <= 10000"
        )
    ideal = consumption * actual_bp / achievable_bp
    waste_m = consumption - ideal
    return {
        "ideal_consumption_m": v.quantize(ideal, "0.0001"),
        "waste_m_per_garment": v.quantize(waste_m, "0.0001"),
        "waste_cost_cents": ceil(waste_m * price * quantity),
        "waste_cost_per_garment_cents": v.quantize(waste_m * price, "0.01"),
        "verdict": "efficient" if waste_m == 0 else "marker_loss",
    }


def bundle_size_tradeoff(values: Values) -> dict[str, object]:
    """Bundle size balancing handling time against WIP waiting.

    Small bundles cut waiting but multiply ticket handling; total
    minutes per piece is handling spread over the bundle plus half the
    bundle cycle time as average wait.
    """
    handling = positive(values, "handling_minutes_per_bundle")
    cycle = positive(values, "minutes_per_piece")
    bundle = positive_int(values, "bundle_size")
    handling_per_piece = handling / bundle
    wait = cycle * bundle / 2
    optimal = (2 * handling / cycle).sqrt() if cycle else Decimal(0)
    return {
        "handling_minutes_per_piece": v.quantize(handling_per_piece, "0.01"),
        "average_wait_minutes": v.quantize(wait, "0.01"),
        "total_minutes_per_piece": v.quantize(handling_per_piece + wait, "0.01"),
        "optimal_bundle_size": ceil(optimal),
        "verdict": "near_optimal" if abs(bundle - ceil(optimal)) <= 5 else "resize_bundle",
    }


def breakdown_impact(values: Values) -> dict[str, object]:
    """Pieces lost to machine breakdowns at line bottleneck rate.

    A stopped bottleneck starves every downstream operation, so lost
    pieces use bottleneck output, not the broken machine's own rate.
    """
    breakdowns = i(values, "breakdowns")
    repair_minutes = positive(values, "mean_repair_minutes")
    bottleneck_per_hour = positive(values, "bottleneck_pieces_per_hour")
    shift_minutes = positive_int(values, "shift_minutes")
    if breakdowns < 0:
        raise unusable("out_of_range", "breakdowns cannot be negative")
    downtime = Decimal(breakdowns) * repair_minutes
    lost = downtime / 60 * bottleneck_per_hour
    return {
        "downtime_minutes": v.quantize(downtime, "0.01"),
        "lost_pieces": ceil(lost),
        "availability_pct": pct(Decimal(shift_minutes) - downtime, Decimal(shift_minutes)),
        "verdict": "critical" if downtime * 10 > shift_minutes else "manageable",
    }


def learning_payback(values: Values) -> dict[str, object]:
    """Weeks for operator training to pay back through efficiency gain.

    Gain is extra pieces per week at the contribution per piece; the
    payback divides training cost by that weekly gain, refusing a
    zero-gain plan instead of dividing by nothing.
    """
    training_cents = Decimal(positive_int(values, "training_cost_cents"))
    pieces_per_week = positive_int(values, "pieces_per_week")
    gain_bp = bp_frac(values, "efficiency_gain_bp")
    contribution = Decimal(positive_int(values, "contribution_cents_per_piece"))
    if gain_bp <= 0:
        raise unusable("out_of_range", "efficiency_gain_bp must be positive")
    weekly_gain = Decimal(pieces_per_week) * gain_bp * contribution
    weeks = training_cents / weekly_gain
    return {
        "extra_pieces_per_week": ceil(Decimal(pieces_per_week) * gain_bp),
        "weekly_gain_cents": ceil(weekly_gain),
        "payback_weeks": v.quantize(weeks, "0.01"),
        "verdict": "fast_payback" if weeks <= 13 else "slow_payback",
    }


def mtbf_mttr(values: Values) -> dict[str, object]:
    """Mean time between failures and mean repair time from job totals.

    Availability is MTBF over MTBF plus MTTR; below 95 percent the
    machine, not the operators, is the line constraint.
    """
    operating_hours = positive(values, "operating_hours")
    failures = positive_int(values, "failures")
    repair_hours = d(values, "repair_hours")
    if repair_hours < 0:
        raise unusable("out_of_range", "repair hours cannot be negative")
    mtbf = operating_hours / failures
    mttr = repair_hours / failures
    availability = mtbf / (mtbf + mttr) * 100 if mtbf + mttr else Decimal(100)
    return {
        "mtbf_hours": v.quantize(mtbf, "0.01"),
        "mttr_hours": v.quantize(mttr, "0.01"),
        "availability_pct": v.quantize(availability, "0.01"),
        "verdict": "reliable" if availability >= 95 else "unreliable",
    }


def preventive_plan(values: Values) -> dict[str, object]:
    """Annual preventive jobs and cost at a stated interval.

    Shorter intervals buy fewer breakdowns; the plan prices the
    preventive side so the trade-off against breakdown cost is explicit.
    """
    machines = positive_int(values, "machines")
    interval_days = positive_int(values, "interval_days")
    cost_per_job = Decimal(positive_int(values, "cost_cents_per_job"))
    downtime_per_job = positive(values, "downtime_minutes_per_job")
    jobs_per_machine = Decimal(365) / interval_days
    total_jobs = jobs_per_machine * machines
    return {
        "jobs_per_machine_year": v.quantize(jobs_per_machine, "0.01"),
        "total_jobs_year": ceil(total_jobs),
        "annual_cost_cents": ceil(total_jobs * cost_per_job),
        "annual_downtime_hours": v.quantize(total_jobs * downtime_per_job / 60, "0.01"),
        "verdict": "planned",
    }


def energy_per_garment(values: Values) -> dict[str, object]:
    """Utility cost per garment from period consumption and output.

    Electricity, water and fuel collapse into one per-garment figure
    only through cost; consumption stays in native units alongside.
    """
    kwh = d(values, "electricity_kwh")
    rate = Decimal(positive_int(values, "rate_cents_per_kwh"))
    other_cents = Decimal(i(values, "other_utility_cents"))
    garments = positive_int(values, "garments")
    if kwh < 0 or other_cents < 0:
        raise unusable("out_of_range", "consumption and other cost cannot be negative")
    electricity_cents = kwh * rate
    total = electricity_cents + other_cents
    return {
        "electricity_cost_cents": ceil(electricity_cents),
        "total_utility_cents": ceil(total),
        "kwh_per_garment": v.quantize(kwh / garments, "0.0001"),
        "cost_per_garment_cents": v.quantize(total / garments, "0.01"),
        "verdict": "costed",
    }


def carbon_footprint(values: Values) -> dict[str, object]:
    """Scope-2 style emissions from electricity and fuel use.

    Factors are stated inputs, not hidden constants: grid intensity
    varies by country and the buyer audit will ask which was used.
    """
    kwh = d(values, "electricity_kwh")
    grid_factor = positive(values, "grid_kg_co2_per_kwh")
    diesel_litres = d(values, "diesel_litres")
    diesel_factor = positive(values, "diesel_kg_co2_per_litre")
    garments = positive_int(values, "garments")
    if kwh < 0 or diesel_litres < 0:
        raise unusable("out_of_range", "energy use cannot be negative")
    electricity_kg = kwh * grid_factor
    diesel_kg = diesel_litres * diesel_factor
    total = electricity_kg + diesel_kg
    return {
        "electricity_kg_co2": v.quantize(electricity_kg, "0.01"),
        "diesel_kg_co2": v.quantize(diesel_kg, "0.01"),
        "total_kg_co2": v.quantize(total, "0.01"),
        "kg_co2_per_garment": v.quantize(total / garments, "0.0001"),
        "verdict": "reported",
    }


def marker_length(values: Values) -> dict[str, object]:
    """Marker length from garment consumption and fabric width.

    Consumption per garment at a stated marker efficiency converts to
    marker metres for a lay of known plies; longer markers waste less
    end loss but need a longer table.
    """
    consumption = positive(values, "consumption_m_per_garment")
    garments_per_lay = positive_int(values, "garments_per_lay")
    efficiency_bp = bp_frac(values, "marker_efficiency_bp")
    end_loss_m = d(values, "end_loss_m")
    if not 0 < efficiency_bp <= 1 or end_loss_m < 0:
        raise unusable("out_of_range", "efficiency within 1..10000bp, end loss >= 0")
    net = consumption * garments_per_lay
    marker = net / efficiency_bp
    return {
        "net_fabric_m": v.quantize(net, "0.01"),
        "marker_length_m": v.quantize(marker, "0.01"),
        "total_with_end_loss_m": v.quantize(marker + end_loss_m, "0.01"),
        "end_loss_pct": pct(end_loss_m, marker + end_loss_m),
        "verdict": "planned",
    }


def bundle_ticket_count(values: Values) -> dict[str, object]:
    """Bundle tickets needed for a colour/size matrix at a bundle size.

    Tickets are per colour-size cell, so the count rounds up inside
    every cell; a single division of the order total understates it.
    """
    cells = positive_int(values, "colour_size_cells")
    pieces_per_cell = positive_int(values, "pieces_per_cell")
    bundle_size = positive_int(values, "bundle_size")
    per_cell = ceil(Decimal(pieces_per_cell) / bundle_size)
    tickets = per_cell * cells
    naive = ceil(Decimal(cells * pieces_per_cell) / bundle_size)
    return {
        "tickets_per_cell": per_cell,
        "total_tickets": tickets,
        "naive_tickets": naive,
        "extra_tickets_from_cells": tickets - naive,
        "verdict": "planned",
    }


CUTTING_CALCS: tuple[Calc, ...] = (
    C("wip-days", "wip_pieces:int daily_output", bundle_wip_days),
    C(
        "overtime-cost",
        "overtime_hours hourly_rate_cents:int multiplier:decimal=1.5 operators:int",
        overtime_cost,
    ),
    C("cut-to-ship", "cut_pieces:int shipped_pieces:int allowed_short_bp:bp=100", cut_to_ship),
    C("remnant-usable", "remnant_m consumption_m min_piece_m:decimal=0.5", remnant_usable),
    C(
        "thread-consumption",
        "seam_length_m thread_ratio quantity:int cone_metres",
        thread_consumption,
    ),
    C(
        "bundle-throughput",
        "pitch_minutes bundle_size:int shift_minutes:decimal=480 efficiency_bp:bp=10000",
        bundle_throughput,
    ),
    C(
        "cutting-waste",
        "marker_length_m fabric_width_m pattern_area_m2 garments_in_marker:int",
        cutting_waste,
    ),
    C(
        "balance-loss",
        "total_smv operators:int pitch_minutes shift_minutes:decimal=480",
        balance_loss,
    ),
    C("needle-break-rate", "breaks:int pieces:int operator_hours", needle_break_rate),
    C(
        "machine-utilisation",
        "machines:int shift_minutes:decimal=480 downtime_minutes_per_machine",
        machine_utilisation,
    ),
    C(
        "changeover-loss",
        "changeovers:int minutes_per_changeover shift_minutes:decimal=480 pitch_minutes",
        changeover_loss,
    ),
    C("sewing-speed", "seam_length_cm stitches_per_cm machine_spm handling_seconds", sewing_speed),
    C(
        "lay-fabric-cost",
        "marker_length_m plies:int garments_per_marker:int price_cents_per_m:int wastage_bp:bp=0",
        lay_fabric_cost,
    ),
    C("liquor-volume", "garment_weight_kg liquor_ratio dose_g_per_litre", liquor_volume),
    C("wash-energy", "liquor_litres temp_c:int ambient_c:int=20", wash_energy),
    C("shrinkage-compensation", "target_cm shrinkage_bp:bp", shrinkage_compensation),
    C(
        "wash-cycle-capacity",
        "cycle_minutes:int handling_minutes:int shift_minutes:int=480 load_kg garment_weight_kg",
        wash_cycle_capacity,
    ),
    C(
        "marker-loss-cost",
        "consumption_m_per_garment actual_efficiency_bp:bp achievable_efficiency_bp:bp "
        "fabric_cents_per_m:int quantity:int",
        marker_loss_cost,
    ),
    C(
        "bundle-size-tradeoff",
        "handling_minutes_per_bundle minutes_per_piece bundle_size:int",
        bundle_size_tradeoff,
    ),
    C(
        "breakdown-impact",
        "breakdowns:int mean_repair_minutes bottleneck_pieces_per_hour shift_minutes:int=480",
        breakdown_impact,
    ),
    C(
        "learning-payback",
        "training_cost_cents:int pieces_per_week:int efficiency_gain_bp:bp "
        "contribution_cents_per_piece:int",
        learning_payback,
    ),
    C("mtbf-mttr", "operating_hours failures:int repair_hours", mtbf_mttr),
    C(
        "preventive-plan",
        "machines:int interval_days:int cost_cents_per_job:int downtime_minutes_per_job",
        preventive_plan,
    ),
    C(
        "energy-per-garment",
        "electricity_kwh rate_cents_per_kwh:int other_utility_cents:int=0 garments:int",
        energy_per_garment,
    ),
    C(
        "carbon-footprint",
        "electricity_kwh grid_kg_co2_per_kwh diesel_litres:decimal=0 "
        "diesel_kg_co2_per_litre:decimal=2.68 garments:int",
        carbon_footprint,
    ),
    C(
        "marker-length",
        "consumption_m_per_garment garments_per_lay:int marker_efficiency_bp:bp "
        "end_loss_m:decimal=0.1",
        marker_length,
    ),
    C(
        "bundle-ticket-count",
        "colour_size_cells:int pieces_per_cell:int bundle_size:int",
        bundle_ticket_count,
    ),
)
