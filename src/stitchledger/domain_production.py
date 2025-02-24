"""Production rules: bundle stage movement, line efficiency, WIP."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import bad_transition, refused, unusable
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.specs_ops import STAGES
from stitchledger.store import Session, row_decimal, row_int, row_text


def move_bundle(session: Session, key: object, *, to_stage: str, actor: str) -> Payload:
    """Advance a bundle exactly one stage; skipping stages is refused."""
    v.require_choice(to_stage, "to_stage", STAGES)
    with session.transaction():
        bundle = get_record(session, entity("bundle"), key)
        if bundle["status"] in {"shipped", "short"}:
            raise bad_transition(f"bundle is {bundle['status']} and cannot move")
        current = STAGES.index(str(bundle["stage"]))
        target = STAGES.index(to_stage)
        if target != current + 1:
            next_stage = STAGES[current + 1] if current + 1 < len(STAGES) else "none"
            raise refused(
                "stage_skip",
                f"bundle moves one stage at a time: {bundle['stage']} -> {next_stage}",
                **{"from": bundle["stage"], "to": to_stage},
            )
        values: dict[str, str | int | None] = {"stage": to_stage}
        if to_stage == "shipped":
            values["status"] = "shipped"
        session.update(
            "bundles",
            row_int(bundle, "id"),
            values,
            action="bundle.move",
            expect={"stage": row_text(bundle, "stage")},
        )
        return get_record(session, entity("bundle"), row_int(bundle, "id"))


def wip_by_stage(session: Session) -> Payload:
    wip_by_stage_rows = session.fetchall(
        "SELECT stage, COUNT(*) AS bundles, COALESCE(SUM(quantity), 0) AS pieces"
        " FROM bundles WHERE status IN ('open', 'rework', 'complete')"
        " GROUP BY stage"
    )
    by_stage = {str(r["stage"]): r for r in wip_by_stage_rows}
    out = [
        {
            "stage": stage,
            "bundles": row_int(by_stage[stage], "bundles") if stage in by_stage else 0,
            "pieces": row_int(by_stage[stage], "pieces") if stage in by_stage else 0,
        }
        for stage in STAGES
    ]
    return {"total_pieces": sum(row_int(r, "pieces") for r in out), "rows": out}


def line_efficiency(session: Session, line_id: int, *, entry_date: date) -> Payload:
    """One line-day: produced, DHU and efficiency against style SMV.

    Earned minutes use each PO's style SMV, aggregated in SQL by style so
    a mixed-style day is not credited at one blended rate.
    """
    line = get_record(session, entity("sewing-line"), line_id)
    line_efficiency_rows = session.fetchall(
        "SELECT pe.po_id, po.code AS po_code, st.smv_minutes,"
        " SUM(pe.produced) AS produced, SUM(pe.defects) AS defects,"
        " MAX(pe.operators_present) AS operators"
        " FROM production_entries pe"
        " JOIN purchase_orders po ON po.id = pe.po_id"
        " JOIN styles st ON st.id = po.style_id"
        " WHERE pe.line_id = ? AND pe.entry_date = ?"
        " GROUP BY pe.po_id, po.code, st.smv_minutes ORDER BY po.code",
        (line_id, entry_date.isoformat()),
    )
    produced = sum(row_int(r, "produced") for r in line_efficiency_rows)
    defects = sum(row_int(r, "defects") for r in line_efficiency_rows)
    earned = sum(
        (
            Decimal(row_int(r, "produced")) * row_decimal(r, "smv_minutes")
            for r in line_efficiency_rows
        ),
        Decimal(0),
    )
    line_efficiency_operators = max(
        (row_int(r, "operators") for r in line_efficiency_rows), default=0
    )
    attended = Decimal(line_efficiency_operators) * Decimal(row_int(line, "shift_minutes"))
    return {
        "line": line["code"],
        "date": entry_date.isoformat(),
        "produced": produced,
        "defects": defects,
        "dhu": str(v.quantize(Decimal(defects * 100) / produced)) if produced else "0",
        "earned_minutes": str(v.quantize(earned)),
        "attended_minutes": str(attended),
        "efficiency_pct": str(v.quantize(earned * 100 / attended)) if attended else "0",
        "rows": line_efficiency_rows,
    }


def hourly_profile(session: Session, line_id: int, *, entry_date: date) -> Payload:
    hourly_rows = session.fetchall(
        "SELECT hour, SUM(produced) AS produced, SUM(defects) AS defects"
        " FROM production_entries WHERE line_id = ? AND entry_date = ?"
        " GROUP BY hour ORDER BY hour",
        (line_id, entry_date.isoformat()),
    )
    peak = max(hourly_rows, key=lambda r: row_int(r, "produced"), default=None)
    return {
        "line_id": line_id,
        "date": entry_date.isoformat(),
        "peak_hour": peak["hour"] if peak else None,
        "peak_produced": peak["produced"] if peak else 0,
        "rows": hourly_rows,
    }


def cut_reconciliation(session: Session, po_id: int) -> Payload:
    """Ordered vs planned vs bundled vs packed vs shipped for one PO."""
    cut_reconciliation_order = get_record(session, entity("purchase-order"), po_id)
    cut_reconciliation_row = session.fetchone(
        "SELECT"
        " COALESCE((SELECT SUM(planned_qty) FROM cut_plans WHERE po_id = ?"
        "   AND status != 'cancelled'), 0) AS planned,"
        " COALESCE((SELECT SUM(b.quantity) FROM bundles b"
        "   JOIN cut_plans cp ON cp.id = b.cut_plan_id WHERE cp.po_id = ?), 0) AS bundled,"
        " COALESCE((SELECT SUM(quantity) FROM cartons WHERE po_id = ?"
        "   AND status != 'held'), 0) AS packed,"
        " COALESCE((SELECT SUM(quantity) FROM shipments WHERE po_id = ?"
        "   AND status IN ('loaded','in_transit','delivered')), 0) AS shipped",
        (po_id, po_id, po_id, po_id),
    )
    if cut_reconciliation_row is None:  # aggregate SELECT always yields one row
        raise unusable("db_corrupt", "aggregate query returned no row")
    ordered = row_int(cut_reconciliation_order, "quantity")
    return {
        "po": cut_reconciliation_order["code"],
        "ordered": ordered,
        "planned": row_int(cut_reconciliation_row, "planned"),
        "bundled": row_int(cut_reconciliation_row, "bundled"),
        "packed": row_int(cut_reconciliation_row, "packed"),
        "shipped": row_int(cut_reconciliation_row, "shipped"),
        "cut_variance": row_int(cut_reconciliation_row, "bundled") - ordered,
        "ship_shortage": ordered - row_int(cut_reconciliation_row, "shipped"),
    }
