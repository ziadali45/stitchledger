"""Quality boards: inspector load, severity mix and audit readiness.

Inspection capacity and defect severity decide whether quality is a
gate or a bottleneck. These boards aggregate the inspection and
defect ledgers in SQL and score in Python with stated thresholds.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import out_of_range
from stitchledger.render import Payload, board_payload
from stitchledger.store import Session, row_int, row_text


def inspector_workload_board(session: Session, *, as_of: date, days: int = 30) -> Payload:
    """Closed inspections and sample pieces per inspector, recent window.

    Workload imbalance hides in averages: one inspector closing most
    lots is a calibration and burnout risk, while open lots assigned
    to nobody wait. Share of closed lots names the concentration.
    """
    if not 7 <= days <= 180:
        raise out_of_range("days must be between 7 and 180", field="days")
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
    return board_payload(
        as_of,
        workload_entries,
        "inspector_concentrated" if top_share > Decimal("0.6") else "load_shared",
        days=days,
        inspectors=len(workload_entries),
        closed_lots=total_closed,
        open_lots=row_int(open_row, "open_lots") if open_row else 0,
    )


def defect_severity_mix(session: Session, *, as_of: date, days: int = 90) -> Payload:
    """Defect counts weighted by severity over the recent window.

    Critical defects weigh ten, major three, minor one, so a month of
    loose threads cannot outrank a single needle-fragment escape.
    The weighted share by category names where prevention pays first.
    """
    if not 7 <= days <= 365:
        raise out_of_range("days must be between 7 and 365", field="days")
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
    return board_payload(
        as_of,
        mix_entries,
        "critical_present" if critical_total else "no_critical",
        days=days,
        categories=len(mix_entries),
        critical_defects=critical_total,
        weighted_total=total_weighted,
    )


def rework_ageing_cost(session: Session, *, as_of: date, cost_cents_per_piece: int = 85) -> Payload:
    """Open rework pieces aged and priced at a stated piece cost.

    Rework queues age silently until shipment week; pricing the
    queue by defect code and age bucket turns it into a decision:
    staff the rework table now or pay air freight later.
    """
    if cost_cents_per_piece <= 0:
        raise out_of_range("cost_cents_per_piece must be positive", field="cost_cents_per_piece")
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
        rework_ageing_pieces = row_int(ageing_row, "pieces")
        ageing_entries.append(
            {
                "defect_code": ageing_row["defect_code"],
                "orders": row_int(ageing_row, "orders"),
                "pieces": rework_ageing_pieces,
                "oldest_opened": ageing_row["oldest_opened"],
                "pieces_over_month": row_int(ageing_row, "pieces_over_month"),
                "rework_cost_cents": rework_ageing_pieces * cost_cents_per_piece,
            }
        )
    total_pieces = sum(
        int(str(rework_ageing_entry["pieces"])) for rework_ageing_entry in ageing_entries
    )
    over_month = sum(
        int(str(rework_ageing_entry["pieces_over_month"])) for rework_ageing_entry in ageing_entries
    )
    return board_payload(
        as_of,
        ageing_entries,
        "rework_aged" if over_month else "rework_current",
        defect_codes=len(ageing_entries),
        open_pieces=total_pieces,
        pieces_over_month=over_month,
        total_rework_cost_cents=total_pieces * cost_cents_per_piece,
    )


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
    return board_payload(
        as_of,
        readiness_entries,
        "audit_not_ready" if urgent else "audit_ready",
        open_orders=len(readiness_entries),
        urgent=urgent,
        ready=sum(
            1 for final_audit_entry in readiness_entries if final_audit_entry["state"] == "ready"
        ),
    )


def defect_escape_board(session: Session, *, as_of: date, escape_threshold: str = "5") -> Payload:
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
    return board_payload(
        as_of,
        entries,
        verdict,
        escape_threshold=str(v.quantize(threshold)),
        open_orders=len(entries),
        escape_risk_orders=[entry["po"] for entry in risk],
        uninspected_packed_orders=[entry["po"] for entry in uninspected],
        total_expected_escapes=str(v.quantize(total_expected)),
        critical_defects=sum(row_int(row, "critical_defects") for row in escape_rows),
    )
