"""Quality rules: AQL inspection lifecycle and shipment release guard."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_quality import aql_plan
from stitchledger.errors import bad_transition, refused
from stitchledger.records import create_record, get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int


def open_inspection(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Open an inspection with sample/accept numbers from the AQL plan.

    Caller-supplied sample sizes are overridden by the declared plan so an
    inspector cannot shrink the sample to pass a lot.
    """
    lot_size = v.positive_int(raw.get("lot_size"), "lot_size")
    aql = str(raw.pop("aql", "") or session.get_setting("aql_default") or "2.5")
    plan = aql_plan(lot_size, aql)
    raw = {
        **raw,
        "sample_size": plan["sample_size"],
        "accept_no": plan["accept_no"],
        "reject_no": plan["reject_no"],
        "result": "pending",
        "status": "open",
    }
    with session.transaction():
        record = create_record(session, entity("inspection"), raw, internal=True)
        record["plan"] = plan
        return record


def record_result(
    session: Session,
    key: object,
    *,
    defects_found: int,
    inspector: str,
    inspected_date: object,
    actor: str,
) -> Payload:
    """Close an inspection: accept at or below Ac, reject at or above Re."""
    defects = v.nonnegative_int(defects_found, "defects_found")
    day = v.parse_date(inspected_date, "inspected_date").isoformat()
    with session.transaction():
        inspection = get_record(session, entity("inspection"), key)
        if inspection["status"] != "open":
            raise bad_transition(f"inspection is {inspection['status']}, not open")
        if defects > row_int(inspection, "sample_size"):
            raise refused(
                "defects_exceed_sample",
                "defects_found cannot exceed the inspected sample for piece defects",
            )
        result = "accept" if defects <= row_int(inspection, "accept_no") else "reject"
        session.update(
            "inspections",
            row_int(inspection, "id"),
            {
                "defects_found": defects,
                "result": result,
                "inspector": v.require_text(inspector, "inspector"),
                "inspected_date": day,
                "status": "closed",
            },
            action="inspection.result",
            expect={"status": "open"},
        )
        closed = get_record(session, entity("inspection"), row_int(inspection, "id"))
        closed["verdict"] = result
        return closed


def shipment_release_check(session: Session, po_id: int) -> Payload:
    """A PO may ship only with a closed, accepted final/pre-shipment audit."""
    shipment_release_check_rows = session.fetchall(
        "SELECT code, kind, result, status FROM inspections"
        " WHERE po_id = ? AND kind IN ('final', 'pre_shipment') ORDER BY id",
        (po_id,),
    )
    accepted = [
        r
        for r in shipment_release_check_rows
        if r["status"] == "closed" and r["result"] == "accept"
    ]
    rejected = [
        r
        for r in shipment_release_check_rows
        if r["status"] == "closed" and r["result"] == "reject"
    ]
    # The latest closed audit decides: a re-inspection pass after a reject
    # releases the lot, a later reject blocks it again.
    closed = [r for r in shipment_release_check_rows if r["status"] == "closed"]
    latest = closed[-1] if closed else None
    releasable = bool(latest and latest["result"] == "accept")
    return {
        "po_id": po_id,
        "releasable": releasable,
        "accepted_audits": len(accepted),
        "rejected_audits": len(rejected),
        "latest_audit": latest["code"] if latest else None,
        "latest_result": latest["result"] if latest else None,
    }


def require_releasable(session: Session, po_id: int) -> Payload:
    check = shipment_release_check(session, po_id)
    if not check["releasable"]:
        raise refused(
            "aql_reject",
            "shipment blocked: no accepted final audit is the latest closed inspection",
            **{k: val for k, val in check.items() if k != "po_id"},
        )
    return check


def defect_pareto(session: Session, po_id: int | None = None) -> Payload:
    """Defect counts by code with cumulative share, set-based."""
    defect_pareto_rows = session.fetchall(
        "SELECT d.defect_code AS defect_code, d.category AS category,"
        " SUM(d.count) AS total FROM defect_records d"
        " JOIN inspections i ON i.id = d.inspection_id"
        " WHERE (? IS NULL OR i.po_id = ?)"
        " GROUP BY d.defect_code, d.category ORDER BY total DESC, d.defect_code",
        (po_id, po_id),
    )
    grand = sum(row_int(r, "total") for r in defect_pareto_rows)
    cumulative = 0
    out = []
    for row in defect_pareto_rows:
        cumulative += row_int(row, "total")
        out.append(
            {
                **row,
                "share_pct": str(v.quantize(Decimal(row_int(row, "total") * 100) / grand))
                if grand
                else "0",
                "cumulative_pct": str(v.quantize(Decimal(cumulative * 100) / grand))
                if grand
                else "0",
            }
        )
    return {"total_defects": grand, "rows": out}
