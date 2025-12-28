"""Utility analytics: demand peaks, wash process load, meter freshness.

The energy board totals a month. These boards judge its shape: a
single reading interval carrying twice the average consumption is a
demand peak the tariff punishes and a leak or left-on plant room
explains; wash recipes are compared on liquor, chemical and
shrinkage against target rather than batch counts; and a meter
nobody has read in five weeks is a cost centre flying blind, stated
before the estimated bill arrives.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.boards import board
from stitchledger.domain_incentives import validate_period
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_decimal, row_int

PEAK_RATIO_THRESHOLD = Decimal(2)


def peak_demand_board(session: Session, *, period: str) -> BoardResult:
    """Largest reading interval per meter against its period average."""
    period = validate_period(period)
    peak_demand_rows = session.fetchall(
        "SELECT m.code AS meter, m.kind, m.unit, COUNT(r.id) AS readings,"
        " COALESCE(dec_sum(r.consumption), '0') AS consumption,"
        " COALESCE(dec_max(r.consumption), '0') AS peak_interval,"
        " COALESCE(SUM(r.cost_cents), 0) AS cost_cents"
        " FROM utility_meters m JOIN meter_readings r ON r.meter_id = m.id"
        " WHERE r.status = 'recorded' AND substr(r.reading_date, 1, 7) = ?"
        "   AND r.consumption COLLATE DEC > '0'"
        " GROUP BY m.id ORDER BY m.code",
        (period,),
    )
    peak_demand_entries: list[Payload] = []
    spikes: list[str] = []
    for row in peak_demand_rows:
        readings = row_int(row, "readings")
        consumption = row_decimal(row, "consumption")
        peak = row_decimal(row, "peak_interval")
        average = consumption / readings if readings else Decimal(0)
        ratio = peak / average if average else Decimal(0)
        spike = readings >= 3 and ratio >= PEAK_RATIO_THRESHOLD
        if spike:
            spikes.append(str(row["meter"]))
        peak_demand_entries.append(
            {
                "meter": row["meter"],
                "kind": row["kind"],
                "unit": row["unit"],
                "readings": readings,
                "consumption": str(v.quantize(consumption, "0.001")),
                "average_interval": str(v.quantize(average, "0.001")),
                "peak_interval": str(v.quantize(peak, "0.001")),
                "peak_ratio": str(v.quantize(ratio)),
                "peak_share_pct": str(v.quantize(peak * 100 / consumption))
                if consumption
                else "0.00",
                "cost_cents": row_int(row, "cost_cents"),
                "spike": spike,
            }
        )
    peak_demand_entries.sort(
        key=lambda item: (-Decimal(str(item["peak_ratio"])), str(item["meter"]))
    )
    if spikes:
        peak_demand_verdict = "peak_spike_present"
    elif peak_demand_entries:
        peak_demand_verdict = "steady"
    else:
        peak_demand_verdict = "no_readings"
    return peak_demand_verdict, {
        "period": period,
        "peak_ratio_threshold": str(PEAK_RATIO_THRESHOLD),
        "meters": len(peak_demand_entries),
        "spike_meters": spikes,
        "total_cost_cents": sum(row_int(row, "cost_cents") for row in peak_demand_entries),
        "rows": peak_demand_entries,
    }


def wash_process_board(session: Session) -> BoardResult:
    """Liquor, chemical and shrinkage load per wash recipe.

    Liquor litres are garment kilograms times the recipe liquor
    ratio; chemical kilograms follow the dose. Shrinkage is judged
    against the recipe target, so a process drifting over target is
    visible before buyers measure it.
    """
    wash_process_rows = session.fetchall(
        "SELECT wr.code AS recipe, wr.process, wr.liquor_ratio, wr.dose_g_per_litre,"
        " wr.target_shrinkage_bp,"
        " COUNT(wb.id) AS batches,"
        " SUM(CASE WHEN wb.status = 'done' THEN 1 ELSE 0 END) AS done_batches,"
        " SUM(CASE WHEN wb.status = 'failed' THEN 1 ELSE 0 END) AS failed_batches,"
        " COALESCE(SUM(wb.quantity), 0) AS pieces,"
        " COALESCE(dec_sum(wb.garment_weight_kg), '0') AS garment_kg,"
        " dec_avg(CASE WHEN wb.status = 'done' THEN wb.shrinkage_bp END)"
        "   AS avg_shrinkage_bp"
        " FROM wash_recipes wr LEFT JOIN wash_batches wb ON wb.recipe_id = wr.id"
        "   AND wb.status IN ('done', 'failed')"
        " GROUP BY wr.id ORDER BY wr.code",
        (),
    )
    wash_process_entries: list[Payload] = []
    over_target: list[str] = []
    total_liquor = Decimal(0)
    total_chemical = Decimal(0)
    for row in wash_process_rows:
        garment_kg = row_decimal(row, "garment_kg")
        liquor = garment_kg * row_decimal(row, "liquor_ratio")
        chemical = liquor * row_decimal(row, "dose_g_per_litre") / 1000
        total_liquor += liquor
        total_chemical += chemical
        avg_shrinkage = row["avg_shrinkage_bp"]
        target = row_int(row, "target_shrinkage_bp")
        drift = (
            v.quantize(Decimal(str(avg_shrinkage)) - target) if avg_shrinkage is not None else None
        )
        if drift is not None and drift > 100:
            over_target.append(str(row["recipe"]))
        batches = row_int(row, "batches")
        failed = row_int(row, "failed_batches")
        wash_process_entries.append(
            {
                "recipe": row["recipe"],
                "process": row["process"],
                "batches": batches,
                "done_batches": row_int(row, "done_batches"),
                "failed_batches": failed,
                "fail_share_pct": str(v.quantize(Decimal(failed) * 100 / batches))
                if batches
                else "0.00",
                "pieces": row_int(row, "pieces"),
                "garment_kg": str(v.quantize(garment_kg, "0.001")),
                "liquor_litres": str(v.quantize(liquor, "0.001")),
                "chemical_kg": str(v.quantize(chemical, "0.001")),
                "target_shrinkage_bp": target,
                "avg_shrinkage_bp": str(v.quantize(Decimal(str(avg_shrinkage)), "1"))
                if avg_shrinkage is not None
                else None,
                "shrinkage_drift_bp": str(drift) if drift is not None else None,
            }
        )
    if over_target:
        wash_process_verdict = "shrinkage_over_target"
    elif any(int(str(row["batches"])) for row in wash_process_entries):
        wash_process_verdict = "within_target"
    else:
        wash_process_verdict = "no_batches"
    return wash_process_verdict, {
        "recipes": len(wash_process_entries),
        "over_target_recipes": over_target,
        "total_liquor_litres": str(v.quantize(total_liquor, "0.001")),
        "total_chemical_kg": str(v.quantize(total_chemical, "0.001")),
        "rows": wash_process_entries,
    }


@board(
    "SELECT m.code AS meter, m.kind, m.unit, COUNT(r.id) AS readings,"
    " MAX(r.reading_date) AS last_reading"
    " FROM utility_meters m"
    " LEFT JOIN meter_readings r ON r.meter_id = m.id"
    "   AND r.status = 'recorded'"
    " WHERE m.status = 'active' GROUP BY m.id ORDER BY m.code",
    "meter; kind; unit; readings; last_reading;"
    " age_days=days_since(last_reading) if last_reading else None;"
    " stale=age_days is None or age_days > threshold",
    "'stale_meter_present' if n_where('stale', True)"
    " else 'fresh' if entries else 'no_meters'",
    "stale_days=threshold; meters=len(entries);"
    " stale_meters=sorted(names_where('stale', True, 'meter'))",
    sort_by="(age_days is not None,"
    " -age_days if age_days is not None else 0, meter)",
)
def meter_freshness_board(
    session: Session, *, as_of: date, stale_days: int = 35
) -> dict[str, int]:
    """Active meters by days since last reading; never-read is stale."""
    return {"threshold": v.require_range(stale_days, "stale_days", 7, 365)}
