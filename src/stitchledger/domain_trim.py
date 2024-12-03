"""Trim allocation queue across competing orders, and reorder needs.

Material requirements answer what one order needs; this module answers
who gets scarce trims first. Open orders demanding the same trim item
are queued by ship date and allocated the available stock in that
order, so a later order's shortfall is exact and attributable rather
than discovered at the packing table. The reorder view totals open
demand per trim item against stock and prices the suggested purchase
at the BOM unit cost.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import refused
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int


@dataclass(frozen=True)
class Demand:
    po_id: int
    purchase_order: str
    ship_date: str
    required: int
    unit: str
    unit_cost_cents: int


@dataclass(frozen=True)
class Allocation:
    demand: Demand
    allocated: int

    @property
    def shortfall(self) -> int:
        return self.demand.required - self.allocated

    @property
    def state(self) -> str:
        if self.shortfall == 0:
            return "covered"
        return "partial" if self.allocated else "uncovered"

    def public(self) -> Payload:
        return {
            "purchase_order": self.demand.purchase_order,
            "ship_date": self.demand.ship_date,
            "required": self.demand.required,
            "unit": self.demand.unit,
            "unit_cost_cents": self.demand.unit_cost_cents,
            "allocated": self.allocated,
            "shortfall": self.shortfall,
            "state": self.state,
        }


def _required(quantity: int, consumption: Decimal, wastage_bp: int) -> int:
    exact = Decimal(quantity) * consumption * (Decimal(10000 + wastage_bp) / Decimal(10000))
    return math.ceil(exact)


def _stock(session: Session, item_code: str) -> int:
    return session.scalar_int(
        "SELECT COALESCE(SUM(quantity), 0) AS n FROM trim_stock"
        " WHERE item_code = ? AND status IN ('available', 'low')",
        (item_code,),
    )


def _demand(session: Session, item_code: str) -> list[Demand]:
    _demand_rows = session.fetchall(
        "SELECT po.id AS po_id, po.code, po.quantity, po.ship_date,"
        " b.consumption, b.wastage_bp, b.unit, b.unit_cost_cents"
        " FROM purchase_orders po"
        " JOIN bom_lines b ON b.style_id = po.style_id"
        " WHERE b.item_code = ? AND b.item_kind != 'fabric'"
        " AND po.status IN ('confirmed', 'in_production')"
        " ORDER BY po.ship_date, po.code",
        (item_code,),
    )
    return [
        Demand(
            po_id=row_int(row, "po_id"),
            purchase_order=str(row["code"]),
            ship_date=str(row["ship_date"]),
            required=_required(
                row_int(row, "quantity"),
                row_decimal(row, "consumption"),
                row_int(row, "wastage_bp"),
            ),
            unit=str(row["unit"]),
            unit_cost_cents=row_int(row, "unit_cost_cents"),
        )
        for row in _demand_rows
    ]


def _allocate(session: Session, item_code: str) -> tuple[int, list[Allocation]]:
    stock = _stock(session, item_code)
    remaining = stock
    allocations: list[Allocation] = []
    for demand in _demand(session, item_code):
        allocated = min(demand.required, remaining)
        remaining -= allocated
        allocations.append(Allocation(demand=demand, allocated=allocated))
    return stock, allocations


def trim_queue(session: Session, *, item_code: object) -> Payload:
    """Allocate one trim item's stock to open orders by ship date."""
    code = v.require_code(item_code, "item_code")
    stock, allocations = _allocate(session, code)
    if not allocations and stock == 0:
        raise refused(
            "unknown_trim_item", f"no open demand or stock for trim item {code}", item_code=code
        )
    total_shortfall = sum(item.shortfall for item in allocations)
    return {
        "item_code": code,
        "stock": stock,
        "open_orders": len(allocations),
        "total_required": sum(item.demand.required for item in allocations),
        "total_shortfall": total_shortfall,
        "rows": [item.public() for item in allocations],
        "verdict": "shortage" if total_shortfall else "covered",
    }


def order_trim_position(session: Session, po_id: int) -> Payload:
    """Where one order stands in every trim queue its style demands."""
    order_trim_order = get_record(session, entity("purchase-order"), po_id)
    items = session.fetchall(
        "SELECT item_code, item_kind, unit FROM bom_lines"
        " WHERE style_id = ? AND item_kind != 'fabric' ORDER BY item_code",
        (row_int(order_trim_order, "style_id"),),
    )
    order_trim_rows: list[Payload] = []
    shortfall_total = 0
    for item in items:
        stock, queue = _allocate(session, str(item["item_code"]))
        position = next(
            (
                index
                for index, order_trim_entry in enumerate(queue)
                if order_trim_entry.demand.po_id == po_id
            ),
            None,
        )
        mine = queue[position] if position is not None else None
        shortfall = mine.shortfall if mine else 0
        shortfall_total += shortfall
        order_trim_rows.append(
            {
                "item_code": item["item_code"],
                "item_kind": item["item_kind"],
                "unit": item["unit"],
                "stock": stock,
                "orders_ahead": position if position is not None else 0,
                "required": mine.demand.required if mine else 0,
                "allocated": mine.allocated if mine else 0,
                "shortfall": shortfall,
                "state": mine.state if mine else "not_open",
            }
        )
    return {
        "purchase_order": order_trim_order["code"],
        "status": order_trim_order["status"],
        "items": order_trim_rows,
        "total_shortfall": shortfall_total,
        "verdict": "shortage" if shortfall_total else "covered",
    }


def trim_reorder(session: Session) -> Payload:
    """Trim items whose open demand exceeds stock, priced to reorder."""
    items = session.fetchall(
        "SELECT DISTINCT b.item_code FROM bom_lines b"
        " JOIN purchase_orders po ON po.style_id = b.style_id"
        " WHERE b.item_kind != 'fabric'"
        " AND po.status IN ('confirmed', 'in_production') ORDER BY b.item_code"
    )
    trim_reorder_rows: list[Payload] = []
    total_cost = 0
    for item in items:
        code = str(item["item_code"])
        stock, queue = _allocate(session, code)
        total_required = sum(trim_reorder_entry.demand.required for trim_reorder_entry in queue)
        suggested = max(total_required - stock, 0)
        if suggested == 0 or not queue:
            continue
        unit_cost = queue[0].demand.unit_cost_cents
        estimated = suggested * unit_cost
        total_cost += estimated
        trim_reorder_rows.append(
            {
                "item_code": code,
                "unit": queue[0].demand.unit,
                "stock": stock,
                "open_demand": total_required,
                "suggested_order_qty": suggested,
                "unit_cost_cents": unit_cost,
                "estimated_cost_cents": estimated,
                "orders_affected": sum(
                    1 for trim_reorder_entry in queue if trim_reorder_entry.shortfall > 0
                ),
            }
        )
    return {
        "items_to_reorder": len(trim_reorder_rows),
        "estimated_total_cents": total_cost,
        "rows": trim_reorder_rows,
        "verdict": "reorder_needed" if trim_reorder_rows else "stock_covers_demand",
    }
