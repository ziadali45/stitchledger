"""Capacity loading by ship week, TNA slack and material requirements.

Capacity compares booked standard minutes (order quantity times style
SMV) in each ship week with active line minutes at a stated efficiency.
Material requirements explode the style BOM by order quantity and
wastage, then net fabric against committed reservations and trims
against stock, so shortages are exact quantities, not impressions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal

from stitchledger import validate as v
from stitchledger.dates import business_days_between
from stitchledger.errors import refused
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int


def capacity_by_week(
    session: Session,
    *,
    from_date: object,
    weeks: object = 8,
    efficiency_bp: object = 8000,
    working_days: object = 5,
) -> Payload:
    """Booked SMV load per ISO ship week versus active line capacity."""
    start = v.parse_date(from_date, "from_date")
    week_count = v.require_range(v.parse_int(weeks, "weeks"), "weeks", 1, 52)
    efficiency = Decimal(v.bp_range(efficiency_bp, "efficiency_bp")) / Decimal(10000)
    capacity_by_days = v.require_range(
        v.parse_int(working_days, "working_days"), "working_days", 1, 7
    )
    lines = session.fetchall(
        "SELECT operators, shift_minutes FROM sewing_lines WHERE status = 'active'"
    )
    daily_minutes = sum(row_int(r, "operators") * row_int(r, "shift_minutes") for r in lines)
    weekly_capacity = Decimal(daily_minutes * capacity_by_days) * efficiency
    monday = start - timedelta(days=start.weekday())
    capacity_by_orders = session.fetchall(
        "SELECT po.code, po.quantity, po.ship_date, s.smv_minutes FROM purchase_orders po"
        " JOIN styles s ON s.id = po.style_id"
        " WHERE po.status IN ('confirmed', 'in_production') ORDER BY po.ship_date"
    )

    @dataclass
    class Bucket:
        orders: list[object] = field(default_factory=list)
        booked_minutes: Decimal = Decimal(0)
        pieces: int = 0

    buckets: dict[date, Bucket] = {}
    for offset in range(week_count):
        buckets[monday + timedelta(weeks=offset)] = Bucket()
    overdue: list[str] = []
    for order in capacity_by_orders:
        ship = v.parse_date(order["ship_date"], "ship_date")
        week_start = ship - timedelta(days=ship.weekday())
        if week_start < monday:
            overdue.append(str(order["code"]))
            week_start = monday
        if week_start not in buckets:
            continue
        bucket = buckets[week_start]
        bucket.booked_minutes += Decimal(row_int(order, "quantity")) * row_decimal(
            order, "smv_minutes"
        )
        bucket.pieces += row_int(order, "quantity")
        bucket.orders.append(order["code"])
    capacity_by_rows: list[Payload] = []
    overloaded = 0
    for week_start, bucket in buckets.items():
        booked = bucket.booked_minutes
        load_pct = booked * 100 / weekly_capacity if weekly_capacity else Decimal(0)
        capacity_by_verdict = (
            "overloaded" if load_pct > 100 else "tight" if load_pct > 90 else "available"
        )
        if capacity_by_verdict == "overloaded":
            overloaded += 1
        capacity_by_rows.append(
            {
                "week_start": week_start.isoformat(),
                "orders": bucket.orders,
                "pieces": bucket.pieces,
                "booked_minutes": str(v.quantize(booked, "0.01")),
                "capacity_minutes": str(v.quantize(weekly_capacity, "0.01")),
                "load_pct": str(v.quantize(load_pct, "0.01")),
                "verdict": capacity_by_verdict,
            }
        )
    return {
        "from_date": start.isoformat(),
        "weeks": week_count,
        "active_lines": len(lines),
        "weekly_capacity_minutes": str(v.quantize(weekly_capacity, "0.01")),
        "overdue_orders": overdue,
        "overloaded_weeks": overloaded,
        "rows": capacity_by_rows,
        "verdict": "overloaded" if overloaded else "within_capacity",
    }


def tna_slack(session: Session, po_id: int, *, as_of: date) -> Payload:
    """Critical-path slack: pending TNA work versus business days to ship."""
    tna_slack_order = get_record(session, entity("purchase-order"), po_id)
    ship = v.parse_date(tna_slack_order["ship_date"], "ship_date")
    tasks = session.fetchall(
        "SELECT name, planned_date, status, owner FROM tna_tasks WHERE po_id = ?"
        " ORDER BY planned_date, id",
        (po_id,),
    )
    if not tasks:
        raise refused(
            "no_tna", f"purchase order {tna_slack_order['code']} has no TNA calendar; generate one"
        )
    pending = [t for t in tasks if t["status"] in {"pending", "blocked"}]
    overdue = [t for t in pending if v.parse_date(t["planned_date"], "planned_date") < as_of]
    blocked = [t for t in pending if t["status"] == "blocked"]
    days_to_ship = business_days_between(as_of, ship)
    next_task = pending[0] if pending else None
    slack = None
    if next_task is not None:
        slack = business_days_between(v.parse_date(next_task["planned_date"], "planned_date"), ship)
    return {
        "po": tna_slack_order["code"],
        "ship_date": tna_slack_order["ship_date"],
        "as_of": as_of.isoformat(),
        "business_days_to_ship": days_to_ship,
        "tasks": len(tasks),
        "pending": len(pending),
        "done": sum(1 for t in tasks if t["status"] in {"done", "waived"}),
        "overdue": [t["name"] for t in overdue],
        "blocked": [t["name"] for t in blocked],
        "next_task": next_task["name"] if next_task else None,
        "next_planned_date": next_task["planned_date"] if next_task else None,
        "slack_business_days": slack,
        "verdict": "late" if overdue or days_to_ship < 0 else "at_risk" if blocked else "on_track",
    }


def _sum_by(session: Session, sql: str, params: tuple[str | int | None, ...]) -> dict[str, Decimal]:
    """Exact Decimal totals keyed by code, one query for the whole BOM."""
    totals: dict[str, Decimal] = {}
    for row in session.fetchall(sql, params):
        code = str(row["code"])
        totals[code] = totals.get(code, Decimal(0)) + row_decimal(row, "amount")
    return totals


def material_requirements(session: Session, po_id: int) -> Payload:
    """Explode the BOM for one order and net against committed stock."""
    material_requirements_order = get_record(session, entity("purchase-order"), po_id)
    style_id = row_int(material_requirements_order, "style_id")
    material_requirements_quantity = row_int(material_requirements_order, "quantity")
    bom = session.fetchall(
        "SELECT item_kind, item_code, description, consumption, unit, wastage_bp, unit_cost_cents"
        " FROM bom_lines WHERE style_id = ? ORDER BY item_kind, item_code",
        (style_id,),
    )
    if not bom:
        raise refused("no_bom", "style has no bill of material to explode")
    # Prefetch committed/available totals for every BOM item in three
    # queries total; the loop below is arithmetic only, no per-line SQL.
    committed_fabric = _sum_by(
        session,
        "SELECT f.fabric_code AS code, r.metres AS amount FROM reservations r"
        " JOIN fabric_rolls f ON f.id = r.roll_id"
        " WHERE r.po_id = ? AND r.status IN ('held', 'issued')",
        (po_id,),
    )
    available_fabric = _sum_by(
        session,
        "SELECT fabric_code AS code, inspected_m AS amount FROM fabric_rolls"
        " WHERE status IN ('inspected', 'reserved')",
        (),
    )
    available_trim = _sum_by(
        session,
        "SELECT item_code AS code, quantity AS amount FROM trim_stock WHERE status != 'exhausted'",
        (),
    )
    material_requirements_rows: list[Payload] = []
    shortages = 0
    total_cost = 0
    for line in bom:
        consumption = row_decimal(line, "consumption")
        wastage = Decimal(row_int(line, "wastage_bp")) / Decimal(10000)
        required = consumption * material_requirements_quantity * (1 + wastage)
        unit_cost = row_int(line, "unit_cost_cents")
        line_cost = int((required * unit_cost).to_integral_value(rounding=ROUND_HALF_EVEN))
        total_cost += line_cost
        item_code = str(line["item_code"])
        if line["item_kind"] == "fabric":
            committed = committed_fabric.get(item_code, Decimal(0))
            available = available_fabric.get(item_code, Decimal(0))
        else:
            available = available_trim.get(item_code, Decimal(0))
            committed = available
        shortage = max(required - committed, Decimal(0))
        if shortage > 0:
            shortages += 1
        material_requirements_rows.append(
            {
                "item_kind": line["item_kind"],
                "item_code": line["item_code"],
                "description": line["description"],
                "unit": line["unit"],
                "consumption_per_garment": str(consumption),
                "wastage_bp": line["wastage_bp"],
                "required": str(v.quantize(required, "0.0001")),
                "committed": str(v.quantize(committed, "0.0001")),
                "available_stock": str(v.quantize(available, "0.0001")),
                "shortage": str(v.quantize(shortage, "0.0001")),
                "line_cost_cents": line_cost,
                "verdict": "short" if shortage > 0 else "covered",
            }
        )
    return {
        "po": material_requirements_order["code"],
        "quantity": material_requirements_quantity,
        "total_material_cost_cents": total_cost,
        "material_cost_per_garment_cents": str(
            v.quantize(Decimal(total_cost) / Decimal(material_requirements_quantity), "0.01")
        )
        if material_requirements_quantity
        else "0",
        "shortages": shortages,
        "rows": material_requirements_rows,
        "verdict": "short" if shortages else "covered",
    }
