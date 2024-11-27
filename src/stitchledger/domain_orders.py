"""Order rules: size-matrix reconciliation, style costing, TNA calendars."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_tna import close_order, generate_tna, late_risk, tna_status
from stitchledger.errors import refused
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int


def po_matrix_check(session: Session, po_id: int) -> Payload:
    """Colour/size matrix must sum to the purchase-order quantity."""
    po_matrix_order = get_record(session, entity("purchase-order"), po_id)
    po_matrix_row = session.fetchone(
        "SELECT COALESCE(SUM(quantity), 0) AS total, COUNT(*) AS lines"
        " FROM po_lines WHERE po_id = ?",
        (po_id,),
    )
    matrix_total = row_int(po_matrix_row, "total") if po_matrix_row else 0
    ordered = row_int(po_matrix_order, "quantity")
    return {
        "po": po_matrix_order["code"],
        "ordered": ordered,
        "matrix_total": matrix_total,
        "lines": row_int(po_matrix_row, "lines") if po_matrix_row else 0,
        "variance": matrix_total - ordered,
        "balanced": matrix_total == ordered,
    }


def require_matrix_balanced(session: Session, po_id: int) -> Payload:
    check = po_matrix_check(session, po_id)
    if not check["balanced"]:
        raise refused(
            "matrix_unbalanced",
            f"size matrix totals {check['matrix_total']} but PO quantity is {check['ordered']}",
            variance=check["variance"],
        )
    return check


def style_cost_rollup(
    session: Session,
    style_id: int,
    *,
    labour_rate_cents_per_minute: object,
    overhead_bp: object = 1000,
) -> Payload:
    """Cost a style from its BOM lines, SMV and declared overhead.

    Each BOM line contributes consumption x (1 + wastage) x unit cost;
    labour is SMV x rate. Exact Decimal throughout, cents rounded up once
    at the total so line items always reconcile to the headline.
    """
    style = get_record(session, entity("style"), style_id)
    style_cost_rate = Decimal(v.nonnegative_int(labour_rate_cents_per_minute, "labour_rate"))
    overhead_rate = Decimal(v.bp_range(overhead_bp, "overhead_bp")) / 10_000
    lines = session.fetchall(
        "SELECT item_kind, item_code, consumption, unit, wastage_bp, unit_cost_cents"
        " FROM bom_lines WHERE style_id = ? ORDER BY id",
        (style_id,),
    )
    items: list[Payload] = []
    material = Decimal(0)
    for line in lines:
        consumption = row_decimal(line, "consumption")
        wastage = Decimal(row_int(line, "wastage_bp")) / 10_000
        cost = consumption * (1 + wastage) * Decimal(row_int(line, "unit_cost_cents"))
        material += cost
        items.append(
            {
                "item_kind": line["item_kind"],
                "item_code": line["item_code"],
                "consumption": str(consumption),
                "unit": line["unit"],
                "cost_cents": str(v.quantize(cost)),
            }
        )
    smv = row_decimal(style, "smv_minutes")
    labour = smv * style_cost_rate
    subtotal = material + labour
    overhead = subtotal * overhead_rate
    style_cost_total = subtotal + overhead
    total_cents = int(style_cost_total.to_integral_value(rounding="ROUND_CEILING"))
    target = row_int(style, "target_cost_cents")
    return {
        "style": style["code"],
        "smv_minutes": str(smv),
        "material_cents": str(v.quantize(material)),
        "labour_cents": str(v.quantize(labour)),
        "overhead_cents": str(v.quantize(overhead)),
        "total_cost_cents": total_cents,
        "total_cost_usd": v.format_money(total_cents),
        "target_cost_cents": target,
        "variance_cents": total_cents - target if target else 0,
        "rows": items,
    }


def operation_smv_total(session: Session, style_id: int) -> Payload:
    """Bulletin SMV sum versus the style header SMV: drift is reported."""
    style = get_record(session, entity("style"), style_id)
    operation_smv_total_rows = session.fetchall(
        "SELECT machine, smv_minutes FROM operations WHERE style_id = ? ORDER BY seq", (style_id,)
    )
    operation_smv_total = sum(
        (row_decimal(r, "smv_minutes") for r in operation_smv_total_rows), Decimal(0)
    )
    by_machine: dict[str, Decimal] = {}
    for row in operation_smv_total_rows:
        machine = str(row["machine"])
        by_machine[machine] = by_machine.get(machine, Decimal(0)) + Decimal(str(row["smv_minutes"]))
    header = row_decimal(style, "smv_minutes")
    return {
        "style": style["code"],
        "operations": len(operation_smv_total_rows),
        "bulletin_smv": str(v.quantize(operation_smv_total, "0.0001")),
        "header_smv": str(header),
        "drift_minutes": str(v.quantize(operation_smv_total - header, "0.0001")),
        "by_machine": {
            name: str(v.quantize(val, "0.0001")) for name, val in sorted(by_machine.items())
        },
    }


__all__ = [
    "close_order",
    "generate_tna",
    "late_risk",
    "operation_smv_total",
    "po_matrix_check",
    "require_matrix_balanced",
    "style_cost_rollup",
    "tna_status",
]
