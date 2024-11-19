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
    total_closed = sum(row_int(entry, "closed_lots") for entry in workload_rows)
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
        weighted = sum(weights.get(severity, 1) * count for severity, count in counts.items())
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
    total_pieces = sum(int(str(entry["pieces"])) for entry in ageing_entries)
    over_month = sum(int(str(entry["pieces_over_month"])) for entry in ageing_entries)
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
            state = "ready"
        elif rejected:
            state = "rejected_unresolved"
        elif days_to_ship <= 14:
            state = "uninspected_urgent"
        else:
            state = "uninspected"
        readiness_entries.append(
            {
                "po": readiness_row["po"],
                "ship_date": readiness_row["ship_date"],
                "days_to_ship": days_to_ship,
                "accepted_finals": accepted,
                "rejected_finals": rejected,
                "open_finals": row_int(readiness_row, "open_finals"),
                "state": state,
            }
        )
    urgent = sum(
        1
        for entry in readiness_entries
        if entry["state"] in ("rejected_unresolved", "uninspected_urgent")
    )
    return {
        "as_of": as_of.isoformat(),
        "open_orders": len(readiness_entries),
        "urgent": urgent,
        "ready": sum(1 for entry in readiness_entries if entry["state"] == "ready"),
        "rows": readiness_entries,
        "verdict": "audit_not_ready" if urgent else "audit_ready",
    }


def shade_lot_fragmentation(session: Session, *, as_of: date) -> Payload:
    """Shade lots split across small inspected remainders, by fabric.

    Many small lots of one fabric cannot sew one order without shade
    breaks; fragmentation counts lots under a usable lay length and
    the metres stranded in them, against total inspected metres.
    """
    fragmentation_rows = session.fetchall(
        "SELECT fabric_code, colour, COUNT(*) AS lots,"
        " SUM(CAST(inspected_m AS REAL)) AS inspected_m,"
        " SUM(CASE WHEN CAST(inspected_m AS REAL) < 100 THEN 1 ELSE 0 END) AS small_lots,"
        " SUM(CASE WHEN CAST(inspected_m AS REAL) < 100"
        "     THEN CAST(inspected_m AS REAL) ELSE 0 END) AS stranded_m,"
        " MAX(CAST(inspected_m AS REAL)) AS largest_lot_m"
        " FROM fabric_rolls WHERE status NOT IN ('rejected', 'exhausted')"
        " AND CAST(inspected_m AS REAL) > 0"
        " GROUP BY fabric_code, colour, shade_lot"
        " ORDER BY fabric_code, colour, shade_lot",
        (),
    )
    by_fabric: dict[tuple[str, str], dict[str, Decimal]] = {}
    for fragmentation_row in fragmentation_rows:
        key = (row_text(fragmentation_row, "fabric_code"), row_text(fragmentation_row, "colour"))
        bucket = by_fabric.setdefault(
            key,
            {
                "lots": Decimal(0),
                "inspected": Decimal(0),
                "small": Decimal(0),
                "stranded": Decimal(0),
            },
        )
        bucket["lots"] += 1
        bucket["inspected"] += Decimal(str(fragmentation_row["inspected_m"] or 0))
        bucket["small"] += row_int(fragmentation_row, "small_lots")
        bucket["stranded"] += Decimal(str(fragmentation_row["stranded_m"] or 0))
    fragmentation_entries: list[Payload] = []
    for (fabric_code, colour), bucket in sorted(by_fabric.items()):
        fragmentation_entries.append(
            {
                "fabric_code": fabric_code,
                "colour": colour,
                "shade_lots": int(bucket["lots"]),
                "inspected_m": v.quantize(bucket["inspected"], "0.001"),
                "small_lots": int(bucket["small"]),
                "stranded_m": v.quantize(bucket["stranded"], "0.001"),
                "stranded_pct": v.quantize(bucket["stranded"] * 100 / bucket["inspected"])
                if bucket["inspected"]
                else None,
                "state": "fragmented" if bucket["small"] >= 3 else "consolidated",
            }
        )
    fragmented = sum(1 for entry in fragmentation_entries if entry["state"] == "fragmented")
    return {
        "as_of": as_of.isoformat(),
        "fabric_colours": len(fragmentation_entries),
        "fragmented": fragmented,
        "rows": fragmentation_entries,
        "verdict": "shade_fragmented" if fragmented else "shade_consolidated",
    }


