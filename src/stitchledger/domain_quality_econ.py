"""Cost of quality: rework, scrap, inspection and penalty in one number.

Quality failures are paid four times — rework labour, scrapped
garments, extra inspection lots and buyer penalty — but each lands in
a different ledger, so none of them looks decisive alone. This module
prices all four at stated rates, weights defect cost by severity, and
scores audit readiness per order from the signals a buyer auditor
actually checks: latest final result, inline pass rate, open critical
fit comments and rework still sitting in the queue.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import domain_dispatch as dd
from stitchledger import validate as v
from stitchledger.records import get_record
from stitchledger.render import BoardResult, Payload, verdict_payload
from stitchledger.specs import entity
from stitchledger.store import Session, require_row, row_int

SEVERITY_WEIGHT = {"critical": 5, "major": 2, "minor": 1}


def _rate(value: int, name: str) -> int:
    return v.require_range(v.parse_int(value, name), name, 0, 10_000_000)


def cost_of_quality(
    session: Session,
    *,
    as_of: date,
    rework_cents_per_piece: int,
    scrap_cents_per_piece: int,
    inspection_cents_per_lot: int,
) -> Payload:
    """Total quality cost at stated rates, per produced piece."""
    rates = (
        _rate(rework_cents_per_piece, "rework_cents_per_piece"),
        _rate(scrap_cents_per_piece, "scrap_cents_per_piece"),
        _rate(inspection_cents_per_lot, "inspection_cents_per_lot"),
    )
    row = session.fetchone(
        "SELECT"  # noqa: S608
        " COALESCE((SELECT SUM(quantity) FROM rework_orders"
        "   WHERE status IN ('open', 'in_progress', 'done')), 0) AS rework_pieces,"
        " COALESCE((SELECT SUM(quantity) FROM rework_orders"
        "   WHERE status = 'scrapped'), 0) AS scrap_pieces,"
        " COALESCE((SELECT COUNT(*) FROM inspections WHERE status = 'closed'), 0)"
        "   AS inspection_lots,"
        " COALESCE((SELECT SUM(amount_cents) FROM penalty_accruals"
        "   WHERE status IN ('accrued', 'invoiced')), 0) AS penalty_cents,"
        " COALESCE((SELECT SUM(produced) FROM production_entries), 0) AS produced,"
        + dd.ORDER_VALUE_SUBQUERY +
        "   WHERE status != 'cancelled'), 0) AS revenue_cents"
    )
    row = require_row(row, "aggregate")
    parts = {
        "rework_cents": row_int(row, "rework_pieces") * rates[0],
        "scrap_cents": row_int(row, "scrap_pieces") * rates[1],
        "inspection_cents": row_int(row, "inspection_lots") * rates[2],
        "penalty_cents": row_int(row, "penalty_cents"),
    }
    cost_of_total = sum(parts.values())
    produced = row_int(row, "produced")
    revenue = row_int(row, "revenue_cents")
    return verdict_payload(
        "over_budget" if revenue and cost_of_total * 20 > revenue else "within_budget",
        as_of=as_of.isoformat(),
        rework_pieces=row_int(row, "rework_pieces"),
        scrap_pieces=row_int(row, "scrap_pieces"),
        inspection_lots=row_int(row, "inspection_lots"),
        produced_pieces=produced,
        **parts,
        total_cents=cost_of_total,
        total_usd=v.format_money(cost_of_total),
        per_produced_piece_cents=v.quantize(Decimal(cost_of_total) / produced, "0.01")
        if produced
        else Decimal(0),
        share_of_revenue_pct=v.percent_text(cost_of_total, revenue),
        largest_part=max(parts, key=lambda key: parts[key]) if cost_of_total else None,
    )


def defect_cost(session: Session, *, cost_cents_per_defect: int) -> BoardResult:
    """Defect cost by category, severity-weighted.

    A critical defect costs five minor ones in rework and buyer risk;
    weighting stops a pile of minor appearance defects hiding the few
    criticals that fail audits.
    """
    defect_cost_rate = _rate(cost_cents_per_defect, "cost_cents_per_defect")
    defect_cost_rows = session.fetchall(
        "SELECT category, severity, SUM(count) AS defects FROM defect_records"
        " GROUP BY category, severity ORDER BY category, severity"
    )
    categories: dict[str, dict[str, object]] = {}
    for row in defect_cost_rows:
        category = str(row["category"])
        entry = categories.setdefault(
            category, {"category": category, "defects": 0, "weighted": 0, "cost_cents": 0}
        )
        defects = row_int(row, "defects")
        weighted = defects * SEVERITY_WEIGHT.get(str(row["severity"]), 1)
        entry["defects"] = row_int(entry, "defects") + defects
        entry["weighted"] = row_int(entry, "weighted") + weighted
        entry["cost_cents"] = row_int(entry, "cost_cents") + weighted * defect_cost_rate
    ranked = sorted(categories.values(), key=lambda entry: -row_int(entry, "cost_cents"))
    defect_cost_total = sum(row_int(entry, "cost_cents") for entry in ranked)
    for entry in ranked:
        entry["share_pct"] = v.percent_text(row_int(entry, "cost_cents"), defect_cost_total)
    return ("costed" if ranked else "no_defects"), {
        "rows": ranked,
        "total_cents": defect_cost_total,
        "total_usd": v.format_money(defect_cost_total),
        "top_category": ranked[0]["category"] if ranked else None,
    }


def audit_readiness(session: Session, po_id: int) -> BoardResult:
    """Buyer-audit readiness score for an order from live quality signals.

    Scoring is explicit: latest final audit accepted 40, inline/endline
    pass rate up to 30, no open critical fit comments 15, rework queue
    under 1% of quantity 15. Every component is stated so the score
    can be argued with, not just quoted.
    """
    audit_readiness_order = get_record(session, entity("purchase-order"), po_id)
    row = session.fetchone(
        "SELECT"
        " (SELECT result FROM inspections WHERE po_id = ?"
        "   AND kind IN ('final', 'pre_shipment') AND status = 'closed'"
        "   ORDER BY inspected_date DESC, id DESC LIMIT 1) AS final_result,"
        " COALESCE((SELECT COUNT(*) FROM inspections WHERE po_id = ?"
        "   AND kind IN ('inline', 'endline') AND status = 'closed'), 0) AS inline_lots,"
        " COALESCE((SELECT COUNT(*) FROM inspections WHERE po_id = ?"
        "   AND kind IN ('inline', 'endline') AND status = 'closed'"
        "   AND result = 'accept'), 0) AS inline_accepted,"
        " COALESCE((SELECT COUNT(*) FROM fit_comments fc"
        "   JOIN samples s ON s.id = fc.sample_id"
        "   WHERE s.style_id = ? AND fc.severity = 'critical'"
        "   AND fc.status != 'verified'), 0) AS critical_open,"
        " COALESCE((SELECT SUM(r.quantity) FROM rework_orders r"
        "   JOIN bundles b ON b.id = r.bundle_id"
        "   JOIN cut_plans cp ON cp.id = b.cut_plan_id"
        "   WHERE cp.po_id = ? AND r.status IN ('open', 'in_progress')), 0)"
        "   AS rework_open_pieces",
        (po_id, po_id, po_id, row_int(audit_readiness_order, "style_id"), po_id),
    )
    row = require_row(row, "aggregate")
    audit_readiness_quantity = row_int(audit_readiness_order, "quantity")
    inline_lots = row_int(row, "inline_lots")
    inline_rate = (
        Decimal(row_int(row, "inline_accepted")) / inline_lots if inline_lots else Decimal(0)
    )
    rework_open = row_int(row, "rework_open_pieces")
    components = {
        "final_audit": 40 if row["final_result"] == "accept" else 0,
        "inline_pass_rate": int(inline_rate * 30),
        "critical_comments": 15 if row_int(row, "critical_open") == 0 else 0,
        "rework_queue": 15
        if audit_readiness_quantity and rework_open * 100 <= audit_readiness_quantity
        else 0,
    }
    audit_readiness_score = sum(components.values())
    return (
        "ready"
        if audit_readiness_score >= 85
        else "at_risk"
        if audit_readiness_score >= 55
        else "not_ready"
    ), {
        "po_code": audit_readiness_order["code"],
        "score": audit_readiness_score,
        "components": components,
        "final_result": row["final_result"] or "none",
        "inline_lots": inline_lots,
        "inline_accepted": row_int(row, "inline_accepted"),
        "critical_open": row_int(row, "critical_open"),
        "rework_open_pieces": rework_open,
    }
