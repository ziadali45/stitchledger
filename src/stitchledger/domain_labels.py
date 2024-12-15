"""Barcode and label serial control: UPC check digits, serial ranges.

Two failure modes cost real money at a buyer warehouse: a UPC with a
wrong check digit that will not scan, and two label batches printing
the same carton serial. Registration therefore verifies (or computes)
the GS1 check digit before storing a UPC, and label allocation refuses
any serial range that overlaps a live batch with the same prefix.
Voided ranges free their serials again, which the audit report shows
as gaps rather than hiding them.
"""

from __future__ import annotations

import math

from stitchledger import validate as v
from stitchledger.errors import refused, unusable
from stitchledger.records import create_record, get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int

# Code 39 character set for label payload check characters.
CODE39 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-. $/+%"


def gs1_check_digit(body: str) -> int:
    """GS1 check digit for an 11-digit UPC-A body (weights 3,1,3,1...)."""
    if len(body) != 11 or not body.isdigit():
        raise unusable("bad_upc_body", "UPC body must be exactly 11 digits", field="upc")
    gs1_check_total = sum(
        int(digit) * (3 if index % 2 == 0 else 1) for index, digit in enumerate(body)
    )
    return (10 - gs1_check_total % 10) % 10


def validate_upc(upc: str) -> Payload:
    """Check a 12-digit UPC-A, naming the expected check digit."""
    text = v.require_text(upc, "upc", max_len=20)
    if len(text) != 12 or not text.isdigit():
        return {"upc": text, "valid": False, "reason": "not 12 digits", "verdict": "invalid"}
    expected = gs1_check_digit(text[:11])
    valid = expected == int(text[11])
    return {
        "upc": text,
        "valid": valid,
        "expected_check_digit": expected,
        "reason": "" if valid else f"check digit should be {expected}",
        "verdict": "valid" if valid else "invalid",
    }


