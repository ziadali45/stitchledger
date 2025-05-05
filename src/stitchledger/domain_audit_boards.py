"""Audit boards: final-inspection readiness and defect escapes.

Shipment readiness is a different question from inspector load:
whether open orders have a closed, accepted final inspection and
what defect exposure the packed remainder carries. These boards
aggregate the inspection ledger by order for that decision."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import out_of_range
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int


def final_audit_readiness(session: Session, *, as_of: date) -> BoardResult:
    """Open orders by final-inspection state ahead of shipment.

    An order shipping inside fourteen days with no closed final
    inspection is not ready however complete sewing looks; rejected
    finals without a later pass are named separately from uninspected.
    """
    readiness_rows = session.fetchall(
        "SELECT po.code AS po, po.ship_date,"
        " CAST(julianday(po.ship_date) - julianday(?) AS INTEGER) AS days_to_ship,"
        " (SELECT COUNT(*) FROM inspections i WHERE i.po_id = po.id"
        "   AND i.kind = 'final' AND i.status = 'closed' AND i.result = 'accept')"
        "   AS accepted_finals,"
        " (SELECT COUNT(*) FROM inspections i WHERE i.po_id = po.id"
        "   AND i.kind = 'final' AND i.status = 'closed' AND i.result = 'reject')"
        "   AS rejected_finals,"
        " (SELECT COUNT(*) FROM inspections i WHERE i.po_id = po.id"
        "   AND i.kind = 'final' AND i.status = 'open') AS open_finals"
        " FROM purchase_orders po"
        " WHERE po.status IN ('confirmed', 'in_production')"
        " ORDER BY po.ship_date, po.code",
        (as_of.isoformat(),),
    )
    readiness_entries: list[Payload] = []
    for readiness_row in readiness_rows:
        accepted = row_int(readiness_row, "accepted_finals")
        rejected = row_int(readiness_row, "rejected_finals")
        days_to_ship = row_int(readiness_row, "days_to_ship")
        if accepted:
            final_audit_state = "ready"
        elif rejected:
            final_audit_state = "rejected_unresolved"
        elif days_to_ship <= 14:
            final_audit_state = "uninspected_urgent"
        else:
            final_audit_state = "uninspected"
        readiness_entries.append(
            {
                "po": readiness_row["po"],
                "ship_date": readiness_row["ship_date"],
                "days_to_ship": days_to_ship,
                "accepted_finals": accepted,
                "rejected_finals": rejected,
                "open_finals": row_int(readiness_row, "open_finals"),
                "state": final_audit_state,
            }
        )
    urgent = sum(
        1
        for final_audit_entry in readiness_entries
        if final_audit_entry["state"] in ("rejected_unresolved", "uninspected_urgent")
    )
    return (
        as_of,
        readiness_entries,
        "audit_not_ready" if urgent else "audit_ready",
        {
            "open_orders": len(readiness_entries),
            "urgent": urgent,
            "ready": sum(
                1
                for final_audit_entry in readiness_entries
                if final_audit_entry["state"] == "ready"
            ),
        },
    )


def defect_escape_board(
    session: Session, *, as_of: date, escape_threshold: str = "5"
) -> BoardResult:
    """Expected defect escapes in packed quantity, per open order.

    A final inspection samples; the packed remainder ships unsampled.
    Expected escapes apply the closed-final defect rate to packed
    pieces beyond the sampled count, so an accepted lot with defects
    in sample still carries a priced exposure instead of a clean
    verdict. Packed orders with no closed final sample are named
    separately: their exposure is unknown, not zero. Critical defect
    records on final inspections are counted alongside, because one
    critical escape outweighs the rate arithmetic. The estimate is
    stated as such: multiple finals pool their samples, and packed
    quantity excludes held cartons.
    """
    threshold = v.parse_decimal(escape_threshold, "escape_threshold")
    if threshold <= 0:
        raise out_of_range("escape_threshold must be positive", field="escape_threshold")
    escape_rows = session.fetchall(
        "SELECT po.code AS po, b.code AS buyer, po.ship_date,"
        " COALESCE((SELECT SUM(c.quantity) FROM cartons c"
        "   WHERE c.po_id = po.id AND c.status != 'held'), 0) AS packed,"
        " COALESCE((SELECT SUM(i.sample_size) FROM inspections i"
        "   WHERE i.po_id = po.id AND i.kind IN ('final', 'pre_shipment')"
        "   AND i.status = 'closed'), 0) AS sampled,"
        " COALESCE((SELECT SUM(i.defects_found) FROM inspections i"
        "   WHERE i.po_id = po.id AND i.kind IN ('final', 'pre_shipment')"
        "   AND i.status = 'closed'), 0) AS defects,"
        " COALESCE((SELECT SUM(d.count) FROM defect_records d"
        "   JOIN inspections i ON i.id = d.inspection_id"
        "   WHERE i.po_id = po.id AND i.kind IN ('final', 'pre_shipment')"
        "   AND d.severity = 'critical'), 0) AS critical_defects"
        " FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id"
        " WHERE po.status IN ('confirmed', 'in_production')"
        " ORDER BY po.ship_date, po.code",
        (),
    )
    entries: list[Payload] = []
    total_expected = Decimal(0)
    for escape_row in escape_rows:
        packed = row_int(escape_row, "packed")
        sampled = row_int(escape_row, "sampled")
        defects = row_int(escape_row, "defects")
        critical = row_int(escape_row, "critical_defects")
        unsampled = max(packed - sampled, 0)
        rate = Decimal(defects) / sampled if sampled else None
        expected = Decimal(unsampled) * rate if rate is not None else None
        if expected is not None:
            total_expected += expected
        if packed and not sampled:
            state = "uninspected_packed"
        elif expected is not None and expected >= threshold:
            state = "escape_risk"
        elif expected is not None and expected >= 1:
            state = "escape_watch"
        elif packed:
            state = "contained"
        else:
            state = "not_packed"
        entries.append(
            {
                "po": escape_row["po"],
                "buyer": escape_row["buyer"],
                "ship_date": escape_row["ship_date"],
                "packed": packed,
                "sampled": sampled,
                "defects_found": defects,
                "defect_rate_pct": v.quantize(rate * 100) if rate is not None else None,
                "unsampled_packed": unsampled,
                "expected_escapes": v.quantize(expected) if expected is not None else None,
                "critical_defects": critical,
                "state": state,
            }
        )
    entries.sort(
        key=lambda entry: (
            entry["expected_escapes"] is None,
            -Decimal(str(entry["expected_escapes"] or 0)),
            str(entry["po"]),
        )
    )
    risk = [entry for entry in entries if entry["state"] == "escape_risk"]
    uninspected = [entry for entry in entries if entry["state"] == "uninspected_packed"]
    watch = [entry for entry in entries if entry["state"] == "escape_watch"]
    verdict = (
        "escape_risk_present"
        if risk
        else "uninspected_packed_present"
        if uninspected
        else "escape_watch_present"
        if watch
        else "escapes_contained"
        if any(entry["packed"] for entry in entries)
        else "clear"
    )
    return (
        as_of,
        entries,
        verdict,
        {
            "escape_threshold": str(v.quantize(threshold)),
            "open_orders": len(entries),
            "escape_risk_orders": [entry["po"] for entry in risk],
            "uninspected_packed_orders": [entry["po"] for entry in uninspected],
            "total_expected_escapes": str(v.quantize(total_expected)),
            "critical_defects": sum(row_int(row, "critical_defects") for row in escape_rows),
        },
    )
