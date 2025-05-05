"""Finishing progress, carton ratio planning and shipment-carton links.

Cartons reach ``shipped`` only by being linked to a shipment of the
same purchase order; the link is the packing list. A carton already
linked to a live shipment cannot be linked again, and linked pieces
can never exceed the shipment quantity, so the packing list and the
shipment declaration cannot disagree silently.
"""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_grading import parse_ratio_spec
from stitchledger.errors import bad_transition, refused
from stitchledger.records import create_record, get_record, resolve_ref
from stitchledger.render import BoardResult, Payload, wrap_board_result
from stitchledger.specs import entity
from stitchledger.specs_more import PROCESSES
from stitchledger.store import Session, row_int


def finishing_progress(session: Session, po_id: int) -> BoardResult:
    """Per-process finished quantities against the order quantity."""
    finishing_progress_order = get_record(session, entity("purchase-order"), po_id)
    finishing_progress_rows = session.fetchall(
        "SELECT process, status, SUM(quantity) AS qty, SUM(defects) AS defects"
        " FROM finishing_entries WHERE po_id = ? GROUP BY process, status",
        (po_id,),
    )
    ordered = row_int(finishing_progress_order, "quantity")
    by_process: dict[str, dict[str, int]] = {}
    for row in finishing_progress_rows:
        bucket = by_process.setdefault(str(row["process"]), {"done": 0, "open": 0, "defects": 0})
        if row["status"] == "done":
            bucket["done"] += row_int(row, "qty")
        else:
            bucket["open"] += row_int(row, "qty")
        bucket["defects"] += row_int(row, "defects")
    result: list[Payload] = []
    for process in PROCESSES:
        bucket = by_process.get(process, {"done": 0, "open": 0, "defects": 0})
        done = bucket["done"]
        result.append(
            {
                "process": process,
                "done": done,
                "open": bucket["open"],
                "defects": bucket["defects"],
                "remaining": max(ordered - done, 0),
                "complete_pct": str(v.quantize(Decimal(done) * 100 / Decimal(ordered), "0.01"))
                if ordered
                else "0",
                "verdict": "complete"
                if done >= ordered
                else "in_progress"
                if done
                else "not_started",
            }
        )
    pack = next(row for row in result if row["process"] == "pack")
    return ("complete" if pack["verdict"] == "complete" else "in_progress"), {
        "po": finishing_progress_order["code"],
        "ordered": ordered,
        "rows": result,
    }


def carton_ratio_plan(
    session: Session, po_id: int, *, ratio_spec: str, pieces_per_carton: object
) -> BoardResult:
    """Cartons needed per size from the matrix and a size ratio check.

    The ratio spec is validated against the actual matrix proportions:
    a plan whose ratio disagrees with ordered sizes is reported with
    per-size variance instead of pretending the ratio packs the order.
    """
    carton_ratio_order = get_record(session, entity("purchase-order"), po_id)
    per_carton = v.positive_int(pieces_per_carton, "pieces_per_carton")
    ratios = dict(parse_ratio_spec(ratio_spec))
    matrix = session.fetchall(
        "SELECT size, SUM(quantity) AS qty FROM po_lines WHERE po_id = ?"
        " GROUP BY size ORDER BY size",
        (po_id,),
    )
    if not matrix:
        raise refused(
            "no_matrix", f"purchase order {carton_ratio_order['code']} has no size matrix"
        )
    ordered_total = sum(row_int(row, "qty") for row in matrix)
    ratio_total = sum(ratios.values())
    carton_ratio_rows: list[Payload] = []
    total_cartons = 0
    for line in matrix:
        size = str(line["size"])
        qty = row_int(line, "qty")
        carton_ratio_cartons = math.ceil(qty / per_carton)
        total_cartons += carton_ratio_cartons
        expected = (
            Decimal(ordered_total * ratios.get(size, 0)) / Decimal(ratio_total)
            if ratio_total
            else Decimal(0)
        )
        carton_ratio_rows.append(
            {
                "size": size,
                "ordered": qty,
                "ratio": ratios.get(size, 0),
                "ratio_expected": str(v.quantize(expected, "0.01")),
                "variance": str(v.quantize(Decimal(qty) - expected, "0.01")),
                "cartons": carton_ratio_cartons,
                "last_carton_pieces": qty - (carton_ratio_cartons - 1) * per_carton
                if carton_ratio_cartons
                else 0,
            }
        )
    unknown = sorted(set(ratios) - {str(row["size"]) for row in matrix})
    return ("ratio_mismatch" if unknown else "planned"), {
        "po": carton_ratio_order["code"],
        "ordered": ordered_total,
        "pieces_per_carton": per_carton,
        "total_cartons": total_cartons,
        "unknown_ratio_sizes": unknown,
        "rows": carton_ratio_rows,
    }


