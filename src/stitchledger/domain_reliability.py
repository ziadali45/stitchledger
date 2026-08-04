"""Reliability boards: downtime Pareto, backlog, replacement scoring.

The machine board reports MTBF/MTTR per machine. These boards judge
the fleet: whether downtime concentrates in a vital few machines
worth replacing or rebuilding first, how old the open maintenance
backlog really is, and which machines score as replacement
candidates when age, breakdowns, downtime and repair cost are
combined with declared weights instead of argued from anecdote.
The Weibull failure-pattern forecast lives in
domain_reliability_forecast.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.domain_incentives import validate_period
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int

PARETO_TARGET_PCT = Decimal(80)


def downtime_pareto_board(session: Session, *, period: str) -> BoardResult:
    """Breakdown downtime by machine with cumulative Pareto share."""
    downtime_period = validate_period(period)
    downtime_pareto_rows = session.fetchall(
        "SELECT m.code AS machine, m.kind, COUNT(j.id) AS breakdowns,"
        " COALESCE(SUM(j.downtime_minutes), 0) AS downtime_minutes,"
        " COALESCE(SUM(j.cost_cents), 0) AS cost_cents"
        + rt.MAINTENANCE_MACHINE_FROM
        + " WHERE j.status = 'done' AND j.kind = 'breakdown'"
        "   AND substr(j.completed_date, 1, 7) = ?"
        " GROUP BY m.id ORDER BY downtime_minutes DESC, m.code",
        (downtime_period,),
    )
    downtime_pareto_total = sum(row_int(row, "downtime_minutes") for row in downtime_pareto_rows)
    downtime_pareto_entries: list[Payload] = []
    cumulative = Decimal(0)
    vital_few: list[str] = []
    for row in downtime_pareto_rows:
        downtime = row_int(row, "downtime_minutes")
        downtime_pareto_share = (
            Decimal(downtime) * 100 / downtime_pareto_total if downtime_pareto_total else Decimal(0)
        )
        cumulative += downtime_pareto_share
        in_vital = cumulative - downtime_pareto_share < PARETO_TARGET_PCT
        if in_vital and downtime_pareto_total:
            vital_few.append(str(row["machine"]))
        downtime_pareto_entries.append(
            {
                "machine": row["machine"],
                "kind": row["kind"],
                "breakdowns": row_int(row, "breakdowns"),
                "downtime_minutes": downtime,
                "downtime_hours": str(v.quantize(Decimal(downtime) / 60)),
                "share_pct": str(v.quantize(downtime_pareto_share)),
                "cumulative_pct": str(v.quantize(cumulative)),
                "cost_cents": row_int(row, "cost_cents"),
                "vital_few": in_vital and bool(downtime_pareto_total),
            }
        )
    top_share = (
        Decimal(str(downtime_pareto_entries[0]["share_pct"]))
        if downtime_pareto_entries
        else Decimal(0)
    )
    if not downtime_pareto_total:
        downtime_pareto_verdict = "no_downtime"
    elif top_share >= 50 or len(vital_few) <= 2:
        downtime_pareto_verdict = "concentrated_downtime"
    else:
        downtime_pareto_verdict = "spread_downtime"
    return downtime_pareto_verdict, {
        "period": downtime_period,
        "machines": len(downtime_pareto_entries),
        "total_downtime_minutes": downtime_pareto_total,
        "total_cost_cents": sum(int(str(row["cost_cents"])) for row in downtime_pareto_entries),
        "vital_few": vital_few,
        "rows": downtime_pareto_entries,
    }


maintenance_backlog_board = board_row(
    "maintenance_backlog_board",
    "SELECT j.code, j.kind, j.scheduled_date, j.status, m.code AS machine"
    + rt.MAINTENANCE_MACHINE_FROM
    + " WHERE j.status IN ('scheduled', 'in_progress')"
    " ORDER BY j.scheduled_date, j.code",
    "code; kind; scheduled_date; status; machine;"
    " age_days=days_since(scheduled_date);"
    " bucket='not_due' if age_days <= 0 else '1_7' if age_days <= 7"
    "   else '8_30' if age_days <= 30 else 'over_30'",
    "'backlog_stale' if n_where('bucket', 'over_30')"
    " else 'overdue_present'"
    "   if sum(1 for entry in entries if entry['age_days'] > 0)"
    " else 'scheduled' if entries else 'clear'",
    "open_jobs=len(entries);"
    " overdue_jobs=int(sum(1 for entry in entries if entry['age_days'] > 0));"
    " buckets=counts_where('bucket', ('not_due', '1_7', '8_30', 'over_30'));"
    " by_kind=counts_by('kind');"
    " oldest_job=entries[0]['code'] if entries else None;"
    " oldest_age_days=entries[0]['age_days'] if entries else None",
    sort_by="(-age_days, code)",
    doc="Open maintenance jobs aged from scheduled date, by kind and bucket.",
)


replacement_candidates = board_row(
    "replacement_candidates",
    "SELECT m.code AS machine, m.kind, m.installed_date,"
    " SUM(CASE WHEN j.kind = 'breakdown' AND j.status = 'done'"
    "     THEN 1 ELSE 0 END) AS breakdowns,"
    " COALESCE(SUM(CASE WHEN j.status = 'done'"
    "     THEN j.downtime_minutes ELSE 0 END), 0) AS downtime_minutes,"
    " COALESCE(SUM(CASE WHEN j.status = 'done'"
    "     THEN j.cost_cents ELSE 0 END), 0) AS cost_cents"
    " FROM machines m LEFT JOIN maintenance_jobs j ON j.machine_id = m.id"
    " WHERE m.status = 'active' GROUP BY m.id ORDER BY m.code",
    "machine; kind; installed_date;"
    " _age_years=max(days_since(installed_date), 0) / dec('365.25');"
    " age_years=str(q(_age_years)); breakdowns;"
    " _downtime_hours=downtime_minutes / 60;"
    " downtime_hours=str(q(_downtime_hours));"
    " repair_cost_cents=cost_cents;"
    " _age_points=q(_age_years * 2);"
    " _breakdown_points=dec(breakdowns * 5);"
    " _downtime_points=q(_downtime_hours);"
    " _cost_points=q(cost_cents / 10000);"
    " components=str_map((('age_points', _age_points),"
    "   ('breakdown_points', _breakdown_points),"
    "   ('downtime_points', _downtime_points),"
    "   ('cost_points', _cost_points)));"
    " _score=_age_points + _breakdown_points"
    "   + _downtime_points + _cost_points;"
    " score=str(q(_score));"
    " state='replace_soon' if _score >= 50"
    "   else 'watch' if _score >= 30 else 'keep'",
    "'replacement_due' if n_state('replace_soon')"
    " else 'watch_present' if n_state('watch')"
    " else 'fleet_healthy' if entries else 'no_machines'",
    "machines=len(entries); replace_soon=names_where('state', 'replace_soon', 'machine')",
    sort_by="(-dec(score), machine)",
    doc="""Machines scored for replacement: age, breakdowns, downtime, cost.

    Declared weights: two points per year of age, five per completed
    breakdown, one per downtime hour, one per 100 dollars of repair
    cost. Fifty points is replace-soon, thirty is watch. Components
    are stated per machine so the score can be argued with.
    """,
)
