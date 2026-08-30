"""Machine health score and predictive-maintenance mode.

``machine board`` keeps its stored board by default; ``mode=health``
scores every active machine from 100 by subtracting five declared,
capped penalties -- recent breakdowns, recent downtime, preventive
overdue (or due inside the horizon), a rising breakdown trend, and
open backlog -- each stated per row so the score can be argued with
rather than trusted. Beside the score, the trailing-180-day breakdown
rate projects expected breakdowns and downtime over the horizon and
names a recommended service date. Every quantity is exact Decimal
arithmetic over integer counts, minutes and days, rendered half-up
once; nothing is sampled and nothing writes. A short exposure makes
the rate noisy, so confidence is stated instead of dressed up.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal, localcontext

from stitchledger import validate as v
from stitchledger.domain_maintenance import PREVENTIVE_INTERVAL_DAYS, machine_board
from stitchledger.errors import fail
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int

RECENT_DAYS = 90
TREND_DAYS = 180
MAX_HORIZON_DAYS = 365
MAX_INTERVAL_DAYS = 3650

# Declared penalty caps; they sum to 100, so the score is bounded by
# construction and no clamping ever hides an input.
FAILURE_CAP = Decimal(30)
FAILURE_POINTS_EACH = Decimal(6)
DOWNTIME_CAP = Decimal(20)
DOWNTIME_MINUTES_PER_POINT = Decimal(30)
PREVENTIVE_CAP = Decimal(20)
PREVENTIVE_DUE_SOON_POINTS = Decimal(5)
TREND_CAP = Decimal(15)
TREND_POINTS_EACH = Decimal(5)
BACKLOG_CAP = Decimal(15)
BACKLOG_OVERDUE_POINTS = Decimal(5)
BACKLOG_DUE_POINTS = Decimal(1)

HEALTHY_MIN = Decimal(85)
WATCH_MIN = Decimal(70)
AT_RISK_MIN = Decimal(50)


def _q2(value: Decimal) -> str:
    return str(v.quantize(value))


def _q4(value: Decimal) -> str:
    return str(v.quantize(value, "0.0001"))


def _capped(raw: Decimal, cap: Decimal) -> Decimal:
    """A declared cap, applied openly: the row states both sides."""
    return min(raw, cap)


@dataclass
class _Machine:
    code: str
    kind: str
    installed: date
    breakdowns: int = 0
    recent_breakdowns: int = 0
    prior_breakdowns: int = 0
    recent_downtime: int = 0
    recent_cost_cents: int = 0
    downtime_minutes: int = 0
    inspections_done: int = 0
    last_breakdown: date | None = None
    last_preventive: date | None = None
    open_overdue: int = 0
    open_due: int = 0
    open_future: int = 0
    breakdown_dates: list[date] = field(default_factory=list)


def _band(score: Decimal) -> str:
    if score >= HEALTHY_MIN:
        return "healthy"
    if score >= WATCH_MIN:
        return "watch"
    if score >= AT_RISK_MIN:
        return "at_risk"
    return "critical"


def _preventive_penalty(days_until_due: int, horizon: int, interval: int) -> Decimal:
    """Due inside the horizon earns up to five points, rising to the
    cap as the overdue stretch approaches a whole further interval."""
    if days_until_due > horizon:
        return Decimal(0)
    if days_until_due >= 0:
        return PREVENTIVE_DUE_SOON_POINTS * Decimal(horizon - days_until_due) / horizon
    overdue = Decimal(-days_until_due)
    span = PREVENTIVE_CAP - PREVENTIVE_DUE_SOON_POINTS
    return _capped(PREVENTIVE_DUE_SOON_POINTS + overdue * span / interval, PREVENTIVE_CAP)


def _confidence(exposure_days: int, breakdowns_180: int) -> str:
    if exposure_days >= TREND_DAYS and breakdowns_180 >= 3:
        return "higher"
    if exposure_days >= RECENT_DAYS:
        return "moderate"
    return "low"


def machine_board_mode(
    session: Session,
    *,
    as_of: date,
    mode: str = "board",
    horizon_days: int = 30,
    preventive_interval_days: int = PREVENTIVE_INTERVAL_DAYS,
) -> BoardResult:
    """Machine board, or health-score mode with --mode health."""
    chosen = v.require_choice(mode, "mode", ("board", "health"))
    horizon = v.require_range(
        v.parse_int(horizon_days, "horizon_days"), "horizon_days", 1, MAX_HORIZON_DAYS
    )
    interval = v.require_range(
        v.parse_int(preventive_interval_days, "preventive_interval_days"),
        "preventive_interval_days",
        1,
        MAX_INTERVAL_DAYS,
    )
    if chosen == "board":
        supplied = [
            name
            for name, value, default in (
                ("horizon_days", horizon, 30),
                ("preventive_interval_days", interval, PREVENTIVE_INTERVAL_DAYS),
            )
            if value != default
        ]
        if supplied:
            fail(
                "health_requires_mode",
                "horizon and preventive interval need mode=health",
                fields=supplied,
            )
        return machine_board(session, as_of=as_of)
    return _health_board(session, as_of=as_of, horizon=horizon, interval=interval)


def _health_board(
    session: Session, *, as_of: date, horizon: int, interval: int
) -> BoardResult:
    machine_rows = session.fetchall(
        "SELECT id, code, kind, installed_date, status FROM machines ORDER BY code", ()
    )
    job_rows = session.fetchall(
        "SELECT machine_id, kind, scheduled_date, completed_date, downtime_minutes,"
        " cost_cents, status FROM maintenance_jobs ORDER BY machine_id, scheduled_date, id",
        (),
    )
    jobs_by_machine: dict[int, list[Payload]] = {}
    for row in job_rows:
        jobs_by_machine.setdefault(row_int(row, "machine_id"), []).append(dict(row))

    excluded = {
        "machines_not_active": 0,
        "machines_not_yet_installed": 0,
        "future_completed_jobs": 0,
        "before_install_jobs": 0,
        "undated_completed_jobs": 0,
    }
    machines: list[_Machine] = []
    recent_start = as_of - timedelta(days=RECENT_DAYS)
    trend_start = as_of - timedelta(days=TREND_DAYS)
    for row in machine_rows:
        if str(row["status"]) != "active":
            excluded["machines_not_active"] += 1
            continue
        installed = v.parse_date(str(row["installed_date"]), "installed_date")
        if installed > as_of:
            excluded["machines_not_yet_installed"] += 1
            continue
        machine = _Machine(code=str(row["code"]), kind=str(row["kind"]), installed=installed)
        for job in jobs_by_machine.get(row_int(row, "id"), []):
            if str(job["status"]) in ("scheduled", "in_progress"):
                scheduled = v.parse_date(str(job["scheduled_date"]), "scheduled_date")
                if scheduled < as_of:
                    machine.open_overdue += 1
                elif scheduled == as_of:
                    machine.open_due += 1
                else:
                    machine.open_future += 1
                continue
            if str(job["status"]) != "done":
                continue
            completed_text = str(job["completed_date"] or "")
            if not completed_text:
                excluded["undated_completed_jobs"] += 1
                continue
            completed = v.parse_date(completed_text, "completed_date")
            if completed > as_of:
                excluded["future_completed_jobs"] += 1
                continue
            if completed < installed:
                excluded["before_install_jobs"] += 1
                continue
            downtime = row_int(job, "downtime_minutes")
            if downtime < 0:
                fail(
                    "out_of_range",
                    f"completed downtime cannot be negative, got {downtime}",
                    field="downtime_minutes",
                )
            kind = str(job["kind"])
            if kind == "preventive":
                if machine.last_preventive is None or completed > machine.last_preventive:
                    machine.last_preventive = completed
            elif kind == "inspection":
                machine.inspections_done += 1
            elif kind == "breakdown":
                machine.breakdowns += 1
                machine.downtime_minutes += downtime
                machine.breakdown_dates.append(completed)
                if machine.last_breakdown is None or completed > machine.last_breakdown:
                    machine.last_breakdown = completed
                if completed > recent_start:
                    machine.recent_breakdowns += 1
                    machine.recent_downtime += downtime
                    machine.recent_cost_cents += row_int(job, "cost_cents")
                elif completed > trend_start:
                    machine.prior_breakdowns += 1
        machines.append(machine)

    fleet_breakdowns = sum(m.breakdowns for m in machines)
    fleet_downtime = sum(m.downtime_minutes for m in machines)
    fleet_mttr = (
        Decimal(fleet_downtime) / fleet_breakdowns if fleet_breakdowns else None
    )

    scored: list[tuple[Decimal, str, Payload]] = []
    fleet_expected = Decimal(0)
    fleet_expected_downtime = Decimal(0)
    downtime_known = True
    with localcontext() as context:
        context.prec = 50
        for machine in machines:
            exposure = (as_of - machine.installed).days
            anchor = machine.last_preventive or machine.installed
            next_due = anchor + timedelta(days=interval)
            days_until_due = (next_due - as_of).days
            trend_rise = max(0, machine.recent_breakdowns - machine.prior_breakdowns)
            penalties = {
                "failure": _capped(
                    FAILURE_POINTS_EACH * machine.recent_breakdowns, FAILURE_CAP
                ),
                "downtime": _capped(
                    Decimal(machine.recent_downtime) / DOWNTIME_MINUTES_PER_POINT,
                    DOWNTIME_CAP,
                ),
                "preventive": _preventive_penalty(days_until_due, horizon, interval),
                "trend": _capped(TREND_POINTS_EACH * trend_rise, TREND_CAP),
                "backlog": _capped(
                    BACKLOG_OVERDUE_POINTS * machine.open_overdue
                    + BACKLOG_DUE_POINTS * machine.open_due,
                    BACKLOG_CAP,
                ),
            }
            score = Decimal(100) - sum(penalties.values(), Decimal(0))
            band = _band(score)

            breakdowns_180 = machine.recent_breakdowns + machine.prior_breakdowns
            observed_days = min(TREND_DAYS, exposure)
            rate = (
                Decimal(breakdowns_180) / observed_days if observed_days > 0 else None
            )
            expected = rate * horizon if rate is not None else None
            own_mttr = (
                Decimal(machine.downtime_minutes) / machine.breakdowns
                if machine.breakdowns
                else None
            )
            if own_mttr is not None:
                mttr_used, mttr_source = own_mttr, "machine"
            elif fleet_mttr is not None:
                mttr_used, mttr_source = fleet_mttr, "fleet"
            else:
                mttr_used, mttr_source = None, None
            expected_downtime = (
                expected * mttr_used
                if expected is not None and mttr_used is not None
                else None
            )
            if expected is not None:
                fleet_expected += expected
            if expected_downtime is not None:
                fleet_expected_downtime += expected_downtime
            elif expected is not None and expected > 0:
                downtime_known = False
            days_to_failure = (
                Decimal(1) / rate if rate is not None and rate > 0 else None
            )
            predicted_date = (
                as_of + timedelta(days=int(days_to_failure.to_integral_value(ROUND_CEILING)))
                if days_to_failure is not None
                else None
            )

            overdue_preventive = days_until_due < 0
            if band == "critical":
                action, service_date = "immediate_service", as_of
            elif band == "at_risk" or overdue_preventive:
                action, service_date = "schedule_service", as_of
            elif days_until_due <= horizon:
                action, service_date = "plan_preventive", next_due
            elif (
                predicted_date is not None
                and predicted_date <= as_of + timedelta(days=horizon)
                and band == "watch"
            ):
                action, service_date = "plan_preventive", predicted_date
            else:
                action, service_date = "monitor", None

            reasons = []
            if machine.recent_breakdowns:
                reasons.append("recent_breakdowns")
            if machine.recent_downtime:
                reasons.append("recent_downtime")
            if overdue_preventive:
                reasons.append("preventive_overdue")
            elif days_until_due <= horizon:
                reasons.append("preventive_due_in_horizon")
            if trend_rise:
                reasons.append("breakdown_trend_rising")
            if machine.open_overdue:
                reasons.append("open_backlog_overdue")
            if exposure < RECENT_DAYS:
                reasons.append("low_exposure")

            scored.append(
                (
                    score,
                    machine.code,
                    {
                        "machine": machine.code,
                        "kind": machine.kind,
                        "installed_date": machine.installed.isoformat(),
                        "exposure_days": exposure,
                        "health_score": _q2(score),
                        "band": band,
                        "penalties": {name: _q2(value) for name, value in penalties.items()},
                        "breakdowns": machine.breakdowns,
                        "recent_breakdowns_90d": machine.recent_breakdowns,
                        "prior_breakdowns_90d": machine.prior_breakdowns,
                        "recent_downtime_minutes_90d": machine.recent_downtime,
                        "recent_repair_cost_cents_90d": machine.recent_cost_cents,
                        "inspections_done": machine.inspections_done,
                        "last_breakdown": (
                            machine.last_breakdown.isoformat()
                            if machine.last_breakdown
                            else None
                        ),
                        "last_preventive": (
                            machine.last_preventive.isoformat()
                            if machine.last_preventive
                            else None
                        ),
                        "next_preventive_due": next_due.isoformat(),
                        "days_until_preventive_due": days_until_due,
                        "open_jobs_overdue": machine.open_overdue,
                        "open_jobs_due": machine.open_due,
                        "open_jobs_future": machine.open_future,
                        "breakdown_rate_per_day": _q4(rate) if rate is not None else None,
                        "expected_breakdowns_horizon": (
                            _q4(expected) if expected is not None else None
                        ),
                        "mttr_minutes": _q2(own_mttr) if own_mttr is not None else None,
                        "mttr_used_minutes": (
                            _q2(mttr_used) if mttr_used is not None else None
                        ),
                        "mttr_source": mttr_source,
                        "expected_downtime_minutes_horizon": (
                            _q2(expected_downtime)
                            if expected_downtime is not None
                            else None
                        ),
                        "days_to_expected_failure": (
                            _q2(days_to_failure) if days_to_failure is not None else None
                        ),
                        "predicted_next_breakdown_date": (
                            predicted_date.isoformat() if predicted_date else None
                        ),
                        "forecast_confidence": _confidence(exposure, breakdowns_180),
                        "recommended_action": action,
                        "recommended_service_date": (
                            service_date.isoformat() if service_date else None
                        ),
                        "reasons": reasons,
                    },
                )
            )
    scored.sort(key=lambda item: (item[0], item[1]))
    rows = [row for _, _, row in scored]
    bands = {name: sum(1 for row in rows if row["band"] == name)
             for name in ("healthy", "watch", "at_risk", "critical")}
    if not rows:
        verdict = "no_machines"
    elif bands["critical"]:
        verdict = "critical_present"
    elif bands["at_risk"]:
        verdict = "at_risk_present"
    elif bands["watch"]:
        verdict = "watch_present"
    else:
        verdict = "healthy"
    mean_score = (
        sum((score for score, _, _ in scored), Decimal(0)) / len(scored)
        if scored
        else None
    )
    return verdict, {
        "mode": "health",
        "as_of": as_of.isoformat(),
        "horizon_days": horizon,
        "horizon_end": (as_of + timedelta(days=horizon)).isoformat(),
        "preventive_interval_days": interval,
        "weights": {
            "failure_cap": _q2(FAILURE_CAP),
            "failure_points_each_recent_breakdown": _q2(FAILURE_POINTS_EACH),
            "downtime_cap": _q2(DOWNTIME_CAP),
            "downtime_minutes_per_point": _q2(DOWNTIME_MINUTES_PER_POINT),
            "preventive_cap": _q2(PREVENTIVE_CAP),
            "trend_cap": _q2(TREND_CAP),
            "trend_points_each_rise": _q2(TREND_POINTS_EACH),
            "backlog_cap": _q2(BACKLOG_CAP),
            "bands": {
                "healthy_min": _q2(HEALTHY_MIN),
                "watch_min": _q2(WATCH_MIN),
                "at_risk_min": _q2(AT_RISK_MIN),
            },
        },
        "machines": len(rows),
        "bands": bands,
        "critical": [row["machine"] for row in rows if row["band"] == "critical"],
        "at_risk": [row["machine"] for row in rows if row["band"] == "at_risk"],
        "watch": [row["machine"] for row in rows if row["band"] == "watch"],
        "mean_health_score": _q2(mean_score) if mean_score is not None else None,
        "fleet_expected_breakdowns_horizon": _q4(fleet_expected) if rows else None,
        "fleet_expected_downtime_minutes_horizon": (
            _q2(fleet_expected_downtime) if rows and downtime_known else None
        ),
        "excluded": excluded,
        "limits": [
            "recent window is the 90 days ending on as_of; the trend "
            "compares it with the 90 days before, and the forecast rate "
            "uses breakdowns in the trailing 180 days over observed exposure",
            "expected breakdowns are a rate projection, not a failure "
            "probability; preventive jobs do not reset machine age",
            "a machine with no breakdowns borrows fleet MTTR for "
            "expected downtime, stated per row as mttr_source",
        ],
        "rows": rows,
    }
