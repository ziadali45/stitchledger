"""Machine maintenance: breakdowns, preventive due dates, MTBF/MTTR.

A sewing line stops at its weakest machine. Jobs record downtime and
cost at completion through one writer, the board derives mean time
between breakdowns and mean repair time from completed jobs only, and
preventive work is due when the last completed preventive job (or the
install date, if none) is older than the stated interval.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import refused
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, require_row, row_int

PREVENTIVE_INTERVAL_DAYS = 90


def complete_job(
    session: Session,
    job_id: int,
    *,
    completed_date: str,
    downtime_minutes: int,
    cost: str,
    actor: str,
) -> Payload:
    """Complete a scheduled or in-progress job with downtime and cost."""
    day = v.parse_date(completed_date, "completed_date")
    downtime = v.require_range(
        v.parse_int(downtime_minutes, "downtime_minutes"), "downtime_minutes", 0, 100_000
    )
    cost_cents = v.money_range(cost, "cost", allow_zero=True)
    with session.transaction():
        job = get_record(session, entity("maintenance-job"), job_id)
        if job["status"] not in ("scheduled", "in_progress"):
            raise refused(
                "bad_transition",
                f"maintenance job is {job['status']}; only open jobs complete",
                status=job["status"],
            )
        if day < date.fromisoformat(str(job["scheduled_date"])):
            raise refused(
                "completed_before_scheduled",
                f"completed {day.isoformat()} before scheduled {job['scheduled_date']}",
                scheduled_date=job["scheduled_date"],
            )
        session.update(
            "maintenance_jobs",
            job_id,
            {
                "status": "done",
                "completed_date": day.isoformat(),
                "downtime_minutes": downtime,
                "cost_cents": cost_cents,
            },
            action="maintenance-job.complete",
            expect={"status": str(job["status"])},
        )
        done = get_record(session, entity("maintenance-job"), job_id)
        machine = get_record(session, entity("machine"), row_int(job, "machine_id"))
    return {**done, "machine_code": machine["code"], "verdict": "done"}


def _machine_rows(session: Session) -> list[Payload]:
    _machine_rows_rows = session.fetchall(
        "SELECT m.code, m.name, m.kind, m.installed_date,"
        " COUNT(j.id) AS jobs_done,"
        " SUM(CASE WHEN j.kind = 'breakdown' THEN 1 ELSE 0 END) AS breakdowns,"
        " COALESCE(SUM(j.downtime_minutes), 0) AS downtime_minutes,"
        " COALESCE(SUM(j.cost_cents), 0) AS cost_cents,"
        " MAX(CASE WHEN j.kind = 'preventive' THEN j.completed_date END)"
        " AS last_preventive,"
        " MIN(CASE WHEN j.kind = 'breakdown' THEN j.completed_date END)"
        " AS first_breakdown,"
        " MAX(CASE WHEN j.kind = 'breakdown' THEN j.completed_date END)"
        " AS last_breakdown"
        " FROM machines m LEFT JOIN maintenance_jobs j"
        " ON j.machine_id = m.id AND j.status = 'done'"
        " WHERE m.status = 'active' GROUP BY m.id ORDER BY m.code"
    )
    return [dict(row) for row in _machine_rows_rows]


def machine_board(session: Session, *, as_of: str) -> Payload:
    """Per-machine reliability and preventive-due board as of a date."""
    as_of_date = v.parse_date(as_of, "as_of")
    board: list[Payload] = []
    due: list[str] = []
    for row in _machine_rows(session):
        breakdowns = int(str(row["breakdowns"] or 0))
        downtime = int(str(row["downtime_minutes"] or 0))
        installed = date.fromisoformat(str(row["installed_date"]))
        last_preventive = row["last_preventive"]
        preventive_base = date.fromisoformat(str(last_preventive)) if last_preventive else installed
        days_since_preventive = (as_of_date - preventive_base).days
        mttr = v.quantize(Decimal(downtime) / breakdowns, "0.01") if breakdowns else None
        if breakdowns >= 2 and row["first_breakdown"] and row["last_breakdown"]:
            span = (
                date.fromisoformat(str(row["last_breakdown"]))
                - date.fromisoformat(str(row["first_breakdown"]))
            ).days
            mtbf_days: Decimal | None = v.quantize(Decimal(span) / (breakdowns - 1), "0.01")
        else:
            mtbf_days = None
        is_due = days_since_preventive > PREVENTIVE_INTERVAL_DAYS
        if is_due:
            due.append(str(row["code"]))
        board.append(
            {
                "machine_code": row["code"],
                "name": row["name"],
                "kind": row["kind"],
                "jobs_done": int(str(row["jobs_done"] or 0)),
                "breakdowns": breakdowns,
                "downtime_minutes": downtime,
                "maintenance_cost_cents": int(str(row["cost_cents"] or 0)),
                "mttr_minutes": mttr,
                "mtbf_days": mtbf_days,
                "last_preventive": last_preventive,
                "days_since_preventive": days_since_preventive,
                "preventive_due": is_due,
            }
        )
    open_jobs = session.fetchone(
        "SELECT COUNT(*) AS open_jobs,"
        " SUM(CASE WHEN scheduled_date < ? THEN 1 ELSE 0 END) AS overdue"
        " FROM maintenance_jobs WHERE status IN ('scheduled','in_progress')",
        (as_of_date.isoformat(),),
    )
    open_jobs = require_row(open_jobs, "aggregate")
    return {
        "as_of": as_of_date.isoformat(),
        "preventive_interval_days": PREVENTIVE_INTERVAL_DAYS,
        "machines": board,
        "preventive_due": due,
        "open_jobs": row_int(open_jobs, "open_jobs"),
        "overdue_jobs": int(str(open_jobs["overdue"] or 0)),
        "verdict": "maintenance_due" if due else "covered",
    }


def machine_history(session: Session, machine_id: int) -> Payload:
    """Job history and lifetime totals for one machine."""
    machine = get_record(session, entity("machine"), machine_id)
    machine_history_rows = session.fetchall(
        "SELECT code, kind, scheduled_date, completed_date, downtime_minutes,"
        " cost_cents, status FROM maintenance_jobs WHERE machine_id = ?"
        " ORDER BY scheduled_date, id",
        (machine_id,),
    )
    jobs = [dict(row) for row in machine_history_rows]
    done = [job for job in jobs if job["status"] == "done"]
    return {
        "machine_code": machine["code"],
        "kind": machine["kind"],
        "installed_date": machine["installed_date"],
        "jobs": jobs,
        "jobs_done": len(done),
        "breakdowns": sum(1 for job in done if job["kind"] == "breakdown"),
        "downtime_minutes": sum(int(str(job["downtime_minutes"])) for job in done),
        "maintenance_cost_cents": sum(int(str(job["cost_cents"])) for job in done),
        "verdict": "recorded" if jobs else "no_history",
    }
