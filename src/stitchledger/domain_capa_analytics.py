"""Compliance analytics: CAPA ageing, repeat findings, buyer audit profile.

The compliance module owns the workflow (close only when verified,
verify only with evidence). This module judges the book: how old the
open corrective actions are, weighted by the severity of the finding
behind them; which buyer/category pairs keep recurring, because a
third labour finding is a system failure rather than an incident;
and one buyer's whole audit position in a single profile.

Exposure weights are declared, not hidden: critical 10, major 4,
minor 1, scaled by one plus a thirtieth per overdue day, so a
critical action thirty days late carries twice the exposure of the
same action due today. Every component is stated beside the total.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.records import get_record
from stitchledger.render import Payload, board_payload, verdict_payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int

SEVERITY_WEIGHT = {"critical": 10, "major": 4, "minor": 1}
AGEING_BUCKETS = ("not_due", "1_7", "8_30", "31_90", "over_90")


@dataclass
class _OwnerLoad:
    owner: str
    open_actions: int = 0
    overdue: int = 0
    exposure: Decimal = Decimal(0)


def _bucket(days_overdue: int) -> str:
    if days_overdue <= 0:
        return "not_due"
    if days_overdue <= 7:
        return "1_7"
    if days_overdue <= 30:
        return "8_30"
    if days_overdue <= 90:
        return "31_90"
    return "over_90"


def _exposure(severity: str, days_overdue: int) -> Decimal:
    """Severity weight aged by a thirtieth per overdue day."""
    weight = Decimal(SEVERITY_WEIGHT.get(severity, 1))
    aged = weight * (1 + Decimal(max(days_overdue, 0)) / 30)
    return v.quantize(aged)


def capa_ageing_board(session: Session, *, as_of: date) -> Payload:
    """Open CAPA actions aged into buckets, exposure-weighted, worst first."""
    capa_ageing_rows = session.fetchall(
        "SELECT c.code, c.action, c.owner, c.due_date, c.status,"
        " f.code AS finding, f.category, f.severity, b.code AS buyer"
        " FROM capa_actions c"
        " JOIN audit_findings f ON f.id = c.finding_id"
        " LEFT JOIN buyers b ON b.id = f.buyer_id"
        " WHERE c.status NOT IN ('done', 'verified')"
        " ORDER BY c.due_date, c.code",
        (),
    )
    buckets = dict.fromkeys(AGEING_BUCKETS, 0)
    owners: dict[str, _OwnerLoad] = {}
    capa_ageing_entries: list[Payload] = []
    total_exposure = Decimal(0)
    overdue = 0
    critical_overdue = 0
    due_within_7 = 0
    for row in capa_ageing_rows:
        due = v.parse_date(row["due_date"], "due_date")
        days_overdue = (as_of - due).days
        severity = str(row["severity"])
        exposure = _exposure(severity, days_overdue)
        total_exposure += exposure
        buckets[_bucket(days_overdue)] += 1
        if days_overdue > 0:
            overdue += 1
            if severity == "critical":
                critical_overdue += 1
        elif days_overdue >= -7:
            due_within_7 += 1
        owner = str(row["owner"] or "unassigned")
        load = owners.setdefault(owner, _OwnerLoad(owner))
        load.open_actions += 1
        load.overdue += 1 if days_overdue > 0 else 0
        load.exposure += exposure
        capa_ageing_entries.append(
            {
                **row,
                "buyer": row["buyer"] or "factory",
                "owner": owner,
                "days_overdue": days_overdue,
                "bucket": _bucket(days_overdue),
                "exposure": str(exposure),
            }
        )
    capa_ageing_entries.sort(key=lambda item: (-Decimal(str(item["exposure"])), str(item["code"])))
    owner_rows = [
        {
            "owner": load.owner,
            "open_actions": load.open_actions,
            "overdue": load.overdue,
            "exposure": str(v.quantize(load.exposure)),
        }
        for load in sorted(owners.values(), key=lambda load: (-load.exposure, load.owner))
    ]
    if critical_overdue:
        capa_ageing_verdict = "critical_overdue"
    elif overdue:
        capa_ageing_verdict = "overdue_present"
    elif due_within_7:
        capa_ageing_verdict = "due_within_7"
    else:
        capa_ageing_verdict = "clear"
    return board_payload(
        as_of,
        capa_ageing_entries,
        capa_ageing_verdict,
        open_actions=len(capa_ageing_entries),
        overdue=overdue,
        critical_overdue=critical_overdue,
        due_within_7=due_within_7,
        buckets=buckets,
        total_exposure=str(v.quantize(total_exposure)),
        owners=owner_rows,
    )


def repeat_finding_board(session: Session, *, as_of: date, window_days: int = 365) -> Payload:
    """Buyer/category pairs with recurring findings inside the window.

    A pair is a repeat at three findings, or two criticals: either
    pattern says the corrective action treated the incident, not the
    cause. Score is declared arithmetic -- two per finding, five per
    critical, three per still-open finding -- stated beside the rows.
    """
    window = v.require_range(window_days, "window_days", 30, 1825)
    since = (as_of - timedelta(days=window)).isoformat()
    repeat_finding_rows = session.fetchall(
        "SELECT COALESCE(b.code, 'factory') AS buyer, f.category,"
        " COUNT(*) AS findings,"
        " SUM(CASE WHEN f.status != 'closed' THEN 1 ELSE 0 END) AS open_findings,"
        " SUM(CASE WHEN f.severity = 'critical' THEN 1 ELSE 0 END) AS critical,"
        " SUM(CASE WHEN f.severity = 'major' THEN 1 ELSE 0 END) AS major,"
        " MAX(f.due_date) AS latest_due"
        " FROM audit_findings f LEFT JOIN buyers b ON b.id = f.buyer_id"
        " WHERE substr(f.created_at, 1, 10) >= ? AND substr(f.created_at, 1, 10) <= ?"
        " GROUP BY buyer, f.category ORDER BY findings DESC, buyer, f.category",
        (since, as_of.isoformat()),
    )
    repeat_finding_entries: list[Payload] = []
    repeats = 0
    for row in repeat_finding_rows:
        findings = row_int(row, "findings")
        critical = row_int(row, "critical")
        open_findings = row_int(row, "open_findings")
        repeat = findings >= 3 or critical >= 2
        repeats += 1 if repeat else 0
        repeat_finding_entries.append(
            {**row, "repeat": repeat, "score": findings * 2 + critical * 5 + open_findings * 3}
        )
    repeat_finding_entries.sort(key=lambda item: (-int(str(item["score"])), str(item["buyer"])))
    if repeats:
        repeat_finding_verdict = "repeat_present"
    elif any(int(str(item["findings"])) >= 2 for item in repeat_finding_entries):
        repeat_finding_verdict = "watch"
    else:
        repeat_finding_verdict = "clear"
    return board_payload(
        as_of,
        repeat_finding_entries,
        repeat_finding_verdict,
        window_days=window,
        since=since,
        pairs=len(repeat_finding_entries),
        repeat_pairs=repeats,
    )


def buyer_audit_profile(session: Session, buyer_id: int, *, as_of: date) -> Payload:
    """One buyer's audit position: findings, CAPA closure, overdue load."""
    buyer = get_record(session, entity("buyer"), buyer_id)
    findings = session.fetchall(
        "SELECT severity, status, COUNT(*) AS n FROM audit_findings"
        " WHERE buyer_id = ? GROUP BY severity, status",
        (buyer_id,),
    )
    by_severity = dict.fromkeys(SEVERITY_WEIGHT, 0)
    open_findings = 0
    closed_findings = 0
    for row in findings:
        buyer_audit_count = row_int(row, "n")
        by_severity[str(row["severity"])] += buyer_audit_count
        if row["status"] == "closed":
            closed_findings += buyer_audit_count
        else:
            open_findings += buyer_audit_count
    actions = session.fetchall(
        "SELECT c.status, c.due_date, f.severity FROM capa_actions c"
        " JOIN audit_findings f ON f.id = c.finding_id WHERE f.buyer_id = ?",
        (buyer_id,),
    )
    verified = sum(1 for row in actions if row["status"] == "verified")
    open_actions = [row for row in actions if row["status"] not in ("done", "verified")]
    overdue_actions = [
        row for row in open_actions if v.parse_date(row["due_date"], "due_date") < as_of
    ]
    exposure = sum(
        (
            _exposure(
                str(row["severity"]), (as_of - v.parse_date(row["due_date"], "due_date")).days
            )
            for row in open_actions
        ),
        Decimal(0),
    )
    total_findings = open_findings + closed_findings
    closure_rate = str(v.quantize(Decimal(verified) * 100 / len(actions))) if actions else "0.00"
    # Declared deduction score: open criticals hurt most, verified
    # closure earns back, overdue actions compound. Floored at zero.
    buyer_audit_score = Decimal(100)
    buyer_audit_score -= Decimal(by_severity["critical"] * 12 + by_severity["major"] * 5)
    buyer_audit_score -= Decimal(len(overdue_actions) * 4)
    buyer_audit_score += Decimal(verified * 2)
    buyer_audit_score = max(min(buyer_audit_score, Decimal(100)), Decimal(0))
    if any(row["severity"] == "critical" for row in overdue_actions):
        buyer_audit_verdict = "critical_overdue"
    elif overdue_actions:
        buyer_audit_verdict = "overdue_present"
    elif open_findings:
        buyer_audit_verdict = "open_findings"
    else:
        buyer_audit_verdict = "clear"
    return verdict_payload(
        buyer_audit_verdict,
        buyer=buyer["code"],
        as_of=as_of.isoformat(),
        findings=total_findings,
        open_findings=open_findings,
        closed_findings=closed_findings,
        by_severity=by_severity,
        capa_actions=len(actions),
        verified_actions=verified,
        open_actions=len(open_actions),
        overdue_actions=len(overdue_actions),
        closure_rate_pct=closure_rate,
        exposure=str(v.quantize(exposure)),
        audit_score=str(v.quantize(buyer_audit_score)),
    )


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
) -> Payload:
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
        exposure = _exposure(severity, days_overdue)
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
    return board_payload(
        as_of,
        owner_entries,
        forecast_verdict,
        horizon_days=horizon,
        horizon_end=horizon_end.isoformat(),
        closures_per_week=capacity,
        open_actions=open_actions,
        overdue=overdue,
        critical_overdue=critical_overdue,
        due_in_horizon=due_in_horizon,
        must_close_in_horizon=must_close,
        required_per_week=str(v.quantize(required_per_week)),
        capacity_gap_per_week=str(v.quantize(max(required_per_week - capacity, Decimal(0)))),
        weeks_to_clear=str(v.quantize(weeks_to_clear)),
        projected_clear_date=projected_clear.isoformat() if open_actions else None,
        total_exposure=str(v.quantize(total_exposure)),
        owners=len(owner_entries),
    )
