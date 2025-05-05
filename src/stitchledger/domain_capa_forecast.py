"""CAPA closure forecast: whether the open backlog clears in time.

The ageing board says how bad the open book is today; this module
forecasts clearance at a caller-stated weekly closure capacity,
exposure-weighted on the same declared severity weights as ageing.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_capa_analytics import severity_exposure
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session


@dataclass
class _OwnerForecast:
    owner: str
    open_actions: int = 0
    overdue: int = 0
    due_in_horizon: int = 0
    critical: int = 0
    exposure: Decimal = Decimal(0)
    earliest_due: date | None = None


def capa_closure_forecast(
    session: Session, *, as_of: date, horizon_days: int = 30, closures_per_week: int = 2
) -> BoardResult:
    """Forecast CAPA backlog clearance at a stated closure capacity.

    The ageing board says how bad the open book is today; this board
    says whether it clears. ``closures_per_week`` is the team's
    demonstrated or planned verification capacity, stated by the
    caller because the ledger carries no closure timestamp to derive
    it from. Required rate counts everything already overdue plus
    everything due inside the horizon, spread over the horizon
    weeks: if that rate exceeds capacity, due dates inside the
    horizon will be missed even if work starts now. Owner rows show
    where the backlog sits, exposure-weighted on the same declared
    severity weights as the ageing board, so a forecast that clears
    in aggregate but leaves one owner with every critical is visible.
    """
    horizon = v.require_range(horizon_days, "horizon_days", 7, 365)
    capacity = v.require_range(closures_per_week, "closures_per_week", 1, 100)
    horizon_end = as_of + timedelta(days=horizon)
    forecast_rows = session.fetchall(
        "SELECT c.code, c.owner, c.due_date, c.status,"
        " f.code AS finding, f.category, f.severity"
        " FROM capa_actions c JOIN audit_findings f ON f.id = c.finding_id"
        " WHERE c.status NOT IN ('done', 'verified')"
        " ORDER BY c.due_date, c.code",
        (),
    )
    owners: dict[str, _OwnerForecast] = {}
    open_actions = len(forecast_rows)
    overdue = 0
    critical_overdue = 0
    due_in_horizon = 0
    total_exposure = Decimal(0)
    for row in forecast_rows:
        due = v.parse_date(row["due_date"], "due_date")
        days_overdue = (as_of - due).days
        severity = str(row["severity"])
        exposure = severity_exposure(severity, days_overdue)
        total_exposure += exposure
        is_overdue = days_overdue > 0
        is_due = as_of <= due <= horizon_end
        overdue += 1 if is_overdue else 0
        critical_overdue += 1 if is_overdue and severity == "critical" else 0
        due_in_horizon += 1 if is_due else 0
        owner_name = str(row["owner"] or "unassigned")
        load = owners.setdefault(owner_name, _OwnerForecast(owner_name))
        load.open_actions += 1
        load.overdue += 1 if is_overdue else 0
        load.due_in_horizon += 1 if is_due else 0
        load.critical += 1 if severity == "critical" else 0
        load.exposure += exposure
        if load.earliest_due is None or due < load.earliest_due:
            load.earliest_due = due
    horizon_weeks = Decimal(horizon) / 7
    must_close = overdue + due_in_horizon
    required_per_week = Decimal(must_close) / horizon_weeks
    weeks_to_clear = Decimal(open_actions) / capacity
    projected_clear = as_of + timedelta(days=int(weeks_to_clear * 7))
    owner_entries: list[Payload] = [
        {
            "owner": load.owner,
            "open_actions": load.open_actions,
            "overdue": load.overdue,
            "due_in_horizon": load.due_in_horizon,
            "critical": load.critical,
            "exposure": str(v.quantize(load.exposure)),
            "share_pct": v.percent_text(load.open_actions, open_actions),
            "earliest_due": load.earliest_due.isoformat() if load.earliest_due else None,
            "weeks_at_capacity": str(v.quantize(Decimal(load.open_actions) / capacity)),
        }
        for load in sorted(owners.values(), key=lambda item: (-item.exposure, item.owner))
    ]
    if open_actions == 0:
        forecast_verdict = "clear"
    elif critical_overdue:
        forecast_verdict = "closure_at_risk"
    elif required_per_week > capacity:
        forecast_verdict = "closure_beyond_capacity"
    else:
        forecast_verdict = "closure_on_track"
    return (
        as_of,
        owner_entries,
        forecast_verdict,
        {
            "horizon_days": horizon,
            "horizon_end": horizon_end.isoformat(),
            "closures_per_week": capacity,
            "open_actions": open_actions,
            "overdue": overdue,
            "critical_overdue": critical_overdue,
            "due_in_horizon": due_in_horizon,
            "must_close_in_horizon": must_close,
            "required_per_week": str(v.quantize(required_per_week)),
            "capacity_gap_per_week": str(v.quantize(max(required_per_week - capacity, Decimal(0)))),
            "weeks_to_clear": str(v.quantize(weeks_to_clear)),
            "projected_clear_date": projected_clear.isoformat() if open_actions else None,
            "total_exposure": str(v.quantize(total_exposure)),
            "owners": len(owner_entries),
        },
    )
