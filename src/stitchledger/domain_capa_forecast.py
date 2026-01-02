"""CAPA closure forecast: whether the open backlog clears in time.

The ageing board says how bad the open book is today; this module
forecasts clearance at a caller-stated weekly closure capacity,
exposure-weighted on the same declared severity weights as ageing.
Owner rows are one grouped query; the headline counts are one
aggregate query, so the forecast never walks actions in Python.
"""

from __future__ import annotations

from datetime import date, timedelta

from stitchledger import validate as v
from stitchledger.boards import board
from stitchledger.domain_capa_analytics import EXPOSURE_SQL
from stitchledger.errors import fail
from stitchledger.store import Session, row_int


@board(
    "SELECT COALESCE(NULLIF(c.owner, ''), 'unassigned') AS owner,"  # noqa: S608
    " COUNT(*) AS open_actions,"
    " SUM(CASE WHEN c.due_date < ? THEN 1 ELSE 0 END) AS overdue,"
    " SUM(CASE WHEN c.due_date >= ? AND c.due_date <= ?"
    "   THEN 1 ELSE 0 END) AS due_in_horizon,"
    " SUM(CASE WHEN f.severity = 'critical' THEN 1 ELSE 0 END) AS critical,"
    f" dec_sum({EXPOSURE_SQL}) AS exposure_text,"
    " MIN(c.due_date) AS earliest_due"
    " FROM capa_actions c JOIN audit_findings f ON f.id = c.finding_id"
    " WHERE c.status NOT IN ('done', 'verified')"
    " GROUP BY owner ORDER BY exposure_text COLLATE DEC DESC, owner",
    "owner; open_actions; overdue; due_in_horizon; critical;"
    " exposure=str(q(dec(exposure_text)));"
    " share_pct=pct_text(open_actions, open_total); earliest_due;"
    " weeks_at_capacity=str(q(open_actions / capacity))",
    "'clear' if not open_total"
    " else 'closure_at_risk' if critical_overdue"
    " else 'closure_beyond_capacity'"
    "   if (overdue_total + due_total) * 7 / horizon > capacity"
    " else 'closure_on_track'",
    "horizon_days=horizon; horizon_end=horizon_end; closures_per_week=capacity;"
    " open_actions=open_total; overdue=overdue_total;"
    " critical_overdue=critical_overdue; due_in_horizon=due_total;"
    " must_close_in_horizon=overdue_total + due_total;"
    " required_per_week=str(q((overdue_total + due_total) * 7 / horizon));"
    " capacity_gap_per_week=str(q(max("
    "   (overdue_total + due_total) * 7 / horizon - capacity, 0)));"
    " weeks_to_clear=str(q(open_total / capacity));"
    " projected_clear_date=date_plus(int(open_total / capacity * 7))"
    "   if open_total else None;"
    " total_exposure=str(q(dec(total_exposure_text))); owners=len(entries)",
    params=("as_of", "as_of", "horizon_end", "as_of"),
)
def capa_closure_forecast(
    session: Session, *, as_of: date, horizon_days: int = 30, closures_per_week: int = 2
) -> dict[str, object]:
    """Forecast CAPA backlog clearance at a stated closure capacity.

    ``closures_per_week`` is the team's demonstrated or planned
    verification capacity, stated by the caller because the ledger
    carries no closure timestamp to derive it from. Required rate
    counts everything already overdue plus everything due inside
    the horizon, spread over the horizon weeks: if that rate
    exceeds capacity, due dates inside the horizon will be missed
    even if work starts now. Owner rows show where the backlog
    sits, exposure-weighted on the same declared severity weights
    as the ageing board, so a forecast that clears in aggregate but
    leaves one owner with every critical is visible.
    """
    horizon = v.require_range(horizon_days, "horizon_days", 7, 365)
    capacity = v.require_range(closures_per_week, "closures_per_week", 1, 100)
    horizon_end = as_of + timedelta(days=horizon)
    totals = session.fetchone(
        "SELECT COUNT(*) AS open_actions,"  # noqa: S608
        " COALESCE(SUM(CASE WHEN c.due_date < ? THEN 1 ELSE 0 END), 0) AS overdue,"
        " COALESCE(SUM(CASE WHEN c.due_date < ?"
        "   AND f.severity = 'critical' THEN 1 ELSE 0 END), 0)"
        "   AS critical_overdue,"
        " COALESCE(SUM(CASE WHEN c.due_date >= ? AND c.due_date <= ?"
        "   THEN 1 ELSE 0 END), 0) AS due_in_horizon,"
        f" COALESCE(dec_sum({EXPOSURE_SQL}), '0') AS total_exposure"
        " FROM capa_actions c JOIN audit_findings f ON f.id = c.finding_id"
        " WHERE c.status NOT IN ('done', 'verified')",
        (
            as_of.isoformat(),
            as_of.isoformat(),
            as_of.isoformat(),
            horizon_end.isoformat(),
            as_of.isoformat(),
        ),
    )
    if totals is None:  # aggregate without GROUP BY always answers
        fail("bad_row_value", "closure forecast totals query returned no row")
    return {
        "horizon": horizon,
        "capacity": capacity,
        "horizon_end": horizon_end.isoformat(),
        "open_total": row_int(totals, "open_actions"),
        "overdue_total": row_int(totals, "overdue"),
        "critical_overdue": row_int(totals, "critical_overdue"),
        "due_total": row_int(totals, "due_in_horizon"),
        "total_exposure_text": str(totals["total_exposure"]),
    }
