"""Machine maintenance: breakdowns, preventive due dates, MTBF/MTTR.

A sewing line stops at its weakest machine. Jobs record downtime and
cost at completion through one writer, the board derives mean time
between breakdowns and mean repair time from completed jobs only, and
preventive work is due when the last completed preventive job (or the
install date, if none) is older than the stated interval.
"""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.errors import bad_transition, refuse
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, Payload, verdict_payload
from stitchledger.store import Session, row_int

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
    downtime = v.int_range(downtime_minutes, "downtime_minutes", 0, 100_000)
    cost_cents = v.money_range(cost, "cost", allow_zero=True)
    with session.transaction():
        job = fetch_record(session, "maintenance-job", job_id)
        if job["status"] not in ("scheduled", "in_progress"):
            raise bad_transition(
                f"maintenance job is {job['status']}; only open jobs complete", status=job["status"]
            )
        if day < date.fromisoformat(str(job["scheduled_date"])):
            refuse(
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
        done = fetch_record(session, "maintenance-job", job_id)
        machine = fetch_record(session, "machine", row_int(job, "machine_id"))
    return verdict_payload("done", **done, machine_code=machine["code"])


def _machine_board_derived(session: Session, *, as_of: date) -> dict[str, object]:
    """Open and overdue job counts the per-machine rows cannot state."""
    open_jobs = session.fetch_aggregate(
        "SELECT COUNT(*) AS open_jobs,"
        " SUM(CASE WHEN scheduled_date < ? THEN 1 ELSE 0 END) AS overdue"
        " FROM maintenance_jobs WHERE status IN ('scheduled','in_progress')",
        (as_of.isoformat(),),
    )
    return {
        "preventive_interval_days": PREVENTIVE_INTERVAL_DAYS,
        "open_job_count": row_int(open_jobs, "open_jobs"),
        "overdue_job_count": int(str(open_jobs["overdue"] or 0)),
    }


machine_board = board_row(
    "machine_board",
    "SELECT m.code, m.name, m.kind, m.installed_date,"
    " COUNT(j.id) AS jobs_done,"
    " SUM(CASE WHEN j.kind = 'breakdown' THEN 1 ELSE 0 END) AS breakdowns,"
    " COALESCE(SUM(j.downtime_minutes), 0) AS downtime_minutes,"
    " COALESCE(SUM(j.cost_cents), 0) AS cost_cents,"
    " MAX(CASE WHEN j.kind = 'preventive' THEN j.completed_date END) AS last_preventive,"
    " MIN(CASE WHEN j.kind = 'breakdown' THEN j.completed_date END) AS first_breakdown,"
    " MAX(CASE WHEN j.kind = 'breakdown' THEN j.completed_date END) AS last_breakdown"
    " FROM machines m LEFT JOIN maintenance_jobs j"
    " ON j.machine_id = m.id AND j.status = 'done'"
    " WHERE m.status = 'active' GROUP BY m.id ORDER BY m.code",
    "machine_code=code; name; kind; jobs_done; breakdowns=breakdowns or 0;"
    " downtime_minutes; maintenance_cost_cents=cost_cents;"
    " mttr_minutes=q(dec(downtime_minutes) / breakdowns, '0.01') if breakdowns else None;"
    " mtbf_days=q(dec(between(first_breakdown, last_breakdown)) / (breakdowns - 1), '0.01')"
    " if breakdowns >= 2 and first_breakdown and last_breakdown else None;"
    " last_preventive; days_since_preventive=days_since(last_preventive or installed_date);"
    " preventive_due=days_since_preventive > preventive_interval_days",
    "'maintenance_due' if n_where('preventive_due', True) else 'covered'",
    "preventive_interval_days=preventive_interval_days;"
    " preventive_due=names_where('preventive_due', True, 'machine_code');"
    " open_jobs=open_job_count; overdue_jobs=overdue_job_count",
    derive_fn=_machine_board_derived,
    doc="Per-machine reliability and preventive-due board as of a date.",
)


def machine_history(session: Session, machine_id: int) -> BoardResult:
    """Job history and lifetime totals for one machine."""
    machine = fetch_record(session, "machine", machine_id)
    machine_history_rows = session.fetchall(
        "SELECT code, kind, scheduled_date, completed_date, downtime_minutes,"
        " cost_cents, status FROM maintenance_jobs WHERE machine_id = ?"
        " ORDER BY scheduled_date, id",
        (machine_id,),
    )
    jobs = [dict(row) for row in machine_history_rows]
    done = [job for job in jobs if job["status"] == "done"]
    return ("recorded" if jobs else "no_history"), {
        "machine_code": machine["code"],
        "kind": machine["kind"],
        "installed_date": machine["installed_date"],
        "jobs": jobs,
        "jobs_done": len(done),
        "breakdowns": sum(1 for job in done if job["kind"] == "breakdown"),
        "downtime_minutes": sum(int(str(job["downtime_minutes"])) for job in done),
        "maintenance_cost_cents": sum(int(str(job["cost_cents"])) for job in done),
    }