def trim_cover_days(session: Session, *, as_of: date, daily_pieces: int = 1000) -> Payload:
    """Trim stock cover in days at a stated daily piece rate.

    Labels, buttons and thread stop sewing as surely as fabric;
    cover divides on-hand quantity by daily consumption per piece
    from the BOM, naming items under seven days before they halt a
    line mid-order.
    """
    if daily_pieces <= 0:
        raise unusable("out_of_range", "daily_pieces must be positive", field="daily_pieces")
    trim_rows = session.fetchall(
        "SELECT ts.item_code, SUM(ts.quantity) AS on_hand, ts.unit,"
        " (SELECT MAX(CAST(b.consumption AS REAL)) FROM bom_lines b"
        "   WHERE b.item_code = ts.item_code AND b.item_kind = 'trim') AS per_piece"
        " FROM trim_stock ts WHERE ts.status != 'exhausted'"
        " GROUP BY ts.item_code, ts.unit ORDER BY ts.item_code",
        (),
    )
    trim_entries: list[Payload] = []
    for trim_row in trim_rows:
        on_hand = row_int(trim_row, "on_hand")
        per_piece = Decimal(str(trim_row["per_piece"])) if trim_row["per_piece"] else None
        cover = (
            Decimal(on_hand) / (per_piece * daily_pieces) if per_piece and per_piece > 0 else None
        )
        trim_entries.append(
            {
                "item_code": trim_row["item_code"],
                "on_hand": on_hand,
                "unit": trim_row["unit"],
                "consumption_per_piece": v.quantize(per_piece, "0.0001") if per_piece else None,
                "cover_days": v.quantize(cover) if cover is not None else None,
                "state": "no_bom_rate"
                if cover is None
                else "cover_low"
                if cover < 7
                else "cover_ok",
            }
        )
    low = sum(1 for entry in trim_entries if entry["state"] == "cover_low")
    return {
        "as_of": as_of.isoformat(),
        "daily_pieces": daily_pieces,
        "trim_items": len(trim_entries),
        "cover_low": low,
        "rows": trim_entries,
        "verdict": "trim_cover_low" if low else "trim_cover_ok",
    }


def bundle_ageing_board(session: Session, *, as_of: date) -> Payload:
    """Open bundles by stage with pieces waiting over fourteen days.

    Bundle age is measured from creation because bundles carry no
    stage-entry timestamp; the board states that basis instead of
    inventing precision, and flags stages holding aged work.
    """
    bundle_rows = session.fetchall(
        "SELECT stage, COUNT(*) AS bundles, SUM(quantity) AS pieces,"
        " SUM(CASE WHEN julianday(?) - julianday(substr(created_at, 1, 10)) > 14"
        "     THEN quantity ELSE 0 END) AS aged_pieces,"
        " MIN(substr(created_at, 1, 10)) AS oldest_created"
        " FROM bundles WHERE status = 'open'"
        " GROUP BY stage ORDER BY pieces DESC, stage",
        (as_of.isoformat(),),
    )
    bundle_entries: list[Payload] = []
    for bundle_row in bundle_rows:
        aged = row_int(bundle_row, "aged_pieces")
        bundle_entries.append(
            {
                "stage": bundle_row["stage"],
                "bundles": row_int(bundle_row, "bundles"),
                "pieces": row_int(bundle_row, "pieces"),
                "aged_pieces": aged,
                "oldest_created": bundle_row["oldest_created"],
                "state": "aged_present" if aged else "moving",
            }
        )
    aged_total = sum(int(str(entry["aged_pieces"])) for entry in bundle_entries)
    return {
        "as_of": as_of.isoformat(),
        "stages": len(bundle_entries),
        "aged_pieces": aged_total,
        "rows": bundle_entries,
        "verdict": "bundles_aged" if aged_total else "bundles_moving",
    }


def sample_ageing_board(session: Session, *, as_of: date) -> Payload:
    """Samples awaiting buyer decision, aged against their due dates.

    A sample past due blocks PP approval and therefore cutting; the
    board groups sent samples by kind with overdue counts and the
    oldest due date, so merchandising chases the right buyer first.
    """
    sample_rows = session.fetchall(
        "SELECT kind, COUNT(*) AS awaiting,"
        " SUM(CASE WHEN due_date < ? THEN 1 ELSE 0 END) AS overdue,"
        " MIN(due_date) AS oldest_due, MAX(round_no) AS highest_round"
        " FROM samples WHERE status = 'sent'"
        " GROUP BY kind ORDER BY overdue DESC, kind",
        (as_of.isoformat(),),
    )
    sample_entries: list[Payload] = []
    for sample_row in sample_rows:
        overdue = row_int(sample_row, "overdue")
        sample_entries.append(
            {
                "kind": sample_row["kind"],
                "awaiting": row_int(sample_row, "awaiting"),
                "overdue": overdue,
                "oldest_due": sample_row["oldest_due"],
                "highest_round": row_int(sample_row, "highest_round"),
                "state": "overdue_present" if overdue else "within_due",
            }
        )
    overdue_total = sum(int(str(entry["overdue"])) for entry in sample_entries)
    return {
        "as_of": as_of.isoformat(),
        "sample_kinds": len(sample_entries),
        "overdue": overdue_total,
        "rows": sample_entries,
        "verdict": "samples_overdue" if overdue_total else "samples_current",
    }
