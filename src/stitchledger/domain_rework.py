"""Rework backlog, first-pass yield and per-order defect profile.

Quality cost hides in rework queues: pieces opened for repair that age
past a fortnight are effectively lost to the shipment. The summary
buckets open rework by age and prices the scrap share of closed work.
First-pass yield reads closed inspections by kind — accepted lots over
inspected lots plus defects per hundred sampled — so inline quality is
visible before final audit. The defect profile breaks one order's
recorded defects down by category and severity with the top codes.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.records import get_record
from stitchledger.specs import entity
from stitchledger.store import Session, row_int

INSPECTION_KINDS = ("inline", "endline", "final", "fabric", "pre_shipment")
AGE_BUCKETS = ((7, "0_7_days"), (14, "8_14_days"), (30, "15_30_days"))


def _pct(part: int, whole: int) -> str:
    if whole <= 0:
        return "0.00"
    return str(v.quantize(Decimal(part * 100) / Decimal(whole)))


def rework_summary(session: Session, *, as_of: date) -> dict[str, object]:
    """Open rework aged into buckets, with scrap share of closed work."""
    rows = session.fetchall(
        "SELECT status, COUNT(*) AS orders, COALESCE(SUM(quantity), 0) AS pieces"
        " FROM rework_orders GROUP BY status"
    )
    by_status = {
        str(row["status"]): {"orders": row_int(row, "orders"), "pieces": row_int(row, "pieces")}
        for row in rows
    }
    open_rows = session.fetchall(
        "SELECT code, defect_code, quantity, opened_date, status FROM rework_orders"
        " WHERE status IN ('open', 'in_progress') ORDER BY opened_date, code"
    )
    buckets: dict[str, dict[str, int]] = {
        name: {"orders": 0, "pieces": 0} for _, name in AGE_BUCKETS
    }
    buckets["over_30_days"] = {"orders": 0, "pieces": 0}
    aged_pieces = 0
    oldest: list[dict[str, object]] = []
    for row in open_rows:
        opened = v.parse_date(row["opened_date"], "opened_date")
        age = max((as_of - opened).days, 0)
        name = next((label for limit, label in AGE_BUCKETS if age <= limit), "over_30_days")
        buckets[name]["orders"] += 1
        buckets[name]["pieces"] += row_int(row, "quantity")
        if age > 14:
            aged_pieces += row_int(row, "quantity")
        if len(oldest) < 10:
            oldest.append(
                {
                    "code": row["code"],
                    "defect_code": row["defect_code"],
                    "quantity": row_int(row, "quantity"),
                    "opened_date": opened.isoformat(),
                    "age_days": age,
                    "status": row["status"],
                }
            )
    done_pieces = by_status.get("done", {}).get("pieces", 0)
    scrapped_pieces = by_status.get("scrapped", {}).get("pieces", 0)
    open_pieces = sum(bucket["pieces"] for bucket in buckets.values())
    return {
        "as_of": as_of.isoformat(),
        "by_status": by_status,
        "open_pieces": open_pieces,
        "age_buckets": buckets,
        "aged_over_14d_pieces": aged_pieces,
        "scrap_share_pct": _pct(scrapped_pieces, done_pieces + scrapped_pieces),
        "oldest_open": oldest,
        "verdict": "aged_backlog" if aged_pieces else "current",
    }


def first_pass(session: Session, *, kind: object = "") -> dict[str, object]:
    """Accepted-lot yield and defect rate per closed inspection kind."""
    kind_text = v.optional_text(kind, "kind", max_len=30)
    if kind_text:
        v.require_choice(kind_text, "kind", INSPECTION_KINDS)
    rows = session.fetchall(
        "SELECT kind, COUNT(*) AS lots,"
        " SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) AS accepted,"
        " SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) AS rejected,"
        " COALESCE(SUM(sample_size), 0) AS sampled,"
        " COALESCE(SUM(defects_found), 0) AS defects"
        " FROM inspections WHERE status = 'closed'"
        " AND (? = '' OR kind = ?) GROUP BY kind ORDER BY kind",
        (kind_text, kind_text),
    )
    by_kind: list[dict[str, object]] = []
    lots = accepted = sampled = defects = 0
    for row in rows:
        row_lots = row_int(row, "lots")
        row_accepted = row_int(row, "accepted")
        row_sampled = row_int(row, "sampled")
        row_defects = row_int(row, "defects")
        lots += row_lots
        accepted += row_accepted
        sampled += row_sampled
        defects += row_defects
        by_kind.append(
            {
                "kind": row["kind"],
                "lots": row_lots,
                "accepted": row_accepted,
                "rejected": row_int(row, "rejected"),
                "sampled": row_sampled,
                "defects": row_defects,
                "first_pass_yield_pct": _pct(row_accepted, row_lots),
                "defects_per_hundred": _pct(row_defects, row_sampled),
            }
        )
    return {
        "kind_filter": kind_text,
        "lots": lots,
        "accepted": accepted,
        "sampled": sampled,
        "defects": defects,
        "first_pass_yield_pct": _pct(accepted, lots),
        "defects_per_hundred": _pct(defects, sampled),
        "by_kind": by_kind,
        "verdict": "no_closed_inspections" if lots == 0 else "measured",
    }


def defect_profile(session: Session, po_id: int) -> dict[str, object]:
    """One order's defects by category/severity with top defect codes."""
    po = get_record(session, entity("purchase-order"), po_id)
    rows = session.fetchall(
        "SELECT d.category, d.severity, COALESCE(SUM(d.count), 0) AS defects"
        " FROM defect_records d JOIN inspections i ON i.id = d.inspection_id"
        " WHERE i.po_id = ? GROUP BY d.category, d.severity"
        " ORDER BY d.category, d.severity",
        (po_id,),
    )
    total = sum(row_int(row, "defects") for row in rows)
    critical = sum(row_int(row, "defects") for row in rows if row["severity"] == "critical")
    by_category: dict[str, int] = {}
    for row in rows:
        category = str(row["category"])
        by_category[category] = by_category.get(category, 0) + row_int(row, "defects")
    top = session.fetchall(
        "SELECT d.defect_code, COALESCE(SUM(d.count), 0) AS defects"
        " FROM defect_records d JOIN inspections i ON i.id = d.inspection_id"
        " WHERE i.po_id = ? GROUP BY d.defect_code"
        " ORDER BY defects DESC, d.defect_code LIMIT 10",
        (po_id,),
    )
    return {
        "purchase_order": po["code"],
        "total_defects": total,
        "critical_defects": critical,
        "critical_share_pct": _pct(critical, total),
        "defects_per_thousand_pieces": _pct(total, row_int(po, "quantity") // 10)
        if row_int(po, "quantity") >= 10
        else "0.00",
        "by_category": [
            {"category": name, "defects": count, "share_pct": _pct(count, total)}
            for name, count in sorted(by_category.items(), key=lambda item: -item[1])
        ],
        "by_category_severity": [
            {
                "category": row["category"],
                "severity": row["severity"],
                "defects": row_int(row, "defects"),
            }
            for row in rows
        ],
        "top_defect_codes": [
            {"defect_code": row["defect_code"], "defects": row_int(row, "defects")} for row in top
        ],
        "verdict": "critical_present" if critical else "no_critical",
    }
