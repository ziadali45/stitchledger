"""Inventory valuation: fabric, trims and remnants at BOM cost.

Fabric on rolls is priced from the bill of material that consumes
it (the cheapest declared BOM price per fabric code, so valuation
never overstates), trim stock at its recorded unit cost, and
available remnants at their parent roll's fabric price. Metres with
no BOM price are named as unpriced rather than silently valued at
zero. Committed value answers the same question for one order: the
fabric already held or issued against it, as a share of order value.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int


def _fabric_prices(session: Session) -> dict[str, int]:
    _fabric_prices_rows = session.fetchall(
        "SELECT item_code, MIN(unit_cost_cents) AS price FROM bom_lines"
        " WHERE item_kind = 'fabric' GROUP BY item_code"
    )
    return {str(row["item_code"]): row_int(row, "price") for row in _fabric_prices_rows}


@dataclass
class _StatusBucket:
    rolls: int = 0
    metres: Decimal = Decimal(0)
    value_cents: int = 0


def _metres_value(metres: Decimal, price_cents: int) -> int:
    return int(v.quantize(metres * Decimal(price_cents), "1"))


def inventory_value(session: Session) -> Payload:
    """Fabric, trim and remnant stock valued at declared cost."""
    prices = _fabric_prices(session)
    inventory_value_rolls = session.fetchall(
        "SELECT fabric_code, status, length_m FROM fabric_rolls"
        " WHERE status != 'rejected' ORDER BY fabric_code, status"
    )
    by_status: dict[str, _StatusBucket] = {}
    fabric_value = 0
    unpriced_metres = Decimal(0)
    unpriced_codes: set[str] = set()
    for roll in inventory_value_rolls:
        metres = row_decimal(roll, "length_m")
        status = str(roll["status"])
        bucket = by_status.setdefault(status, _StatusBucket())
        bucket.rolls += 1
        bucket.metres += metres
        price = prices.get(str(roll["fabric_code"]))
        if price is None:
            unpriced_metres += metres
            unpriced_codes.add(str(roll["fabric_code"]))
        else:
            inventory_value_value = _metres_value(metres, price)
            bucket.value_cents += inventory_value_value
            fabric_value += inventory_value_value
    trim_row = session.fetchone(
        "SELECT COALESCE(SUM(quantity * unit_cost_cents), 0) AS value,"
        " COALESCE(SUM(quantity), 0) AS pieces FROM trim_stock"
        " WHERE status IN ('available', 'low')"
    )
    trim_value = row_int(trim_row, "value") if trim_row else 0
    remnants = session.fetchall(
        "SELECT r.metres AS metres, f.fabric_code AS fabric_code FROM remnants r"
        " JOIN fabric_rolls f ON f.id = r.roll_id WHERE r.status = 'available'"
    )
    remnant_metres = Decimal(0)
    remnant_value = 0
    for remnant in remnants:
        metres = row_decimal(remnant, "metres")
        remnant_metres += metres
        price = prices.get(str(remnant["fabric_code"]))
        if price is None:
            unpriced_metres += metres
            unpriced_codes.add(str(remnant["fabric_code"]))
        else:
            remnant_value += _metres_value(metres, price)
    status_rows = [
        {
            "status": status,
            "rolls": bucket.rolls,
            "metres": str(v.quantize(bucket.metres, "0.01")),
            "value_cents": bucket.value_cents,
        }
        for status, bucket in sorted(by_status.items())
    ]
    return {
        "fabric_value_cents": fabric_value,
        "trim_value_cents": trim_value,
        "trim_pieces": row_int(trim_row, "pieces") if trim_row else 0,
        "remnant_metres": str(v.quantize(remnant_metres, "0.01")),
        "remnant_value_cents": remnant_value,
        "total_value_cents": fabric_value + trim_value + remnant_value,
        "unpriced_metres": str(v.quantize(unpriced_metres, "0.01")),
        "unpriced_fabric_codes": sorted(unpriced_codes),
        "rolls_by_status": status_rows,
        "verdict": "unpriced_present" if unpriced_metres else "valued",
    }


def committed_value(session: Session, po_id: int) -> Payload:
    """Fabric held or issued against one order, valued at BOM cost."""
    committed_value_order = get_record(session, entity("purchase-order"), po_id)
    prices = _fabric_prices(session)
    committed_value_rows = session.fetchall(
        "SELECT r.status AS status, r.metres AS metres, f.fabric_code AS fabric_code"
        " FROM reservations r JOIN fabric_rolls f ON f.id = r.roll_id"
        " WHERE r.po_id = ? AND r.status IN ('held', 'issued') ORDER BY r.id",
        (po_id,),
    )
    held_metres = Decimal(0)
    issued_metres = Decimal(0)
    committed = 0
    unpriced_metres = Decimal(0)
    for row in committed_value_rows:
        metres = row_decimal(row, "metres")
        if row["status"] == "held":
            held_metres += metres
        else:
            issued_metres += metres
        price = prices.get(str(row["fabric_code"]))
        if price is None:
            unpriced_metres += metres
        else:
            committed += _metres_value(metres, price)
    order_value = row_int(committed_value_order, "quantity") * row_int(
        committed_value_order, "unit_price_cents"
    )
    return {
        "po": committed_value_order["code"],
        "held_metres": str(v.quantize(held_metres, "0.01")),
        "issued_metres": str(v.quantize(issued_metres, "0.01")),
        "committed_value_cents": committed,
        "order_value_cents": order_value,
        "committed_share_pct": v.percent_text(committed, order_value),
        "unpriced_metres": str(v.quantize(unpriced_metres, "0.01")),
        "verdict": "unpriced_present" if unpriced_metres else "valued",
    }
