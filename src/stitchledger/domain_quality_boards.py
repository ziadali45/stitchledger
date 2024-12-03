"""Quality boards: inspector load, severity mix and audit readiness.

Inspection capacity and defect severity decide whether quality is a
gate or a bottleneck. These boards aggregate the inspection and
defect ledgers in SQL and score in Python with stated thresholds.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import unusable
from stitchledger.render import Payload
from stitchledger.store import Session, row_int, row_text


def inspector_workload_board(session: Session, *, as_of: date, days: int = 30) -> Payload:
    """Closed inspections and sample pieces per inspector, recent window.

    Workload imbalance hides in averages: one inspector closing most
    lots is a calibration and burnout risk, while open lots assigned
    to nobody wait. Share of closed lots names the concentration.
    """
    if not 7 <= days <= 180:
        raise unusable("out_of_range", "days must be between 7 and 180", field="days")
    workload_rows = session.fetchall(
        "SELECT CASE WHEN inspector = '' THEN 'unassigned' ELSE inspector END AS inspector,"
        " COUNT(*) AS closed_lots, SUM(sample_size) AS sample_pieces,"
        " SUM(defects_found) AS defects,"
        " SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) AS rejected_lots"
        " FROM inspections WHERE status = 'closed' AND inspected_date != ''"
        " AND inspected_date > date(?, ?) AND inspected_date <= ?"
        " GROUP BY inspector ORDER BY closed_lots DESC, inspector",
        (as_of.isoformat(), f"-{days} days", as_of.isoformat()),
    )
    open_row = session.fetchone(
        "SELECT COUNT(*) AS open_lots FROM inspections WHERE status = 'open'", ()
    )
    total_closed = sum(
        row_int(inspector_workload_entry, "closed_lots")
        for inspector_workload_entry in workload_rows
    )
    workload_entries: list[Payload] = []
    for workload_row in workload_rows:
        closed_lots = row_int(workload_row, "closed_lots")
        sample_pieces = row_int(workload_row, "sample_pieces")
        workload_entries.append(
            {
                "inspector": workload_row["inspector"],
                "closed_lots": closed_lots,
                "share_pct": v.percent_text(closed_lots, total_closed),
                "sample_pieces": sample_pieces,
                "defects_per_100_sampled": v.quantize(
                    Decimal(row_int(workload_row, "defects")) * 100 / sample_pieces
                )
                if sample_pieces
                else None,
                "rejected_lots": row_int(workload_row, "rejected_lots"),
            }
        )
    top_share = (
        Decimal(row_int(workload_rows[0], "closed_lots")) / total_closed
        if workload_rows and total_closed
        else Decimal(0)
    )
    return {
        "as_of": as_of.isoformat(),
        "days": days,
        "inspectors": len(workload_entries),
        "closed_lots": total_closed,
        "open_lots": row_int(open_row, "open_lots") if open_row else 0,
        "rows": workload_entries,
        "verdict": "inspector_concentrated" if top_share > Decimal("0.6") else "load_shared",
    }


def defect_severity_mix(session: Session, *, as_of: date, days: int = 90) -> Payload:
    """Defect counts weighted by severity over the recent window.

    Critical defects weigh ten, major three, minor one, so a month of
    loose threads cannot outrank a single needle-fragment escape.
    The weighted share by category names where prevention pays first.
    """
    if not 7 <= days <= 365:
        raise unusable("out_of_range", "days must be between 7 and 365", field="days")
    severity_rows = session.fetchall(
        "SELECT dr.category, dr.severity, SUM(dr.count) AS defects"
        " FROM defect_records dr JOIN inspections i ON i.id = dr.inspection_id"
        " WHERE i.inspected_date != '' AND i.inspected_date > date(?, ?)"
        " AND i.inspected_date <= ?"
        " GROUP BY dr.category, dr.severity ORDER BY dr.category, dr.severity",
        (as_of.isoformat(), f"-{days} days", as_of.isoformat()),
    )
    weights = {"critical": 10, "major": 3, "minor": 1}
    by_category: dict[str, dict[str, int]] = {}
    for severity_row in severity_rows:
        category = row_text(severity_row, "category")
        severity = row_text(severity_row, "severity")
        by_category.setdefault(category, {})[severity] = row_int(severity_row, "defects")
    mix_entries: list[Payload] = []
    total_weighted = 0
    for category in sorted(by_category):
        counts = by_category[category]
        weighted = sum(
            weights.get(severity, 1) * defect_severity_count
            for severity, defect_severity_count in counts.items()
        )
        total_weighted += weighted
        mix_entries.append(
            {
                "category": category,
                "critical": counts.get("critical", 0),
                "major": counts.get("major", 0),
                "minor": counts.get("minor", 0),
                "total_defects": sum(counts.values()),
                "weighted_score": weighted,
            }
        )
    for entry in mix_entries:
        entry["weighted_share_pct"] = v.percent_text(
            int(str(entry["weighted_score"])), total_weighted
        )
    mix_entries.sort(key=lambda entry: int(str(entry["weighted_score"])), reverse=True)
    critical_total = sum(int(str(entry["critical"])) for entry in mix_entries)
    return {
        "as_of": as_of.isoformat(),
        "days": days,
        "categories": len(mix_entries),
        "critical_defects": critical_total,
        "weighted_total": total_weighted,
        "rows": mix_entries,
        "verdict": "critical_present" if critical_total else "no_critical",
    }


def rework_ageing_cost(session: Session, *, as_of: date, cost_cents_per_piece: int = 85) -> Payload:
    """Open rework pieces aged and priced at a stated piece cost.

    Rework queues age silently until shipment week; pricing the
    queue by defect code and age bucket turns it into a decision:
    staff the rework table now or pay air freight later.
    """
    if cost_cents_per_piece <= 0:
        raise unusable(
            "out_of_range", "cost_cents_per_piece must be positive", field="cost_cents_per_piece"
        )
    ageing_rows = session.fetchall(
        "SELECT defect_code, COUNT(*) AS orders, SUM(quantity) AS pieces,"
        " MIN(opened_date) AS oldest_opened,"
        " SUM(CASE WHEN julianday(?) - julianday(opened_date) > 30 THEN quantity ELSE 0 END)"
        "   AS pieces_over_month"
        " FROM rework_orders WHERE status IN ('open', 'in_progress')"
        " GROUP BY defect_code ORDER BY pieces DESC, defect_code",
        (as_of.isoformat(),),
    )
    ageing_entries: list[Payload] = []
    for ageing_row in ageing_rows:
        pieces = row_int(ageing_row, "pieces")
        ageing_entries.append(
            {
                "defect_code": ageing_row["defect_code"],
                "orders": row_int(ageing_row, "orders"),
                "pieces": pieces,
                "oldest_opened": ageing_row["oldest_opened"],
                "pieces_over_month": row_int(ageing_row, "pieces_over_month"),
                "rework_cost_cents": pieces * cost_cents_per_piece,
            }
        )
    total_pieces = sum(
        int(str(rework_ageing_entry["pieces"])) for rework_ageing_entry in ageing_entries
    )
    over_month = sum(
        int(str(rework_ageing_entry["pieces_over_month"])) for rework_ageing_entry in ageing_entries
    )
    return {
        "as_of": as_of.isoformat(),
        "defect_codes": len(ageing_entries),
        "open_pieces": total_pieces,
        "pieces_over_month": over_month,
        "total_rework_cost_cents": total_pieces * cost_cents_per_piece,
        "rows": ageing_entries,
        "verdict": "rework_aged" if over_month else "rework_current",
    }


def final_audit_readiness(session: Session, *, as_of: date) -> Payload:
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
    return {
        "as_of": as_of.isoformat(),
        "open_orders": len(readiness_entries),
        "urgent": urgent,
        "ready": sum(
            1 for final_audit_entry in readiness_entries if final_audit_entry["state"] == "ready"
        ),
        "rows": readiness_entries,
        "verdict": "audit_not_ready" if urgent else "audit_ready",
    }
