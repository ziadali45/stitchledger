"""Finishing progress, carton ratio planning and shipment-carton links.

Cartons reach ``shipped`` only by being linked to a shipment of the
same purchase order; the link is the packing list and the integrity
gate. A carton recorded against a stale matrix, packed past the order
quantity, or labelled without a weight cannot ship until it agrees
with the order again. Links change only while the shipment is booked:
once it is loaded the packing list is what physically left, so adding
or removing cartons after that would rewrite history.
"""

from __future__ import annotations

import math
from decimal import Decimal, InvalidOperation

from stitchledger import validate as v
from stitchledger.domain_grading import allocate_ratio, parse_ratio_spec
from stitchledger.errors import bad_transition, fail, refuse
from stitchledger.records import create_record, fetch_record
from stitchledger.render import BoardResult, Payload, wrap_board_result
from stitchledger.specs import entity
from stitchledger.specs_more import PROCESSES
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Row, Session, row_int, row_text


def finishing_progress(session: Session, po_id: int) -> BoardResult:
    """Per-process finished quantities against the order quantity."""
    finishing_progress_order = fetch_record(session, "purchase-order", po_id)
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
    carton_ratio_order = fetch_record(session, "purchase-order", po_id)
    per_carton = v.positive_int(pieces_per_carton, "pieces_per_carton")
    ratios = dict(parse_ratio_spec(ratio_spec))
    matrix = session.fetchall(
        "SELECT size, SUM(quantity) AS qty FROM po_lines WHERE po_id = ?"
        " GROUP BY size ORDER BY size",
        (po_id,),
    )
    if not matrix:
        refuse("no_matrix", f"purchase order {carton_ratio_order['code']} has no size matrix")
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
    shipment = fetch_record(session, "shipment", shipment_id)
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


def _marks(count: int) -> str:
    """Bound-parameter placeholders for one IN list, never values."""
    return ", ".join("?" for _ in range(count))


def _fetch_cartons(session: Session, codes: list[str]) -> list[Row]:
    """The named cartons in input order, fetched in one batch.

    A numeric code names an id and any other code names the business
    code, matching reference resolution elsewhere; a missing carton
    refuses with the same stable code that path uses.
    """
    marks = _marks(len(codes))
    rows = session.fetchall(
        declared_sql("SELECT * FROM cartons WHERE code IN (", marks, ") OR id IN (", marks, ")"),
        (*codes, *(int(code) if code.isdigit() else 0 for code in codes)),
    )
    by_code = {row_text(row, "code"): row for row in rows}
    by_id = {row_int(row, "id"): row for row in rows}
    cartons: list[Row] = []
    for code in codes:
        carton = by_id.get(int(code)) if code.isdigit() else by_code.get(code)
        if carton is None:
            refuse(
                "missing_reference", f"carton {code!r} does not exist in cartons", field="carton"
            )
        cartons.append(carton)
    return cartons


def _carton_links(session: Session, cartons: list[Row]) -> list[Row]:
    """Every shipment link the named cartons hold, in one batch."""
    ids = [row_int(carton, "id") for carton in cartons]
    return session.fetchall(
        declared_sql(
            "SELECT sc.carton_id, sc.shipment_id, s.code AS shipment,"
            " s.status AS shipment_status FROM shipment_cartons sc"
            " JOIN shipments s ON s.id = sc.shipment_id WHERE sc.carton_id IN (",
            _marks(len(ids)),
            ")",
        ),
        ids,
    )


def _parse_size_mix(carton: Row) -> dict[str, int]:
    """Pieces per size stated by a carton's size mix.

    Explicit counts (``S=25,M=50,L=25`` or ``S:25,M:50,L:25``) must sum
    to the carton quantity exactly. A single bare size (``M``) states
    the whole carton. The ratio form (``S:M:L 1:2:1``) states
    proportions rather than counts, so the shared largest-remainder
    allocator turns it into counts summing to the quantity; a mix
    naming sizes without counts or proportions states no distribution
    and refuses instead of guessing one.
    """
    code = row_text(carton, "code")
    text = row_text(carton, "size_mix").strip()
    quantity = row_int(carton, "quantity")

    def bad() -> None:
        refuse(
            "bad_size_mix",
            f"carton {code} size_mix {text!r} must state counts per size,"
            " one size, or sizes with a ratio",
            carton=code,
            size_mix=text,
        )

    parts = text.split()
    if len(parts) == 2 and all(":" in part for part in parts):
        sizes = parts[0].split(":")
        ratios = parts[1].split(":")
        if (
            len(sizes) != len(ratios)
            or len(set(sizes)) != len(sizes)
            or not all(sizes)
            or not all(ratio.isdigit() and int(ratio) for ratio in ratios)
        ):
            bad()
        return dict(zip(sizes, allocate_ratio(quantity, [int(r) for r in ratios]), strict=True))
    counts: dict[str, int] = {}
    for token in text.replace(",", " ").split():
        size, separator, stated = token.partition("=")
        if not separator:
            size, separator, stated = token.partition(":")
        if not size or size in counts or (separator and not stated.isdigit()):
            bad()
        if separator and int(stated) == 0:
            bad()
        counts[size] = int(stated) if separator else quantity
    if not counts:
        bad()
    stated_total = sum(counts.values())
    if stated_total != quantity:
        refuse(
            "carton_size_mix_sum",
            f"carton {code} size_mix counts sum to {stated_total}, not its quantity {quantity}",
            carton=code,
            size_mix=text,
            expected=quantity,
            actual=stated_total,
        )
    return counts


