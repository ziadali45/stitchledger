"""Utility metering: consumption derived from successive readings.

A meter reading alone says nothing; consumption is the difference
from the previous recorded reading, priced at the meter rate. The
first reading is a baseline with zero consumption, a value below the
previous reading is refused as a rollback rather than silently
treated as a meter replacement, and the board states energy cost per
produced piece for the period so utilities join garment costing.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_analysis_common import cents as _cents
from stitchledger.domain_analysis_common import decimal_fields, decimal_total, total, verdict_of
from stitchledger.domain_incentives import validate_period
from stitchledger.errors import refuse
from stitchledger.records import create_record, fetch_record
from stitchledger.render import BoardResult, Payload, field_values, picked, verdict_payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int


def record_reading(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Record a meter reading, deriving consumption and cost.

    Readings must arrive in date order per meter: back-dating would
    rewrite consumption already reported for earlier periods.
    """
    with session.transaction():
        meter = fetch_record(session, "utility-meter", raw.get("meter_id"))
        if meter["status"] != "active":
            refuse("meter_retired", f"meter {meter['code']} is retired", meter_code=meter["code"])
        reading_date = v.parse_date(raw.get("reading_date"), "reading_date")
        record_reading_value = v.decimal_range(
            raw.get("value"), "value", "0", "100000000", allow_zero=True
        )
        previous = session.fetchone(
            "SELECT reading_date, value FROM meter_readings"
            " WHERE meter_id = ? AND status = 'recorded'"
            " ORDER BY reading_date DESC, id DESC LIMIT 1",
            (row_int(meter, "id"),),
        )
        if previous is None:
            consumption = Decimal(0)
            record_reading_verdict = "baseline"
        else:
            if reading_date.isoformat() <= str(previous["reading_date"]):
                refuse(
                    "reading_out_of_order",
                    f"reading date {reading_date.isoformat()} is not after"
                    f" previous {previous['reading_date']}",
                    previous_date=previous["reading_date"],
                )
            previous_value = Decimal(str(previous["value"]))
            if record_reading_value < previous_value:
                refuse(
                    "reading_rollback",
                    f"meter {meter['code']} read {record_reading_value} below previous"
                    f" {previous_value}; replace the meter record instead",
                    previous_value=str(previous_value),
                )
            consumption = record_reading_value - previous_value
            record_reading_verdict = "recorded"
        cost_cents = int(
            (consumption * row_int(meter, "rate_cents_per_unit")).quantize(Decimal("1"))
        )
        created = create_record(
            session,
            entity("meter-reading"),
            {
                **raw,
                "value": str(record_reading_value),
                "consumption": str(consumption),
                "cost_cents": cost_cents,
            },
            internal=True,
        )
    return verdict_payload(
        record_reading_verdict, **created, meter_code=meter["code"], unit=meter["unit"]
    )


def energy_board(session: Session, *, period: str) -> BoardResult:
    """Consumption and cost by utility kind for one month.

    Cost per produced piece joins the meter ledger to production
    entries in the same period; with no production the per-piece
    figure is null rather than a division by zero dressed as zero.
    """
    energy_period = validate_period(period)
    energy_rows = session.fetchall(
        "SELECT m.kind, m.unit, COUNT(r.id) AS readings,"
        " COALESCE(dec_sum(r.consumption), '0') AS consumption,"
        " COALESCE(SUM(r.cost_cents), 0) AS cost_cents"
        " FROM meter_readings r JOIN utility_meters m ON m.id = r.meter_id"
        " WHERE r.status = 'recorded' AND substr(r.reading_date, 1, 7) = ?"
        " GROUP BY m.kind, m.unit ORDER BY m.kind",
        (energy_period,),
    )
    utilities = [
        {
            **picked(row, "kind", "unit"),
            **field_values(row, row_int, "readings"),
            "consumption": v.quantize(Decimal(str(row["consumption"])), "0.01"),
            **field_values(row, row_int, "cost_cents"),
        }
        for row in energy_rows
    ]
    produced_row = session.fetch_aggregate(
        "SELECT COALESCE(SUM(produced), 0) AS produced FROM production_entries"
        " WHERE substr(entry_date, 1, 7) = ?",
        (energy_period,),
    )
    produced = row_int(produced_row, "produced")
    total_cost = total(utilities, "cost_cents")
    return ("recorded" if utilities else "empty"), {
        "period": energy_period,
        "utilities": utilities,
        "total_cost_cents": total_cost,
        "produced_pieces": produced,
        "cost_per_piece_cents": v.quantize(Decimal(total_cost) / produced, "0.01")
        if produced
        else None,
    }


