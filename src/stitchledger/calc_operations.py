"""Operations arithmetic: washing, incentives inputs, maintenance, energy."""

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


@C("garment_weight_kg liquor_ratio dose_g_per_litre")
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


@C("liquor_litres temp_c:i ambient_c:i=20")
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


@C("target_cm shrinkage_bp:bp")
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


@C("cycle_minutes:i handling_minutes:i shift_minutes:i=480 load_kg garment_weight_kg")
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


@C(
    "consumption_m_per_garment actual_efficiency_bp:bp achievable_efficiency_bp:bp "
    "fabric_cents_per_m:i quantity:i"
)
def marker_loss_cost(values: Values) -> dict[str, object]:
    """Fabric cost of marker inefficiency against the achievable marker.

    Each efficiency point lost is metres bought and thrown away; the
    cost is stated per garment so marker making is priced like sewing.
    """
    consumption = positive(values, "consumption_m_per_garment")
    actual_bp = bp_frac(values, "actual_efficiency_bp")
    achievable_bp = bp_frac(values, "achievable_efficiency_bp")
    price = Decimal(positive_int(values, "fabric_cents_per_m"))
    marker_loss_quantity = positive_int(values, "quantity")
    if not 0 < actual_bp <= achievable_bp <= 1:
        raise unusable(
            "out_of_range", "efficiencies must satisfy 0 < actual <= achievable <= 10000"
        )
    ideal = consumption * actual_bp / achievable_bp
    waste_m = consumption - ideal
    return {
        "ideal_consumption_m": v.quantize(ideal, "0.0001"),
        "waste_m_per_garment": v.quantize(waste_m, "0.0001"),
        "waste_cost_cents": ceil(waste_m * price * marker_loss_quantity),
        "waste_cost_per_garment_cents": v.quantize(waste_m * price, "0.01"),
        "verdict": "efficient" if waste_m == 0 else "marker_loss",
    }


@C("handling_minutes_per_bundle minutes_per_piece bundle_size:i")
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


@C("breakdowns:i mean_repair_minutes bottleneck_pieces_per_hour shift_minutes:i=480")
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


@C("training_cost_cents:i pieces_per_week:i efficiency_gain_bp:bp contribution_cents_per_piece:i")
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


@C("operating_hours failures:i repair_hours")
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


@C("machines:i interval_days:i cost_cents_per_job:i downtime_minutes_per_job")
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


@C("electricity_kwh rate_cents_per_kwh:i other_utility_cents:i=0 garments:i")
def energy_per_garment(values: Values) -> dict[str, object]:
    """Utility cost per garment from period consumption and output.

    Electricity, water and fuel collapse into one per-garment figure
    only through cost; consumption stays in native units alongside.
    """
    kwh = d(values, "electricity_kwh")
    energy_per_rate = Decimal(positive_int(values, "rate_cents_per_kwh"))
    other_cents = Decimal(i(values, "other_utility_cents"))
    energy_per_garments = positive_int(values, "garments")
    if kwh < 0 or other_cents < 0:
        raise unusable("out_of_range", "consumption and other cost cannot be negative")
    electricity_cents = kwh * energy_per_rate
    energy_per_total = electricity_cents + other_cents
    return {
        "electricity_cost_cents": ceil(electricity_cents),
        "total_utility_cents": ceil(energy_per_total),
        "kwh_per_garment": v.quantize(kwh / energy_per_garments, "0.0001"),
        "cost_per_garment_cents": v.quantize(energy_per_total / energy_per_garments, "0.01"),
        "verdict": "costed",
    }


@C("electricity_kwh grid_kg_co2_per_kwh diesel_litres=0 diesel_kg_co2_per_litre=2.68 garments:i")
def carbon_footprint(values: Values) -> dict[str, object]:
    """Scope-2 style emissions from electricity and fuel use.

    Factors are stated inputs, not hidden constants: grid intensity
    varies by country and the buyer audit will ask which was used.
    """
    kwh = d(values, "electricity_kwh")
    grid_factor = positive(values, "grid_kg_co2_per_kwh")
    diesel_litres = d(values, "diesel_litres")
    diesel_factor = positive(values, "diesel_kg_co2_per_litre")
    carbon_footprint_garments = positive_int(values, "garments")
    if kwh < 0 or diesel_litres < 0:
        raise unusable("out_of_range", "energy use cannot be negative")
    electricity_kg = kwh * grid_factor
    diesel_kg = diesel_litres * diesel_factor
    carbon_footprint_total = electricity_kg + diesel_kg
    return {
        "electricity_kg_co2": v.quantize(electricity_kg, "0.01"),
        "diesel_kg_co2": v.quantize(diesel_kg, "0.01"),
        "total_kg_co2": v.quantize(carbon_footprint_total, "0.01"),
        "kg_co2_per_garment": v.quantize(
            carbon_footprint_total / carbon_footprint_garments, "0.0001"
        ),
        "verdict": "reported",
    }


OPERATIONS_CALCS: tuple[Calc, ...] = C.calcs