def _check_carton_integrity(carton: Row, matrix: dict[str, set[str]]) -> None:
    """One carton against its order's colour-size matrix and label.

    The matrix is keyed by colour because a size ordered in another
    colour does not make this carton shippable. A labelled carton
    carries a printed gross weight, so a missing or zero weight means
    the label and the carton disagree; packed cartons may still await
    weighing, which is why only the labelled state requires it.
    """
    code = row_text(carton, "code")
    colour = row_text(carton, "colour")
    if colour not in matrix:
        refuse(
            "carton_colour_not_in_matrix",
            f"carton {code} colour {colour!r} is not in the order matrix",
            carton=code,
            colour=colour,
        )
    for size in _parse_size_mix(carton):
        if size not in matrix[colour]:
            refuse(
                "carton_size_not_in_matrix",
                f"carton {code} size {size!r} is not ordered in colour {colour!r}",
                carton=code,
                colour=colour,
                size=size,
            )
    if carton["status"] == "labelled":
        stated = carton.get("gross_weight_kg")
        try:
            weight = Decimal(str(stated)) if stated not in (None, "") else Decimal(0)
        except InvalidOperation:
            fail(
                "bad_row_value",
                f"carton {code} gross_weight_kg is not a decimal",
                column="gross_weight_kg",
            )
        if weight <= 0:
            refuse(
                "carton_weight_required",
                f"carton {code} is labelled but has no gross weight",
                carton=code,
            )


def _unlink_cartons(
    session: Session, shipment: Row, cartons: list[Row], *, actor: str, reason: str
) -> Payload:
    """Remove cartons from a booked shipment's packing list.

    The carton returns to ``packed`` rather than its pre-link state,
    which the link does not record: it must pass the labelled-weight
    check again before shipping if it is labelled again. The reason
    rides on each carton transition and on one shipment-carton audit
    record naming the whole batch, inside the same transaction.
    """
    shipment_id = row_int(shipment, "id")
    linked_ids = {
        row_int(link, "carton_id")
        for link in _carton_links(session, cartons)
        if row_int(link, "shipment_id") == shipment_id
    }
    for carton in cartons:
        if row_int(carton, "id") not in linked_ids:
            refuse(
                "carton_not_linked",
                f"carton {carton['code']} is not on shipment {shipment['code']}",
                carton=carton["code"],
                shipment=shipment["code"],
            )
        if carton["status"] != "shipped":
            refuse(
                "carton_not_shipped",
                f"carton {carton['code']} is {carton['status']}, not shipped;"
                " its link cannot be removed here",
                carton=carton["code"],
            )
    ids = [row_int(carton, "id") for carton in cartons]
    session.execute(
        declared_sql(
            "DELETE FROM shipment_cartons WHERE shipment_id = ? AND carton_id IN (",
            _marks(len(ids)),
            ")",
        ),
        (shipment_id, *ids),
    )
    for carton in cartons:
        session.transition(
            "cartons",
            row_int(carton, "id"),
            "packed",
            action="carton.unlink",
            expect_status="shipped",
            actor=actor,
            detail=f"shipment {shipment['code']}: {reason}",
        )
    codes = [row_text(carton, "code") for carton in cartons]
    session.audit(
        actor,
        "shipment-carton.unlink",
        "shipment_cartons",
        shipment_id,
        f"shipment {shipment['code']} cartons {','.join(codes)}: {reason}",
    )
    result = wrap_board_result(shipment_cartons(session, shipment_id))
    result["unlinked"] = codes
    result["reason"] = reason
    return result


