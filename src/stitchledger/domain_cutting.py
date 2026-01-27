"""Cutting-room rules: lay fabric demand, bundle tickets, cut shortage.

A lay consumes marker_length * plies metres. The check compares that
demand with fabric actually reserved or issued to the order, so a lay
plan cannot quietly assume fabric the store never released. Bundle
tickets are derived deterministically from bundle codes so reprinting a
ticket list never renumbers work in progress.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import domain_dispatch as dd
from stitchledger import validate as v
from stitchledger.errors import bad_transition, refuse
from stitchledger.records import get_record
from stitchledger.render import BoardResult, Payload, wrap_board_result
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int


def lay_check(session: Session, cut_plan_id: int) -> BoardResult:
    """Fabric demand of one lay against fabric committed to its order."""
    plan = get_record(session, entity("cut-plan"), cut_plan_id)
    po_id = row_int(plan, "po_id")
    marker = row_decimal(plan, "marker_length_m")
    plies = row_int(plan, "plies")
    demand = marker * plies
    lay_check_rows = session.fetchall(
        "SELECT status, metres FROM reservations WHERE po_id = ? AND status IN ('held', 'issued')",
        (po_id,),
    )
    held = sum(
        (row_decimal(r, "metres") for r in lay_check_rows if r["status"] == "held"), Decimal(0)
    )
    issued = sum(
        (row_decimal(r, "metres") for r in lay_check_rows if r["status"] == "issued"), Decimal(0)
    )
    committed = held + issued
    planned_qty = row_int(plan, "planned_qty")
    garments_per_ply = Decimal(planned_qty) / Decimal(plies) if plies else Decimal(0)
    efficiency_bp = row_int(plan, "efficiency_bp")
    return ("covered" if committed >= demand else "short"), {
        "cut_plan": plan["code"],
        "po_id": po_id,
        "marker_length_m": str(marker),
        "plies": plies,
        "fabric_demand_m": str(v.quantize(demand, "0.01")),
        "held_m": str(held),
        "issued_m": str(issued),
        "committed_m": str(committed),
        "shortfall_m": str(v.quantize(max(demand - committed, Decimal(0)), "0.01")),
        "planned_qty": planned_qty,
        "garments_per_ply": str(v.quantize(garments_per_ply, "0.01")),
        "metres_per_garment": str(v.quantize(demand / planned_qty, "0.0001"))
        if planned_qty
        else "0",
        "efficiency_bp": efficiency_bp,
        "efficiency_verdict": "good"
        if efficiency_bp >= 8000
        else "fair"
        if efficiency_bp >= 7000
        else "poor",
    }


def require_lay_covered(session: Session, cut_plan_id: int) -> Payload:
    check = wrap_board_result(lay_check(session, cut_plan_id))
    if check["verdict"] != "covered":
        refuse(
            "lay_fabric_short",
            f"lay needs {check['fabric_demand_m']} m but only {check['committed_m']} m "
            "is reserved or issued to the order",
            shortfall_m=check["shortfall_m"],
        )
    return check


def bundle_tickets(session: Session, po_id: int) -> Payload:
    """Deterministic ticket list for every bundle cut for one order."""
    bundle_tickets_order = get_record(session, entity("purchase-order"), po_id)
    bundle_tickets_rows = session.fetchall(
        "SELECT b.code, b.colour, b.size, b.quantity, b.stage, b.status, c.code AS cut_plan"
        " FROM bundles b JOIN cut_plans c ON c.id = b.cut_plan_id"
        " WHERE c.po_id = ? ORDER BY b.colour, b.size, b.id",
        (po_id,),
    )
    tickets = []
    for index, row in enumerate(bundle_tickets_rows, start=1):
        tickets.append(
            {
                "ticket": f"{bundle_tickets_order['code']}-{index:04d}",
                "bundle": row["code"],
                "cut_plan": row["cut_plan"],
                "colour": row["colour"],
                "size": row["size"],
                "quantity": row["quantity"],
                "stage": row["stage"],
                "status": row["status"],
            }
        )
    return {
        "po": bundle_tickets_order["code"],
        "tickets": len(tickets),
        "pieces": sum(row_int(row, "quantity") for row in bundle_tickets_rows),
        "rows": tickets,
    }


def cut_shortage(session: Session, po_id: int) -> BoardResult:
    """Matrix quantity versus planned, bundled and short pieces by size."""
    cut_shortage_order = get_record(session, entity("purchase-order"), po_id)
    matrix = session.fetchall(
        "SELECT colour, size, SUM(quantity) AS qty FROM po_lines WHERE po_id = ?"
        " GROUP BY colour, size ORDER BY colour, size",
        (po_id,),
    )
    bundled = session.fetchall(
        "SELECT b.colour, b.size, SUM(b.quantity) AS qty,"
        " SUM(CASE WHEN b.status = 'short' THEN b.quantity ELSE 0 END) AS short_qty"
        " FROM bundles b JOIN cut_plans c ON c.id = b.cut_plan_id"
        " WHERE c.po_id = ? GROUP BY b.colour, b.size",
        (po_id,),
    )
    by_key = {(str(r["colour"]), str(r["size"])): r for r in bundled}
    cut_shortage_rows: list[Payload] = []
    total_short = 0
    for line in matrix:
        key = (str(line["colour"]), str(line["size"]))
        bundle_row = by_key.get(key)
        cut = row_int(bundle_row, "qty") if bundle_row else 0
        short = row_int(bundle_row, "short_qty") if bundle_row else 0
        ordered = row_int(line, "qty")
        cut_shortage_gap = ordered - cut
        total_short += max(cut_shortage_gap, 0)
        cut_shortage_rows.append(
            {
                "colour": key[0],
                "size": key[1],
                "ordered": ordered,
                "bundled": cut,
                "short_bundles": short,
                "gap": cut_shortage_gap,
                "verdict": "complete" if cut_shortage_gap <= 0 else "short",
            }
        )
    planned = session.scalar_int(
        "SELECT COALESCE(SUM(planned_qty), 0) AS n FROM cut_plans" + dd.OPEN_PO_LINES_WHERE,  # noqa: S608
        (po_id,),
    )
    return ("complete" if total_short == 0 else "short"), {
        "po": cut_shortage_order["code"],
        "ordered": row_int(cut_shortage_order, "quantity"),
        "planned": planned,
        "total_gap": total_short,
        "rows": cut_shortage_rows,
    }


def start_cutting(session: Session, key: object, *, actor: str) -> Payload:
    """Start cutting only when reserved/issued fabric covers the lay."""
    with session.transaction():
        plan = get_record(session, entity("cut-plan"), key)
        if plan["status"] != "planned":
            raise bad_transition(
                f"cut-plan cannot move {plan['status']} -> cutting",
                **{"from": str(plan["status"]), "to": "cutting"},
            )
        check = require_lay_covered(session, row_int(plan, "id"))
        session.update(
            "cut_plans",
            row_int(plan, "id"),
            {"status": "cutting"},
            action="cut-plan.start",
            expect={"status": "planned"},
        )
        result = get_record(session, entity("cut-plan"), row_int(plan, "id"))
        result["fabric_demand_m"] = check["fabric_demand_m"]
        result["committed_m"] = check["committed_m"]
        return result