def register_upc(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Register a UPC for one style/colour/size with verified check digit.

    Accepts an 11-digit body (check digit computed) or a full 12-digit
    UPC (check digit verified); anything else refuses before storage.
    """
    supplied = v.require_text(raw.pop("upc_input", ""), "upc_input", max_len=20)
    if len(supplied) == 11 and supplied.isdigit():
        upc = supplied + str(gs1_check_digit(supplied))
    elif len(supplied) == 12 and supplied.isdigit():
        check = validate_upc(supplied)
        if not check["valid"]:
            raise refused(
                "bad_check_digit",
                f"UPC check digit should be {check['expected_check_digit']}",
                expected_check_digit=check["expected_check_digit"],
            )
        upc = supplied
    else:
        raise unusable("bad_upc", "supply an 11-digit UPC body or full 12-digit UPC", field="upc")
    with session.transaction():
        clash = session.fetchone(
            "SELECT code FROM barcode_assignments WHERE upc = ? AND status = 'active'", (upc,)
        )
        if clash:
            raise refused("upc_in_use", f"UPC already assigned as {clash['code']}")
        record = create_record(
            session, entity("barcode-assignment"), {**raw, "upc": upc}, internal=True
        )
        record["check_digit"] = int(upc[11])
        return record


def _range_end(start: int, count: int) -> int:
    return start + count - 1


def allocate_labels(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Allocate a label serial range, refusing overlap with live batches."""
    prefix = v.require_text(raw.get("prefix"), "prefix", max_len=20).upper()
    start = v.positive_int(raw.get("start_serial"), "start_serial")
    allocate_labels_count = v.positive_int(raw.get("label_count"), "label_count")
    end = _range_end(start, allocate_labels_count)
    with session.transaction():
        clash = session.fetchone(
            "SELECT code, start_serial, label_count FROM label_batches"
            " WHERE prefix = ? AND status != 'void'"
            " AND start_serial <= ? AND start_serial + label_count - 1 >= ?"
            " ORDER BY start_serial LIMIT 1",
            (prefix, end, start),
        )
        if clash:
            clash_end = _range_end(row_int(clash, "start_serial"), row_int(clash, "label_count"))
            raise refused(
                "serial_overlap",
                f"range {start}-{end} overlaps batch {clash['code']}"
                f" ({clash['start_serial']}-{clash_end})",
                conflicting_batch=str(clash["code"]),
            )
        record = create_record(session, entity("label-batch"), {**raw, "prefix": prefix})
        record["end_serial"] = end
        record["first_payload"] = payload_text(prefix, start)
        record["last_payload"] = payload_text(prefix, end)
        return record


def payload_text(prefix: str, serial: int) -> str:
    """Printable label payload: prefix, zero-padded serial, Code 39 check."""
    body = f"{prefix}{serial:06d}"
    check = CODE39[sum(CODE39.index(char) for char in body if char in CODE39) % len(CODE39)]
    return f"{body}{check}"


def print_batch(session: Session, batch_id: int, *, actor: str) -> Payload:
    """Mark a batch printed and return its first/last payloads."""
    with session.transaction():
        batch = get_record(session, entity("label-batch"), batch_id)
        if batch["status"] != "issued":
            raise refused(
                "bad_transition", f"label batch is {batch['status']}; only issued can print"
            )
        session.update(
            "label_batches",
            batch_id,
            {"status": "printed"},
            action="label-batch.print",
            expect={"status": "issued"},
        )
        printed = get_record(session, entity("label-batch"), batch_id)
        start = row_int(batch, "start_serial")
        end = _range_end(start, row_int(batch, "label_count"))
        printed["first_payload"] = payload_text(str(batch["prefix"]), start)
        printed["last_payload"] = payload_text(str(batch["prefix"]), end)
        printed["verdict"] = "printed"
        return printed


def void_batch(session: Session, batch_id: int, *, reason: str, actor: str) -> Payload:
    """Void a batch, freeing its serial range for reallocation."""
    text = v.require_text(reason, "reason")
    with session.transaction():
        batch = get_record(session, entity("label-batch"), batch_id)
        if batch["status"] not in ("issued", "printed"):
            raise refused("bad_transition", f"label batch is {batch['status']}; cannot void")
        session.update(
            "label_batches",
            batch_id,
            {"status": "void", "void_reason": text},
            action="label-batch.void",
            expect={"status": str(batch["status"])},
        )
        voided = get_record(session, entity("label-batch"), batch_id)
        voided["verdict"] = "void"
        return voided


def label_payload(session: Session, batch_id: int, *, serial: int) -> Payload:
    """Payload for one serial, refusing serials outside the batch range."""
    batch = get_record(session, entity("label-batch"), batch_id)
    start = row_int(batch, "start_serial")
    end = _range_end(start, row_int(batch, "label_count"))
    if not start <= serial <= end:
        raise refused(
            "serial_out_of_range",
            f"serial {serial} outside batch range {start}-{end}",
            start_serial=start,
            end_serial=end,
        )
    return {
        "batch_code": batch["code"],
        "kind": batch["kind"],
        "serial": serial,
        "payload": payload_text(str(batch["prefix"]), serial),
        "status": batch["status"],
        "verdict": "in_range",
    }


def serial_audit(session: Session, *, prefix: str) -> Payload:
    """Serial ranges for one prefix with gaps between live batches."""
    wanted = v.require_text(prefix, "prefix", max_len=20).upper()
    serial_audit_rows = session.fetchall(
        "SELECT code, kind, start_serial, label_count, status FROM label_batches"
        " WHERE prefix = ? ORDER BY start_serial, id",
        (wanted,),
    )
    ranges: list[Payload] = []
    gaps: list[Payload] = []
    live_end = 0
    live_total = 0
    for row in serial_audit_rows:
        start = row_int(row, "start_serial")
        end = _range_end(start, row_int(row, "label_count"))
        ranges.append(
            {
                "code": row["code"],
                "kind": row["kind"],
                "start_serial": start,
                "end_serial": end,
                "status": row["status"],
            }
        )
        if row["status"] != "void":
            if live_end and start > live_end + 1:
                gaps.append({"from_serial": live_end + 1, "to_serial": start - 1})
            live_end = max(live_end, end)
            live_total += row_int(row, "label_count")
    return {
        "prefix": wanted,
        "ranges": ranges,
        "gaps": gaps,
        "live_labels": live_total,
        "verdict": "gaps" if gaps else "contiguous",
    }


def label_plan(session: Session, po_id: int, *, pieces_per_carton: int) -> Payload:
    """Labels an order needs by kind against live allocated batches."""
    per_carton = v.positive_int(pieces_per_carton, "pieces_per_carton")
    label_plan_order = get_record(session, entity("purchase-order"), po_id)
    label_plan_quantity = row_int(label_plan_order, "quantity")
    label_plan_cartons = math.ceil(label_plan_quantity / per_carton)
    needed = {
        "carton": label_plan_cartons,
        "piece": label_plan_quantity,
        "hangtag": label_plan_quantity,
        "poly_bag": label_plan_quantity,
    }
    label_rows = session.fetchall(
        "SELECT kind, SUM(label_count) AS allocated FROM label_batches"
        " WHERE po_id = ? AND status != 'void' GROUP BY kind",
        (po_id,),
    )
    allocated = {str(row["kind"]): row_int(row, "allocated") for row in label_rows}
    kinds = [
        {
            "kind": kind,
            "needed": label_plan_count,
            "allocated": allocated.get(kind, 0),
            "shortfall": max(label_plan_count - allocated.get(kind, 0), 0),
        }
        for kind, label_plan_count in needed.items()
    ]
    short = [row["kind"] for row in kinds if row_int(row, "shortfall") > 0]
    return {
        "po_code": label_plan_order["code"],
        "quantity": label_plan_quantity,
        "cartons": label_plan_cartons,
        "kinds": kinds,
        "short_kinds": short,
        "verdict": "short" if short else "covered",
    }


def validate_upc_command(session: Session, *, upc: str) -> Payload:
    """Validate a UPC from the CLI (session unused; pure check)."""
    del session
    return validate_upc(upc)