def meter_history(session: Session, meter_id: int) -> BoardResult:
    """Reading history and lifetime consumption for one meter."""
    meter = fetch_record(session, "utility-meter", meter_id)
    meter_history_rows = session.fetchall(
        "SELECT code, reading_date, value, consumption, cost_cents, status"
        " FROM meter_readings WHERE meter_id = ? ORDER BY reading_date, id",
        (meter_id,),
    )
    readings = [dict(row) for row in meter_history_rows]
    recorded = [row for row in readings if row["status"] == "recorded"]
    consumption = decimal_total(recorded, "consumption")
    return ("recorded" if readings else "no_readings"), {
        "meter_code": meter["code"],
        "kind": meter["kind"],
        "unit": meter["unit"],
        "rate_cents_per_unit": meter["rate_cents_per_unit"],
        "readings": readings,
        "total_consumption": v.quantize(consumption, "0.01"),
        "total_cost_cents": sum(int(str(row["cost_cents"])) for row in recorded),
    }


def _cap_simulation(
    intervals: list[tuple[Decimal, Decimal]],
    cap_kw: Decimal,
    shiftable: Decimal,
    rate_diff: Decimal,
) -> dict[str, object]:
    """Shave interval-average load toward a stated peak cap.

    Intervals are (kwh, hours). Energy above the cap is the excess;
    only the shiftable estimate can move, allocated to the highest
    interval first, so the simulated peak is what remains after the
    plan spends its shiftable energy where demand actually peaks.
    The cap saving is stated separately from the plan saving: the
    same shifted kilowatt-hour must never be counted twice.
    """
    excess = sum((max(kwh - cap_kw * hours, Decimal(0)) for kwh, hours in intervals), Decimal(0))
    moved = min(excess, shiftable)
    remaining = moved
    simulated_peak = Decimal(0)
    for kwh, hours in sorted(intervals, key=lambda item: item[0] / item[1], reverse=True):
        shave = min(max(kwh - cap_kw * hours, Decimal(0)), remaining)
        remaining -= shave
        simulated_peak = max(simulated_peak, (kwh - shave) / hours)
    return {
        **decimal_fields(
            "0.001",
            peak_cap_kw=cap_kw,
            excess_kwh=excess,
            moved_kwh=moved,
            residual_excess_kwh=excess - moved,
            simulated_peak_kw=simulated_peak,
        ),
        "cap_saving_cents": _cents(moved * rate_diff),
        "cap_reachable": excess <= shiftable,
    }


