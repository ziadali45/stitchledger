"""Planning loading: line loading, backlog pace and shipment windows.

The second planning-depth family: how much work a line, a week or a
consolidation window can actually carry, and what slips when the
stated capacity is spent. Calculators register under the planning
group in declaration order after the chain and milestone family in
:mod:`stitchledger.calc_planning_depth`.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, ceil, paired_lengths, pct
from stitchledger.engine import planning as C
from stitchledger.errors import out_of_range


@C("order_minutes:t changeover_minutes setups:i available_minutes")
def changeover_aware_loading(values: Values) -> CalcResult:
    """Line loading including the changeovers the order mix forces.

    Booked sewing minutes alone flatter a many-style week; each
    setup consumes stated changeover minutes before a piece sews,
    at most one setup per order.
    """
    orders = values.positive_list("order_minutes")
    changeover = values.decimal("changeover_minutes")
    setups = values.nonnegative_int("setups")
    available = values.positive("available_minutes")
    if setups > len(orders):
        raise out_of_range("setups cannot exceed the order count", field="setups")
    production = sum(orders, Decimal(0))
    changeover_total = changeover * setups
    load = production + changeover_total
    load_pct = pct(load, available)
    if load > available:
        verdict = "changeover_overloaded"
    elif load_pct > 90:
        verdict = "changeover_tight"
    else:
        verdict = "changeover_covered"
    return verdict, {
        "orders": len(orders),
        "production_minutes": v.quantize(production),
        "changeover_minutes_total": v.quantize(changeover_total),
        "load_minutes": v.quantize(load),
        "load_pct": load_pct,
        "spare_minutes": v.quantize(available - load),
    }


@C("station_rates:t demand_pieces:i days:i")
def bottleneck_drum_pace(values: Values) -> CalcResult:
    """Drum pace from the slowest station against dated demand.

    The line ships at its bottleneck rate however fast the other
    stations run; the drum station is named so relief goes to the
    constraint, not the average.
    """
    rates = values.positive_list("station_rates")
    demand = values.positive_int("demand_pieces")
    days = values.positive_int("days")
    drum = min(rates)
    output = drum * days
    shortfall = max(Decimal(demand) - output, Decimal(0))
    return "drum_short" if shortfall else "drum_covered", {
        "stations": len(rates),
        "drum_station": rates.index(drum) + 1,
        "drum_rate_per_day": v.quantize(drum),
        "output_pieces": v.quantize(output),
        "required_rate_per_day": v.quantize(Decimal(demand) / days),
        "shortfall_pieces": v.quantize(shortfall),
    }


@C("backlog_pieces:i daily_output:i available_days:i overtime_pieces_per_hour")
def overtime_backlog_clearance(values: Values) -> CalcResult:
    """Overtime hours needed to clear a backlog inside the window.

    Normal output covers what it covers; the remaining gap is
    priced in overtime hours at the stated hourly rate, and more
    than four hours a day reads excessive rather than heroic.
    """
    backlog = values.positive_int("backlog_pieces")
    daily = values.positive_int("daily_output")
    days = values.positive_int("available_days")
    hourly = values.positive("overtime_pieces_per_hour")
    normal = daily * days
    gap = max(backlog - normal, 0)
    exact_hours = Decimal(gap) / hourly
    whole_hours = ceil(exact_hours)
    hours_per_day = Decimal(whole_hours) / days
    if gap == 0:
        verdict = "backlog_covered"
    elif hours_per_day > 4:
        verdict = "overtime_excessive"
    else:
        verdict = "overtime_needed"
    return verdict, {
        "normal_output_pieces": normal,
        "gap_pieces": gap,
        "overtime_hours": v.quantize(exact_hours),
        "whole_overtime_hours": whole_hours,
        "overtime_hours_per_day": v.quantize(hours_per_day),
    }


@C("line_capacities:t total_minutes")
def multi_line_load_split(values: Values) -> CalcResult:
    """Total booked minutes split across lines in capacity proportion.

    Each line takes the share its capacity represents, so every
    line reads the same load percent; the split is stated per line
    in input order for the loading board.
    """
    capacities = values.positive_list("line_capacities")
    total = values.positive("total_minutes")
    capacity_sum = sum(capacities, Decimal(0))
    shares = [total * capacity / capacity_sum for capacity in capacities]
    load_pct = pct(total, capacity_sum)
    if total > capacity_sum:
        verdict = "split_overloaded"
    elif load_pct > 90:
        verdict = "split_tight"
    else:
        verdict = "split_covered"
    return verdict, {
        "lines": len(capacities),
        "capacity_minutes": v.quantize(capacity_sum),
        "shares_minutes": ",".join(str(v.quantize(share)) for share in shares),
        "load_pct": load_pct,
        "spare_minutes": v.quantize(capacity_sum - total),
    }


@C("base_daily_pieces:i ramp_bp:bp weeks:i target_pieces:i working_days_per_week:i=5")
def ramp_capacity_plan(values: Values) -> CalcResult:
    """Weekly output ramp compounding toward a target quantity.

    Daily output grows by the stated basis points each week, exact
    Decimal compounding; the week the cumulative output reaches
    target is stated, or zero when the ramp falls short.
    """
    base = values.positive_int("base_daily_pieces")
    ramp = values.bp_frac("ramp_bp")
    weeks = values.positive_int("weeks")
    target = values.positive_int("target_pieces")
    working_days = values.positive_int("working_days_per_week")
    if working_days > 7:
        raise out_of_range("working_days_per_week cannot exceed 7", field="working_days_per_week")
    cumulative = Decimal(0)
    reached_week = 0
    daily = Decimal(base)
    for week in range(1, weeks + 1):
        daily = Decimal(base) * (1 + ramp) ** (week - 1)
        cumulative += daily * working_days
        if reached_week == 0 and cumulative >= target:
            reached_week = week
    shortfall = max(Decimal(target) - cumulative, Decimal(0))
    return "ramp_reaches" if reached_week else "ramp_short", {
        "weeks": weeks,
        "final_daily_pieces": v.quantize(daily),
        "total_output_pieces": v.quantize(cumulative),
        "target_reached_week": reached_week,
        "shortfall_pieces": v.quantize(shortfall),
    }


@C("ready_days:t window_close_day:i transit_days:i arrival_deadline_day:i")
def consolidation_window_fit(values: Values) -> CalcResult:
    """Orders ready by the consolidation window close, arrival stated.

    The consolidated shipment sails at window close with what is
    ready; orders ready later are left behind by name of count,
    and arrival slack is judged against the buyer deadline.
    """
    ready = values.decimal_list("ready_days")
    close = values.nonnegative_int("window_close_day")
    transit = values.positive_int("transit_days")
    deadline = values.positive_int("arrival_deadline_day")
    ready_by_close = sum(1 for day in ready if day <= close)
    left_behind = len(ready) - ready_by_close
    arrival = close + transit
    slack = deadline - arrival
    if slack < 0:
        verdict = "arrival_late"
    elif left_behind:
        verdict = "window_missed_orders"
    else:
        verdict = "window_fits"
    return verdict, {
        "orders": len(ready),
        "ready_by_close": ready_by_close,
        "left_behind": left_behind,
        "last_ready_day": v.quantize(max(ready)),
        "arrival_day": arrival,
        "arrival_slack_days": slack,
    }


@C("cartons:t container_capacity:i window_days:i cartons_per_day:i")
def shipment_split_windows(values: Values) -> CalcResult:
    """Cartons split over containers and packing windows, exact.

    Packing rate decides how many sailing windows the consignment
    spans; container count alone hides a consignment that packs
    too slowly for the first vessel.
    """
    cartons = values.int_list("cartons")
    capacity = values.positive_int("container_capacity")
    window = values.positive_int("window_days")
    per_day = values.positive_int("cartons_per_day")
    if any(count <= 0 for count in cartons):
        raise out_of_range("cartons entries must be positive", field="cartons")
    total = sum(cartons)
    containers = ceil(Decimal(total) / capacity)
    packing_days = ceil(Decimal(total) / per_day)
    windows = ceil(Decimal(packing_days) / window)
    return "split_windows_needed" if windows > 1 else "single_window", {
        "orders": len(cartons),
        "total_cartons": total,
        "containers": containers,
        "last_container_cartons": total - (containers - 1) * capacity,
        "packing_days": packing_days,
        "windows_needed": windows,
    }


@C("cartons_waiting:i packing_rate_per_day:i days_to_cutoff:i")
def cutoff_queue_clearance(values: Values) -> CalcResult:
    """Packing queue clearance against the booking cutoff.

    Days needed at the demonstrated packing rate against days
    left, with the daily rate that would exactly clear stated so
    overtime can be sized instead of hoped for.
    """
    waiting = values.positive_int("cartons_waiting")
    rate = values.positive_int("packing_rate_per_day")
    days_left = values.nonnegative_int("days_to_cutoff")
    days_needed = ceil(Decimal(waiting) / rate)
    slack = days_left - days_needed
    required = ceil(Decimal(waiting) / days_left) if days_left else waiting
    if slack < 0:
        verdict = "cutoff_missed"
    elif slack == 0:
        verdict = "cutoff_exact"
    elif slack == 1:
        verdict = "cutoff_tight"
    else:
        verdict = "cutoff_comfortable"
    return verdict, {
        "days_needed": days_needed,
        "slack_days": slack,
        "required_cartons_per_day": required,
    }


@C("separate_costs_cents:t consolidated_cost:m")
def consolidation_savings(values: Values) -> CalcResult:
    """Separate shipment costs against one consolidated shipment.

    Separate costs state in exact cents per shipment; the
    consolidated price states as money and converts once, so the
    saving percent never passes through a float.
    """
    separate = values.decimal_list("separate_costs_cents")
    consolidated = values.integer("consolidated_cost")
    if any(cost <= 0 for cost in separate):
        raise out_of_range(
            "separate_costs_cents entries must be positive", field="separate_costs_cents"
        )
    separate_total = sum(separate, Decimal(0))
    saving = separate_total - consolidated
    if saving > 0:
        verdict = "consolidation_saves"
    elif saving < 0:
        verdict = "consolidation_costs_more"
    else:
        verdict = "consolidation_break_even"
    return verdict, {
        "shipments": len(separate),
        "separate_total_cents": v.quantize(separate_total, "1"),
        "consolidated_cents": consolidated,
        "saving_cents": v.quantize(saving, "1"),
        "saving_pct": pct(saving, separate_total),
    }


@C("order_cbm:t ready_days:t container_cbm window_close_day:i")
def container_window_loading(values: Values) -> CalcResult:
    """Container fill from orders ready inside the loading window.

    Only orders ready by window close load; deferred volume is
    stated beside fill so a well-filled container that strands an
    order does not read as a clean plan.
    """
    volumes = values.positive_list("order_cbm")
    ready = values.decimal_list("ready_days")
    orders = paired_lengths(volumes, ready, "order_cbm/ready_days")
    capacity = values.positive("container_cbm")
    close = values.nonnegative_int("window_close_day")
    loaded = sum(
        (volume for volume, day in zip(volumes, ready, strict=True) if day <= close), Decimal(0)
    )
    deferred = sum(volumes, Decimal(0)) - loaded
    loaded_orders = sum(1 for day in ready if day <= close)
    if loaded > capacity:
        verdict = "container_overfilled"
    elif deferred > 0:
        verdict = "orders_deferred"
    else:
        verdict = "window_loaded"
    return verdict, {
        "orders": orders,
        "loaded_orders": loaded_orders,
        "deferred_orders": orders - loaded_orders,
        "loaded_cbm": v.quantize(loaded),
        "deferred_cbm": v.quantize(deferred),
        "fill_pct": pct(loaded, capacity),
        "spare_cbm": v.quantize(capacity - loaded),
    }


@C("ready_day:i cutoff_day:i etd_day:i eta_day:i buyer_deadline_day:i")
def sailing_window_slack(values: Values) -> CalcResult:
    """Slack on each sailing-window leg, binding leg named.

    Ready, cutoff, departure and arrival must state in order; the
    smallest leg slack is where the window actually binds, which
    is rarely the leg the plan was argued about.
    """
    ready = values.nonnegative_int("ready_day")
    cutoff = values.nonnegative_int("cutoff_day")
    etd = values.nonnegative_int("etd_day")
    eta = values.nonnegative_int("eta_day")
    deadline = values.nonnegative_int("buyer_deadline_day")
    if not ready <= cutoff <= etd <= eta:
        raise out_of_range("ready, cutoff, etd and eta days must state in order", field="etd_day")
    legs = {
        "ready_to_cutoff": cutoff - ready,
        "cutoff_to_etd": etd - cutoff,
        "eta_to_deadline": deadline - eta,
    }
    binding = min(legs, key=lambda leg: legs[leg])
    if legs["eta_to_deadline"] < 0:
        verdict = "arrival_late"
    elif legs[binding] <= 1:
        verdict = "sailing_tight"
    else:
        verdict = "sailing_covered"
    return verdict, {
        "ready_to_cutoff_days": legs["ready_to_cutoff"],
        "cutoff_to_etd_days": legs["cutoff_to_etd"],
        "transit_days": eta - etd,
        "eta_to_deadline_days": legs["eta_to_deadline"],
        "binding_leg": binding,
        "binding_slack_days": legs[binding],
    }


@C("total_pieces:i packed_pieces:i min_shipment_bp:bp container_pieces:i")
def partial_shipment_plan(values: Values) -> CalcResult:
    """Ship packed pieces now or hold for the minimum shipment share.

    Below the stated minimum share the packed pieces wait; at or
    above it they ship and the remainder is priced in containers
    for the following sailing.
    """
    total = values.positive_int("total_pieces")
    packed = values.nonnegative_int("packed_pieces")
    minimum = values.bp_frac("min_shipment_bp")
    container = values.positive_int("container_pieces")
    if packed > total:
        raise out_of_range("packed_pieces cannot exceed total_pieces", field="packed_pieces")
    packed_pct = pct(Decimal(packed), Decimal(total))
    ship_now = packed if Decimal(packed) >= minimum * total else 0
    remaining = total - ship_now
    if ship_now == 0:
        verdict = "hold_for_minimum"
    elif remaining == 0:
        verdict = "ship_complete"
    else:
        verdict = "ship_partial"
    return verdict, {
        "packed_pct": packed_pct,
        "ship_now_pieces": ship_now,
        "containers_now": ceil(Decimal(ship_now) / container) if ship_now else 0,
        "remaining_pieces": remaining,
        "containers_later": ceil(Decimal(remaining) / container) if remaining else 0,
    }


@C("held_cartons:i storage_cents_per_carton_day:i hold_days:i freight_saving_cents:i")
def consolidation_hold_cost(values: Values) -> CalcResult:
    """Storage cost of holding cartons to consolidate, against saving.

    Consolidation freight saving is only real after the warehouse
    days spent waiting for the last order are paid for.
    """
    cartons = values.positive_int("held_cartons")
    rate = values.nonnegative_int("storage_cents_per_carton_day")
    days = values.nonnegative_int("hold_days")
    saving = values.nonnegative_int("freight_saving_cents")
    storage = cartons * rate * days
    net = saving - storage
    if net > 0:
        verdict = "hold_pays"
    elif net < 0:
        verdict = "hold_costs"
    else:
        verdict = "hold_break_even"
    return verdict, {"storage_cents": storage, "freight_saving_cents": saving, "net_cents": net}


@C("booked_cbm:t capacity_cbm:t")
def booking_window_utilisation(values: Values) -> CalcResult:
    """Booked volume against capacity across sailing windows.

    Windows pair in order; one overbooked sailing is named by
    count even when the horizon average still reads comfortable.
    """
    booked = values.decimal_list("booked_cbm")
    capacity = values.positive_list("capacity_cbm")
    windows = paired_lengths(booked, capacity, "booked_cbm/capacity_cbm")
    total_booked = sum(booked, Decimal(0))
    total_capacity = sum(capacity, Decimal(0))
    utilisation = pct(total_booked, total_capacity)
    overloaded = sum(1 for load, cap in zip(booked, capacity, strict=True) if load > cap)
    if overloaded:
        verdict = "sailing_overloaded"
    elif utilisation > 90:
        verdict = "bookings_tight"
    else:
        verdict = "bookings_covered"
    return verdict, {
        "windows": windows,
        "booked_cbm": v.quantize(total_booked),
        "capacity_cbm": v.quantize(total_capacity),
        "utilisation_pct": utilisation,
        "peak_window_pct": max(pct(load, cap) for load, cap in zip(booked, capacity, strict=True)),
        "overloaded_windows": overloaded,
        "spare_cbm": v.quantize(total_capacity - total_booked),
    }


@C("days_to_ready:t days_to_cutoff:i")
def shipment_window_risk(values: Values) -> CalcResult:
    """Per-order ready slack against one shipment cutoff.

    Each order states days until ready; slack to cutoff is judged
    per order, worst first, because consolidation sails on the
    latest order or leaves it behind.
    """
    ready = values.decimal_list("days_to_ready")
    cutoff = values.nonnegative_int("days_to_cutoff")
    slacks = [Decimal(cutoff) - day for day in ready]
    at_risk = sum(1 for slack in slacks if slack < 0)
    tight = sum(1 for slack in slacks if 0 <= slack <= 1)
    if at_risk:
        verdict = "window_at_risk"
    elif tight:
        verdict = "window_tight"
    else:
        verdict = "window_safe"
    return verdict, {
        "orders": len(ready),
        "slacks_days": ",".join(str(v.quantize(slack)) for slack in slacks),
        "worst_slack_days": v.quantize(min(slacks)),
        "at_risk_orders": at_risk,
        "tight_orders": tight,
    }


PLANNING_LOADING_CALCS = calcs_from(__name__)
