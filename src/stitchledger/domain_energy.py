"""Utility metering: consumption derived from successive readings.

A meter reading alone says nothing; consumption is the difference
from the previous recorded reading, priced at the meter rate. The
first reading is a baseline with zero consumption, a value below the
previous reading is refused as a rollback rather than silently
treated as a meter replacement, and the board states energy cost per
produced piece for the period so utilities join garment costing.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_incentives import validate_period
from stitchledger.errors import refused
from stitchledger.records import create_record, get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, require_row, row_int


def record_reading(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Record a meter reading, deriving consumption and cost.

    Readings must arrive in date order per meter: back-dating would
    rewrite consumption already reported for earlier periods.
    """
    with session.transaction():
        meter = get_record(session, entity("utility-meter"), raw.get("meter_id"))
        if meter["status"] != "active":
            raise refused(
                "meter_retired", f"meter {meter['code']} is retired", meter_code=meter["code"]
            )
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
                raise refused(
                    "reading_out_of_order",
                    f"reading date {reading_date.isoformat()} is not after"
                    f" previous {previous['reading_date']}",
                    previous_date=previous["reading_date"],
                )
            previous_value = Decimal(str(previous["value"]))
            if record_reading_value < previous_value:
                raise refused(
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
    return {
        **created,
        "meter_code": meter["code"],
        "unit": meter["unit"],
        "verdict": record_reading_verdict,
    }


def energy_board(session: Session, *, period: str) -> Payload:
    """Consumption and cost by utility kind for one month.

    Cost per produced piece joins the meter ledger to production
    entries in the same period; with no production the per-piece
    figure is null rather than a division by zero dressed as zero.
    """
    period = validate_period(period)
    energy_rows = session.fetchall(
        "SELECT m.kind, m.unit, COUNT(r.id) AS readings,"
        " COALESCE(SUM(CAST(r.consumption AS REAL)), 0) AS consumption,"
        " COALESCE(SUM(r.cost_cents), 0) AS cost_cents"
        " FROM meter_readings r JOIN utility_meters m ON m.id = r.meter_id"
        " WHERE r.status = 'recorded' AND substr(r.reading_date, 1, 7) = ?"
        " GROUP BY m.kind, m.unit ORDER BY m.kind",
        (period,),
    )
    utilities = [
        {
            "kind": row["kind"],
            "unit": row["unit"],
            "readings": row_int(row, "readings"),
            "consumption": v.quantize(Decimal(str(row["consumption"])), "0.01"),
            "cost_cents": row_int(row, "cost_cents"),
        }
        for row in energy_rows
    ]
    produced_row = session.fetchone(
        "SELECT COALESCE(SUM(produced), 0) AS produced FROM production_entries"
        " WHERE substr(entry_date, 1, 7) = ?",
        (period,),
    )
    produced_row = require_row(produced_row, "aggregate")
    produced = row_int(produced_row, "produced")
    total_cost = sum(int(str(row["cost_cents"])) for row in utilities)
    return {
        "period": period,
        "utilities": utilities,
        "total_cost_cents": total_cost,
        "produced_pieces": produced,
        "cost_per_piece_cents": (
            v.quantize(Decimal(total_cost) / produced, "0.01") if produced else None
        ),
        "verdict": "recorded" if utilities else "empty",
    }


def meter_history(session: Session, meter_id: int) -> Payload:
    """Reading history and lifetime consumption for one meter."""
    meter = get_record(session, entity("utility-meter"), meter_id)
    meter_history_rows = session.fetchall(
        "SELECT code, reading_date, value, consumption, cost_cents, status"
        " FROM meter_readings WHERE meter_id = ? ORDER BY reading_date, id",
        (meter_id,),
    )
    readings = [dict(row) for row in meter_history_rows]
    recorded = [row for row in readings if row["status"] == "recorded"]
    consumption = sum((Decimal(str(row["consumption"])) for row in recorded), Decimal(0))
    return {
        "meter_code": meter["code"],
        "kind": meter["kind"],
        "unit": meter["unit"],
        "rate_cents_per_unit": meter["rate_cents_per_unit"],
        "readings": readings,
        "total_consumption": v.quantize(consumption, "0.01"),
        "total_cost_cents": sum(int(str(row["cost_cents"])) for row in recorded),
        "verdict": "recorded" if readings else "no_readings",
    }