def link_shipment_cartons(
    session: Session,
    shipment_key: object,
    *,
    carton_codes: str,
    actor: str,
    unlink: bool = False,
    reason: str = "",
) -> Payload:
    """Link packed cartons to a shipment, or unlink them with a reason.

    Every carton must belong to the shipment's purchase order, be packed
    or labelled, not already sit on another live shipment, and agree
    with the order's colour-size matrix; labelled cartons must carry a
    gross weight, cumulative packed pieces must not exceed the order
    quantity, and linked pieces must not exceed the shipment quantity.
    The packing list changes only while the shipment is booked. The
    whole batch is one transaction: a single bad carton refuses it with
    nothing linked or unlinked, never a half-written packing list.
    """
    codes = [code.strip() for code in carton_codes.split(",") if code.strip()]
    if not codes:
        refuse("no_cartons", "name at least one carton code to link")
    if len(set(codes)) != len(codes):
        refuse("duplicate_carton", "carton list contains duplicates")
    if unlink:
        reason = v.require_text(reason, "reason")
    elif reason.strip():
        fail(
            "reason_without_unlink",
            "reason states why cartons unlink; pass unlink with it",
            field="reason",
        )
    with session.transaction():
        shipment = fetch_record(session, "shipment", shipment_key)
        if shipment["status"] != "booked":
            action = "unlink" if unlink else "link"
            raise bad_transition(
                f"shipment is {shipment['status']}; cartons {action} only while booked",
                **{"from": shipment["status"], "to": action},
            )
        cartons = _fetch_cartons(session, codes)
        if unlink:
            return _unlink_cartons(session, shipment, cartons, actor=actor, reason=reason)
        links = _carton_links(session, cartons)
        for carton in cartons:
            code = row_text(carton, "code")
            if row_int(carton, "po_id") != row_int(shipment, "po_id"):
                refuse(
                    "carton_wrong_po",
                    f"carton {code} belongs to a different purchase order",
                    carton=code,
                )
            if carton["status"] not in {"packed", "labelled"}:
                refuse(
                    "carton_not_packed",
                    f"carton {code} is {carton['status']}; only packed or labelled cartons ship",
                    carton=code,
                )
            existing = next(
                (
                    link
                    for link in links
                    if row_int(link, "carton_id") == row_int(carton, "id")
                    and link["shipment_status"] != "cancelled"
                ),
                None,
            )
            if existing is not None:
                refuse(
                    "carton_already_linked",
                    f"carton {code} is already on shipment {existing['shipment']}",
                    carton=code,
                    shipment=existing["shipment"],
                )
        matrix: dict[str, set[str]] = {}
        for line in session.fetchall(
            "SELECT colour, size FROM po_lines WHERE po_id = ?", (row_int(shipment, "po_id"),)
        ):
            matrix.setdefault(row_text(line, "colour"), set()).add(row_text(line, "size"))
        for carton in cartons:
            _check_carton_integrity(carton, matrix)
        current = wrap_board_result(shipment_cartons(session, row_int(shipment, "id")))
        adding = sum(row_int(carton, "quantity") for carton in cartons)
        if int(str(current["linked_pieces"])) + adding > row_int(shipment, "quantity"):
            refuse(
                "cartons_exceed_shipment",
                f"linking {adding} pieces exceeds shipment quantity "
                f"{shipment['quantity']} with {current['linked_pieces']} already linked",
            )
        # Cumulative packed counts every carton on the order, held
        # included: held pieces are still packed against it, and
        # excluding them would let overpacking hide behind a hold.
        # The shipment cap above is checked first because it is the
        # batch-specific refusal; this gate then stops any shipment
        # leaving while the order as a whole is overpacked.
        order = fetch_record(session, "purchase-order", row_int(shipment, "po_id"))
        packed = session.scalar_int(
            "SELECT COALESCE(SUM(quantity), 0) AS n FROM cartons WHERE po_id = ?",
            (row_int(shipment, "po_id"),),
        )
        if packed > row_int(order, "quantity"):
            refuse(
                "packed_exceeds_po",
                f"packed {packed} pieces exceed purchase order {order['code']}"
                f" quantity {order['quantity']}",
                po=order["code"],
                packed=packed,
                ordered=row_int(order, "quantity"),
            )
        for carton in cartons:
            create_record(
                session,
                entity("shipment-carton"),
                {"shipment_id": row_int(shipment, "id"), "carton_id": row_int(carton, "id")},
                internal=True,
            )
            session.transition(
                "cartons",
                row_int(carton, "id"),
                "shipped",
                action="carton.ship",
                expect_status=str(carton["status"]),
            )
        return wrap_board_result(shipment_cartons(session, row_int(shipment, "id")))
