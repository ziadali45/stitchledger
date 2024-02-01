"""Production rules: bundle stage movement, line efficiency, WIP."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import refused
from stitchledger.records import get_record
from stitchledger.specs import entity
from stitchledger.specs_ops import STAGES
from stitchledger.store import Session


def move_bundle(
    session: Session, key: object, *, to_stage: str, actor: str
) -> dict[str, object]:
    """Advance a bundle exactly one stage; skipping stages is refused."""
    v.require_choice(to_stage, "to_stage", STAGES)
    with session.transaction():
        bundle = get_record(session, entity("bundle"), key)
        if bundle["status"] in {"shipped", "short"}:
            raise refused("bad_transition", f"bundle is {bundle['status']} and cannot move")
        current = STAGES.index(str(bundle["stage"]))
        target = STAGES.index(to_stage)
        if target != current + 1:
            raise refused(
                "stage_skip",
                f"bundle moves one stage at a time: {bundle['stage']} -> {STAGES[current + 1] if current + 1 < len(STAGES) else 'none'}",
                **{"from": bundle["stage"], "to": to_stage},
            )
        values: dict[str, str] = {"stage": to_stage}
        if to_stage == "shipped":
            values["status"] = "shipped"
        session.update(
            "bundles",
            int(bundle["id"]),  # type: ignore[arg-type]
            values,  # type: ignore[arg-type]
            actor=actor,
            action="bundle.move",
            expect={"stage": str(bundle["stage"])},
        )
        return get_record(session, entity("bundle"), int(bundle["id"]))  # type: ignore[arg-type]


def wip_by_stage(session: Session) -> dict[str, object]:
    rows = session.fetchall(
        "SELECT stage, COUNT(*) AS bundles, COALESCE(SUM(quantity), 0) AS pieces"
        " FROM bundles WHERE status IN ('open', 'rework', 'complete')"
        " GROUP BY stage"
    )
    by_stage = {str(r["stage"]): r for r in rows}
    out = [
        {
            "stage": stage,
            "bundles": int(by_stage[stage]["bundles"]) if stage in by_stage else 0,
            "pieces": int(by_stage[stage]["pieces"]) if stage in by_stage else 0,
        }
        for stage in STAGES
    ]
    return {"total_pieces": sum(int(r["pieces"]) for r in out), "rows": out}


def line_efficiency(
    session: Session, line_id: int, *, entry_date: date
) -> dict[str, object]:
    """One line-day: produced, DHU and efficiency against style SMV.

    Earned minutes use each PO's style SMV, aggregated in SQL by style so
    a mixed-style day is not credited at one blended rate.
    """
    line = get_record(session, entity("sewing-line"), line_id)
    rows = session.fetchall(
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
    produced = sum(int(r["produced"]) for r in rows)  # type: ignore[arg-type]
    defects = sum(int(r["defects"]) for r in rows)  # type: ignore[arg-type]
    earned = sum(
        (Decimal(int(r["produced"])) * Decimal(str(r["smv_minutes"])) for r in rows),  # type: ignore[arg-type]
        Decimal(0),
    )
    operators = max((int(r["operators"]) for r in rows), default=0)  # type: ignore[arg-type]
    attended = Decimal(operators) * Decimal(int(line["shift_minutes"]))  # type: ignore[arg-type]
    return {
        "line": line["code"],
        "date": entry_date.isoformat(),
        "produced": produced,
        "defects": defects,
        "dhu": str(v.quantize(Decimal(defects * 100) / produced)) if produced else "0",
        "earned_minutes": str(v.quantize(earned)),
        "attended_minutes": str(attended),
        "efficiency_pct": str(v.quantize(earned * 100 / attended)) if attended else "0",
        "rows": rows,
    }


def hourly_profile(
    session: Session, line_id: int, *, entry_date: date
) -> dict[str, object]:
    rows = session.fetchall(
        "SELECT hour, SUM(produced) AS produced, SUM(defects) AS defects"
        " FROM production_entries WHERE line_id = ? AND entry_date = ?"
        " GROUP BY hour ORDER BY hour",
        (line_id, entry_date.isoformat()),
    )
    peak = max(rows, key=lambda r: int(r["produced"]), default=None)  # type: ignore[arg-type]
    return {
        "line_id": line_id,
        "date": entry_date.isoformat(),
        "peak_hour": peak["hour"] if peak else None,
        "peak_produced": peak["produced"] if peak else 0,
        "rows": rows,
    }


def cut_reconciliation(session: Session, po_id: int) -> dict[str, object]:
    """Ordered vs planned vs bundled vs packed vs shipped for one PO."""
    po = get_record(session, entity("purchase-order"), po_id)
    row = session.fetchone(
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
    assert row is not None
    ordered = int(po["quantity"])  # type: ignore[arg-type]
    return {
        "po": po["code"],
        "ordered": ordered,
        "planned": int(row["planned"]),  # type: ignore[arg-type]
        "bundled": int(row["bundled"]),  # type: ignore[arg-type]
        "packed": int(row["packed"]),  # type: ignore[arg-type]
        "shipped": int(row["shipped"]),  # type: ignore[arg-type]
        "cut_variance": int(row["bundled"]) - ordered,  # type: ignore[arg-type]
        "ship_shortage": ordered - int(row["shipped"]),  # type: ignore[arg-type]
    }