def shipment_cartons(session: Session, shipment_id: int) -> BoardResult:
    """The packing list: cartons linked to one shipment."""
    shipment = get_record(session, entity("shipment"), shipment_id)
    shipment_cartons_rows = session.fetchall(
        "SELECT c.code, c.colour, c.size_mix, c.quantity, c.status"
        " FROM shipment_cartons sc JOIN cartons c ON c.id = sc.carton_id"
        " WHERE sc.shipment_id = ? ORDER BY c.code",
        (shipment_id,),
    )
    linked = sum(row_int(row, "quantity") for row in shipment_cartons_rows)
    declared = row_int(shipment, "quantity")
    return ("complete" if linked == declared else "partial" if linked else "empty"), {
        "shipment": shipment["code"],
        "declared_quantity": declared,
        "linked_pieces": linked,
        "unlinked_pieces": declared - linked,
        "cartons": len(shipment_cartons_rows),
        "rows": shipment_cartons_rows,
    }


def link_shipment_cartons(
    session: Session, shipment_key: object, *, carton_codes: str, actor: str
) -> Payload:
    """Link packed cartons to a shipment and mark them shipped.

    Every carton must belong to the shipment's purchase order, be packed
    or labelled, and not already sit on another live shipment. The whole
    link is one transaction: a single bad carton refuses the batch with
    nothing linked, never a half-written packing list.
    """
    codes = [code.strip() for code in carton_codes.split(",") if code.strip()]
    if not codes:
        raise refused("no_cartons", "name at least one carton code to link")
    if len(set(codes)) != len(codes):
        raise refused("duplicate_carton", "carton list contains duplicates")
    with session.transaction():
        shipment = get_record(session, entity("shipment"), shipment_key)
        if shipment["status"] in {"delivered", "cancelled"}:
            raise bad_transition(f"shipment is {shipment['status']}; cartons link before delivery")
        link_shipment_cartons = []
        for code in codes:
            carton_id = resolve_ref(session, "cartons", code, "carton")
            carton = get_record(session, entity("carton"), carton_id)
            if row_int(carton, "po_id") != row_int(shipment, "po_id"):
                raise refused(
                    "carton_wrong_po",
                    f"carton {code} belongs to a different purchase order",
                    carton=code,
                )
            if carton["status"] not in {"packed", "labelled"}:
                raise refused(
                    "carton_not_packed",
                    f"carton {code} is {carton['status']}; only packed or labelled cartons ship",
                    carton=code,
                )
            existing = session.fetchone(
                "SELECT s.code AS shipment FROM shipment_cartons sc"
                " JOIN shipments s ON s.id = sc.shipment_id"
                " WHERE sc.carton_id = ? AND s.status != 'cancelled'",
                (carton_id,),
            )
            if existing is not None:
                raise refused(
                    "carton_already_linked",
                    f"carton {code} is already on shipment {existing['shipment']}",
                    carton=code,
                    shipment=existing["shipment"],
                )
            link_shipment_cartons.append(carton)
        current = wrap_board_result(shipment_cartons(session, row_int(shipment, "id")))
        adding = sum(row_int(carton, "quantity") for carton in link_shipment_cartons)
        if int(str(current["linked_pieces"])) + adding > row_int(shipment, "quantity"):
            raise refused(
                "cartons_exceed_shipment",
                f"linking {adding} pieces exceeds shipment quantity "
                f"{shipment['quantity']} with {current['linked_pieces']} already linked",
            )
        for carton in link_shipment_cartons:
            create_record(
                session,
                entity("shipment-carton"),
                {"shipment_id": row_int(shipment, "id"), "carton_id": row_int(carton, "id")},
            )
            session.update(
                "cartons",
                row_int(carton, "id"),
                {"status": "shipped"},
                action="carton.ship",
                expect={"status": str(carton["status"])},
            )
        return wrap_board_result(shipment_cartons(session, row_int(shipment, "id")))
