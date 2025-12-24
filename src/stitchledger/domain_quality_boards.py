"""Quality boards: inspector load, severity mix and audit readiness.

Inspection capacity and defect severity decide whether quality is a
gate or a bottleneck. These boards aggregate the inspection and
defect ledgers in SQL with stated thresholds.
"""

from __future__ import annotations

from datetime import date

from stitchledger.boards import board
from stitchledger.errors import out_of_range
from stitchledger.store import Session


@board(
    "SELECT CASE WHEN inspector = '' THEN 'unassigned' ELSE inspector END"
    "   AS inspector,"
    " COUNT(*) AS closed_lots, SUM(sample_size) AS sample_pieces,"
    " SUM(defects_found) AS defects,"
    " SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) AS rejected_lots"
    " FROM inspections WHERE status = 'closed' AND inspected_date != ''"
    " AND inspected_date > date(?, ?) AND inspected_date <= ?"
    " GROUP BY inspector ORDER BY closed_lots DESC, inspector",
    "inspector; closed_lots;"
    " share_pct=pct_text(closed_lots, total_closed_lots); sample_pieces;"
    " defects_per_100_sampled=q(defects * 100 / sample_pieces)"
    "   if sample_pieces else None;"
    " rejected_lots",
    "'inspector_concentrated' if entries"
    " and max(vals('closed_lots')) * 5 > total('closed_lots') * 3"
    " else 'load_shared'",
    "days=days; inspectors=len(entries); closed_lots=total('closed_lots');"
    " open_lots=open_lots",
    params=("as_of", "window_modifier", "as_of"),
)
def inspector_workload_board(
    session: Session, *, as_of: date, days: int = 30
) -> dict[str, object]:
    """Closed inspections and sample pieces per inspector, recent window.

    Workload imbalance hides in averages: one inspector closing most
    lots is a calibration and burnout risk, while open lots assigned
    to nobody wait. Share of closed lots names the concentration.
    """
    if not 7 <= days <= 180:
        raise out_of_range("days must be between 7 and 180", field="days")
    open_row = session.fetchone(
        "SELECT COUNT(*) AS open_lots FROM inspections WHERE status = 'open'", ()
    )
    return {
        "window_modifier": f"-{days} days",
        "open_lots": open_row["open_lots"] if open_row else 0,
    }


@board(
    "SELECT dr.category,"
    " SUM(CASE WHEN dr.severity = 'critical' THEN dr.count ELSE 0 END)"
    "   AS critical,"
    " SUM(CASE WHEN dr.severity = 'major' THEN dr.count ELSE 0 END) AS major,"
    " SUM(CASE WHEN dr.severity = 'minor' THEN dr.count ELSE 0 END) AS minor,"
    " SUM(dr.count) AS total_defects,"
    " SUM(dr.count * CASE dr.severity WHEN 'critical' THEN 10"
    "     WHEN 'major' THEN 3 ELSE 1 END) AS weighted_score"
    " FROM defect_records dr JOIN inspections i ON i.id = dr.inspection_id"
    " WHERE i.inspected_date != '' AND i.inspected_date > date(?, ?)"
    " AND i.inspected_date <= ?"
    " GROUP BY dr.category ORDER BY weighted_score DESC, dr.category",
    "category; critical; major; minor; total_defects; weighted_score;"
    " weighted_share_pct=pct_text(weighted_score, total_weighted_score)",
    "'critical_present' if total('critical') else 'no_critical'",
    "days=days; categories=len(entries);"
    " critical_defects=total('critical');"
    " weighted_total=total('weighted_score')",
    params=("as_of", "window_modifier", "as_of"),
)
def defect_severity_mix(
    session: Session, *, as_of: date, days: int = 90
) -> dict[str, str]:
    """Defect counts weighted by severity over the recent window.

    Critical defects weigh ten, major three, minor one, so a month of
    loose threads cannot outrank a single needle-fragment escape.
    The weighted share by category names where prevention pays first.
    """
    if not 7 <= days <= 365:
        raise out_of_range("days must be between 7 and 365", field="days")
    return {"window_modifier": f"-{days} days"}


@board(
    "SELECT defect_code, COUNT(*) AS orders, SUM(quantity) AS pieces,"
    " MIN(opened_date) AS oldest_opened,"
    " SUM(CASE WHEN julianday(?) - julianday(opened_date) > 30"
    "     THEN quantity ELSE 0 END) AS pieces_over_month"
    " FROM rework_orders WHERE status IN ('open', 'in_progress')"
    " GROUP BY defect_code ORDER BY pieces DESC, defect_code",
    "defect_code; orders; pieces; oldest_opened; pieces_over_month;"
    " rework_cost_cents=pieces * cost_cents_per_piece",
    "'rework_aged' if total('pieces_over_month') else 'rework_current'",
    "defect_codes=len(entries); open_pieces=total('pieces');"
    " pieces_over_month=total('pieces_over_month');"
    " total_rework_cost_cents=total('pieces') * cost_cents_per_piece",
    params=("as_of",),
)
def rework_ageing_cost(
    session: Session, *, as_of: date, cost_cents_per_piece: int = 85
) -> None:
    """Open rework pieces aged and priced at a stated piece cost.

    Rework queues age silently until shipment week; pricing the
    queue by defect code and age bucket turns it into a decision:
    staff the rework table now or pay air freight later.
    """
    if cost_cents_per_piece <= 0:
        raise out_of_range(
            "cost_cents_per_piece must be positive", field="cost_cents_per_piece"
        )
