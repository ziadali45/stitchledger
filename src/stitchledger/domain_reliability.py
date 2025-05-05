"""Reliability analytics: downtime Pareto, backlog ageing, replacement.

The machine board reports MTBF/MTTR per machine. This module judges
the fleet: whether downtime concentrates in a vital few machines
worth replacing or rebuilding first, how old the open maintenance
backlog really is, and which machines score as replacement
candidates when age, breakdowns, downtime and repair cost are
combined with declared weights instead of argued from anecdote.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_incentives import validate_period
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int

PARETO_TARGET_PCT = Decimal(80)


def downtime_pareto_board(session: Session, *, period: str) -> BoardResult:
    """Breakdown downtime by machine with cumulative Pareto share."""
    period = validate_period(period)
    downtime_pareto_rows = session.fetchall(
        "SELECT m.code AS machine, m.kind, COUNT(j.id) AS breakdowns,"
        " COALESCE(SUM(j.downtime_minutes), 0) AS downtime_minutes,"
        " COALESCE(SUM(j.cost_cents), 0) AS cost_cents"
        " FROM maintenance_jobs j JOIN machines m ON m.id = j.machine_id"
        " WHERE j.status = 'done' AND j.kind = 'breakdown'"
        "   AND substr(j.completed_date, 1, 7) = ?"
        " GROUP BY m.id ORDER BY downtime_minutes DESC, m.code",
        (period,),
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
        "period": period,
        "machines": len(downtime_pareto_entries),
        "total_downtime_minutes": downtime_pareto_total,
        "total_cost_cents": sum(int(str(row["cost_cents"])) for row in downtime_pareto_entries),
        "vital_few": vital_few,
        "rows": downtime_pareto_entries,
    }


def maintenance_backlog_board(session: Session, *, as_of: date) -> BoardResult:
    """Open maintenance jobs aged from scheduled date, by kind and bucket."""
    maintenance_backlog_rows = session.fetchall(
        "SELECT j.code, j.kind, j.scheduled_date, j.status, m.code AS machine"
        " FROM maintenance_jobs j JOIN machines m ON m.id = j.machine_id"
        " WHERE j.status IN ('scheduled', 'in_progress')"
        " ORDER BY j.scheduled_date, j.code",
        (),
    )
    buckets = {"not_due": 0, "1_7": 0, "8_30": 0, "over_30": 0}
    by_kind: dict[str, int] = {}
    maintenance_backlog_entries: list[Payload] = []
    overdue = 0
    for row in maintenance_backlog_rows:
        age = (as_of - v.parse_date(row["scheduled_date"], "scheduled_date")).days
        if age <= 0:
            bucket = "not_due"
        elif age <= 7:
            bucket = "1_7"
        elif age <= 30:
            bucket = "8_30"
        else:
            bucket = "over_30"
        buckets[bucket] += 1
        overdue += 1 if age > 0 else 0
        by_kind[str(row["kind"])] = by_kind.get(str(row["kind"]), 0) + 1
        maintenance_backlog_entries.append({**row, "age_days": age, "bucket": bucket})
    maintenance_backlog_entries.sort(
        key=lambda item: (-int(str(item["age_days"])), str(item["code"]))
    )
    if buckets["over_30"]:
        maintenance_backlog_verdict = "backlog_stale"
    elif overdue:
        maintenance_backlog_verdict = "overdue_present"
    elif maintenance_backlog_entries:
        maintenance_backlog_verdict = "scheduled"
    else:
        maintenance_backlog_verdict = "clear"
    return (
        as_of,
        maintenance_backlog_entries,
        maintenance_backlog_verdict,
        {
            "open_jobs": len(maintenance_backlog_entries),
            "overdue_jobs": overdue,
            "buckets": buckets,
            "by_kind": by_kind,
            "oldest_job": maintenance_backlog_entries[0]["code"]
            if maintenance_backlog_entries
            else None,
            "oldest_age_days": maintenance_backlog_entries[0]["age_days"]
            if maintenance_backlog_entries
            else None,
        },
    )


def replacement_candidates(session: Session, *, as_of: date) -> BoardResult:
    """Machines scored for replacement: age, breakdowns, downtime, cost.

    Declared weights: two points per year of age, five per completed
    breakdown, one per downtime hour, one per 100 dollars of repair
    cost. Fifty points is replace-soon, thirty is watch. Components
    are stated per machine so the score can be argued with.
    """
    replacement_candidates_rows = session.fetchall(
        "SELECT m.code AS machine, m.kind, m.installed_date,"
        " SUM(CASE WHEN j.kind = 'breakdown' AND j.status = 'done' THEN 1 ELSE 0 END)"
        "   AS breakdowns,"
        " COALESCE(SUM(CASE WHEN j.status = 'done' THEN j.downtime_minutes ELSE 0 END), 0)"
        "   AS downtime_minutes,"
        " COALESCE(SUM(CASE WHEN j.status = 'done' THEN j.cost_cents ELSE 0 END), 0)"
        "   AS cost_cents"
        " FROM machines m LEFT JOIN maintenance_jobs j ON j.machine_id = m.id"
        " WHERE m.status = 'active' GROUP BY m.id ORDER BY m.code",
        (),
    )
    replacement_candidates_entries: list[Payload] = []
    for row in replacement_candidates_rows:
        installed = v.parse_date(row["installed_date"], "installed_date")
        age_years = Decimal(max((as_of - installed).days, 0)) / Decimal("365.25")
        breakdowns = row_int(row, "breakdowns")
        downtime_hours = Decimal(row_int(row, "downtime_minutes")) / 60
        cost_cents = row_int(row, "cost_cents")
        components = {
            "age_points": v.quantize(age_years * 2),
            "breakdown_points": Decimal(breakdowns * 5),
            "downtime_points": v.quantize(downtime_hours),
            "cost_points": v.quantize(Decimal(cost_cents) / 10000),
        }
        replacement_candidates_score = sum(components.values(), Decimal(0))
        if replacement_candidates_score >= 50:
            replacement_candidates_state = "replace_soon"
        elif replacement_candidates_score >= 30:
            replacement_candidates_state = "watch"
        else:
            replacement_candidates_state = "keep"
        replacement_candidates_entries.append(
            {
                "machine": row["machine"],
                "kind": row["kind"],
                "installed_date": row["installed_date"],
                "age_years": str(v.quantize(age_years)),
                "breakdowns": breakdowns,
                "downtime_hours": str(v.quantize(downtime_hours)),
                "repair_cost_cents": cost_cents,
                "components": {
                    key: str(replacement_candidates_value)
                    for key, replacement_candidates_value in components.items()
                },
                "score": str(v.quantize(replacement_candidates_score)),
                "state": replacement_candidates_state,
            }
        )
    replacement_candidates_entries.sort(
        key=lambda item: (-Decimal(str(item["score"])), str(item["machine"]))
    )
    if any(row["state"] == "replace_soon" for row in replacement_candidates_entries):
        replacement_candidates_verdict = "replacement_due"
    elif any(row["state"] == "watch" for row in replacement_candidates_entries):
        replacement_candidates_verdict = "watch_present"
    elif replacement_candidates_entries:
        replacement_candidates_verdict = "fleet_healthy"
    else:
        replacement_candidates_verdict = "no_machines"
    return (
        as_of,
        replacement_candidates_entries,
        replacement_candidates_verdict,
        {
            "machines": len(replacement_candidates_entries),
            "replace_soon": [
                row["machine"]
                for row in replacement_candidates_entries
                if row["state"] == "replace_soon"
            ],
        },
    )
