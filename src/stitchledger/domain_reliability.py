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
from stitchledger.render import Payload
from stitchledger.store import Session, row_int

PARETO_TARGET_PCT = Decimal(80)


def downtime_pareto_board(session: Session, *, period: str) -> Payload:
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
    total = sum(row_int(row, "downtime_minutes") for row in downtime_pareto_rows)
    enriched: list[Payload] = []
    cumulative = Decimal(0)
    vital_few: list[str] = []
    for row in downtime_pareto_rows:
        downtime = row_int(row, "downtime_minutes")
        share = Decimal(downtime) * 100 / total if total else Decimal(0)
        cumulative += share
        in_vital = cumulative - share < PARETO_TARGET_PCT
        if in_vital and total:
            vital_few.append(str(row["machine"]))
        enriched.append(
            {
                "machine": row["machine"],
                "kind": row["kind"],
                "breakdowns": row_int(row, "breakdowns"),
                "downtime_minutes": downtime,
                "downtime_hours": str(v.quantize(Decimal(downtime) / 60)),
                "share_pct": str(v.quantize(share)),
                "cumulative_pct": str(v.quantize(cumulative)),
                "cost_cents": row_int(row, "cost_cents"),
                "vital_few": in_vital and bool(total),
            }
        )
    top_share = Decimal(str(enriched[0]["share_pct"])) if enriched else Decimal(0)
    if not total:
        verdict = "no_downtime"
    elif top_share >= 50 or len(vital_few) <= 2:
        verdict = "concentrated_downtime"
    else:
        verdict = "spread_downtime"
    return {
        "period": period,
        "machines": len(enriched),
        "total_downtime_minutes": total,
        "total_cost_cents": sum(int(str(row["cost_cents"])) for row in enriched),
        "vital_few": vital_few,
        "rows": enriched,
        "verdict": verdict,
    }


def maintenance_backlog_board(session: Session, *, as_of: date) -> Payload:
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
    enriched: list[Payload] = []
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
        enriched.append({**row, "age_days": age, "bucket": bucket})
    enriched.sort(key=lambda item: (-int(str(item["age_days"])), str(item["code"])))
    if buckets["over_30"]:
        verdict = "backlog_stale"
    elif overdue:
        verdict = "overdue_present"
    elif enriched:
        verdict = "scheduled"
    else:
        verdict = "clear"
    return {
        "as_of": as_of.isoformat(),
        "open_jobs": len(enriched),
        "overdue_jobs": overdue,
        "buckets": buckets,
        "by_kind": by_kind,
        "oldest_job": enriched[0]["code"] if enriched else None,
        "oldest_age_days": enriched[0]["age_days"] if enriched else None,
        "rows": enriched,
        "verdict": verdict,
    }


def replacement_candidates(session: Session, *, as_of: date) -> Payload:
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
    enriched: list[Payload] = []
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
        score = sum(components.values(), Decimal(0))
        if score >= 50:
            state = "replace_soon"
        elif score >= 30:
            state = "watch"
        else:
            state = "keep"
        enriched.append(
            {
                "machine": row["machine"],
                "kind": row["kind"],
                "installed_date": row["installed_date"],
                "age_years": str(v.quantize(age_years)),
                "breakdowns": breakdowns,
                "downtime_hours": str(v.quantize(downtime_hours)),
                "repair_cost_cents": cost_cents,
                "components": {key: str(value) for key, value in components.items()},
                "score": str(v.quantize(score)),
                "state": state,
            }
        )
    enriched.sort(key=lambda item: (-Decimal(str(item["score"])), str(item["machine"])))
    if any(row["state"] == "replace_soon" for row in enriched):
        verdict = "replacement_due"
    elif any(row["state"] == "watch" for row in enriched):
        verdict = "watch_present"
    elif enriched:
        verdict = "fleet_healthy"
    else:
        verdict = "no_machines"
    return {
        "as_of": as_of.isoformat(),
        "machines": len(enriched),
        "replace_soon": [row["machine"] for row in enriched if row["state"] == "replace_soon"],
        "rows": enriched,
        "verdict": verdict,
    }