def load_shift_plan(
    session: Session,
    *,
    period: str,
    peak_start_hour: int = 17,
    peak_end_hour: int = 21,
    peak_rate_cents_per_kwh: str,
    offpeak_rate_cents_per_kwh: str,
    shiftable_bp: int = 2500,
    peak_cap_kw: str = "",
) -> BoardResult:
    """Load-shifting / peak-shaving plan from recorded meter intervals.

    No tariff window is stored on a meter (only its flat rate) and
    readings are dated, not timestamped, so the peak window and both
    tariff rates are stated arguments, never invented defaults. Load
    is assumed uniform within each reading interval -- the only shape
    dated readings support -- so the peak window carries
    window_hours/24 of interval energy, and peak kW is the highest
    interval-average load, not an instantaneous demand. The shiftable
    share of peak-window energy is likewise a stated assumption
    (``shiftable_bp``), echoed in the answer. Savings are exact cents:
    current and planned cost are each rounded half-up per meter and
    the saving is their integer difference, so rows sum to the total.
    ``peak_cap_kw`` adds a simulation (see ``_cap_simulation``); the
    plan writes nothing.
    """
    plan_period = validate_period(period)
    start, end = v.int_ranges(
        peak_start_hour=(peak_start_hour, 0, 23), peak_end_hour=(peak_end_hour, 1, 24)
    )
    if end <= start:
        refuse(
            "peak_window_empty",
            f"peak window {start}:00-{end}:00 is empty; state end after start",
            peak_start_hour=start,
            peak_end_hour=end,
        )
    peak_rate, offpeak_rate = v.decimal_ranges(
        peak_rate_cents_per_kwh=(peak_rate_cents_per_kwh, "0", "100000"),
        offpeak_rate_cents_per_kwh=(offpeak_rate_cents_per_kwh, "0", "100000", True),
    )
    if offpeak_rate >= peak_rate:
        refuse(
            "tariff_window_inverted",
            f"off-peak rate {offpeak_rate} is not below peak rate {peak_rate};"
            " shifting cannot save",
            peak_rate_cents_per_kwh=str(peak_rate),
            offpeak_rate_cents_per_kwh=str(offpeak_rate),
        )
    shiftable_share = v.bp_fraction(shiftable_bp, "shiftable_bp")
    cap = (
        v.decimal_range(peak_cap_kw, "peak_cap_kw", "0", "1000000")
        if str(peak_cap_kw).strip()
        else None
    )
    window_hours = end - start
    peak_share = Decimal(window_hours) / Decimal(24)
    rate_diff = peak_rate - offpeak_rate

    rows = session.fetchall(
        "SELECT m.code AS meter, r.reading_date, r.consumption"
        " FROM utility_meters m JOIN meter_readings r ON r.meter_id = m.id"
        " WHERE m.kind = 'electricity' AND r.status = 'recorded'"
        " ORDER BY m.code, r.reading_date, r.id",
        (),
    )
    intervals_by_meter: dict[str, list[tuple[Decimal, Decimal]]] = {}
    previous_date: dict[str, date] = {}
    excluded = 0
    for row in rows:
        meter = str(row["meter"])
        reading_day = v.parse_date(row["reading_date"], "reading_date")
        prior = previous_date.get(meter)
        previous_date[meter] = reading_day
        if str(row["reading_date"])[:7] != plan_period:
            continue
        consumption = Decimal(str(row["consumption"]))
        if prior is None or consumption <= 0:
            # A baseline (or a consumption with no prior reading to
            # span) has no interval length, so no kW can be stated.
            excluded += 1
            continue
        hours = Decimal((reading_day - prior).days * 24)
        intervals_by_meter.setdefault(meter, []).append((consumption, hours))

    entries: list[Payload] = []
    simulations: list[dict[str, object]] = []
    for meter, intervals in intervals_by_meter.items():
        total_kwh = sum((kwh for kwh, _ in intervals), Decimal(0))
        peak_window_kwh = total_kwh * peak_share
        shiftable_kwh = peak_window_kwh * shiftable_share
        current_cents = _cents(
            peak_window_kwh * peak_rate + (total_kwh - peak_window_kwh) * offpeak_rate
        )
        planned_cents = _cents(
            (peak_window_kwh - shiftable_kwh) * peak_rate
            + (total_kwh - peak_window_kwh + shiftable_kwh) * offpeak_rate
        )
        entry: Payload = {
            "meter": meter,
            "intervals": len(intervals),
            **decimal_fields(
                "0.001",
                total_kwh=total_kwh,
                peak_window_kwh=peak_window_kwh,
                shiftable_kwh=shiftable_kwh,
                peak_interval_kw=max(kwh / hours for kwh, hours in intervals),
            ),
            "current_cost_cents": current_cents,
            "planned_cost_cents": planned_cents,
            "saving_cents": current_cents - planned_cents,
        }
        if cap is not None:
            simulation = _cap_simulation(intervals, cap, shiftable_kwh, rate_diff)
            entry["cap_simulation"] = simulation
            simulations.append(simulation)
        entries.append(entry)
    entries.sort(key=lambda item: (-int(str(item["saving_cents"])), str(item["meter"])))

    saving = total(entries, "saving_cents")
    cap_unreachable = any(not sim["cap_reachable"] for sim in simulations)
    verdict = verdict_of(
        (not entries, "no_readings"),
        (cap_unreachable, "peak_cap_unreachable"),
        (saving > 0, "shift_saving_available"),
        default="no_shiftable_saving",
    )
    payload: Payload = {
        "period": plan_period,
        "peak_window": f"{start:02d}:00-{end:02d}:00",
        "peak_window_hours": window_hours,
        "peak_rate_cents_per_kwh": str(peak_rate),
        "offpeak_rate_cents_per_kwh": str(offpeak_rate),
        "shiftable_bp": v.bp_range(shiftable_bp, "shiftable_bp"),
        "assumption": "uniform load within each reading interval;"
        " peak kW is interval-average, not instantaneous",
        "meters": len(entries),
        "excluded_readings": excluded,
        **decimal_fields(
            "0.001",
            total_kwh=decimal_total(entries, "total_kwh"),
            shiftable_kwh=decimal_total(entries, "shiftable_kwh"),
        ),
        "current_cost_cents": total(entries, "current_cost_cents"),
        "planned_cost_cents": total(entries, "planned_cost_cents"),
        "saving_cents": saving,
        "rows": entries,
    }
    if cap is not None:
        payload["cap_simulation"] = {
            **decimal_fields(
                "0.001",
                peak_cap_kw=cap,
                excess_kwh=decimal_total(simulations, "excess_kwh"),
                moved_kwh=decimal_total(simulations, "moved_kwh"),
                residual_excess_kwh=decimal_total(simulations, "residual_excess_kwh"),
            ),
            "cap_saving_cents": total(simulations, "cap_saving_cents"),
            "cap_reachable": bool(entries) and not cap_unreachable,
        }
    return verdict, payload
