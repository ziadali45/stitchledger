"""Maintenance outcomes: completion, reliability board, preventive due."""

from __future__ import annotations

from decimal import Decimal

from tests.conftest import Cli, report

from stitchledger.engine import run_calc


def machine(cli: Cli, code: str = "M-1", installed: str = "2025-12-01") -> None:
    cli.machine(code, name=f"Machine {code}", installed_date=installed)


def job(cli: Cli, code: str, kind: str, scheduled: str, *, machine_code: str = "M-1") -> None:
    cli.maintenance_job(code, machine_id=machine_code, kind=kind, scheduled_date=scheduled)


def complete(cli: Cli, code: str, day: str, downtime: int, cost: str = "25.00") -> dict:
    return cli.ok(
        "maintenance-job complete",
        key=code,
        completed_date=day,
        downtime_minutes=downtime,
        cost=cost,
    )


def test_complete_job_records_downtime_and_cost(factory: Cli) -> None:
    machine(factory)
    job(factory, "JOB-1", "breakdown", "2026-03-01")
    done = complete(factory, "JOB-1", "2026-03-02", 90)
    assert done["status"] == "done"
    assert done["downtime_minutes"] == 90
    assert done["cost_cents"] == 2500
    assert done["machine_code"] == "M-1"
    downtime = report(factory, "downtime-by-machine-month")["rows"]
    assert downtime[0]["downtime_hours"] == "1.50"
    complete_job_refused = factory.refused(
        "maintenance-job complete",
        key="JOB-1",
        completed_date="2026-03-03",
        downtime_minutes=10,
        cost="1.00",
    )
    assert complete_job_refused["error"] == "bad_transition"
    job(factory, "JOB-2", "preventive", "2026-03-10")
    complete_job_refused = factory.refused(
        "maintenance-job complete",
        key="JOB-2",
        completed_date="2026-03-09",
        downtime_minutes=30,
        cost="10.00",
    )
    assert complete_job_refused["error"] == "completed_before_scheduled"
    _payload = factory.unusable("maintenance-job", "transition", "--key", "JOB-2", "--to", "done")


def test_machine_board_mtbf_mttr_and_due(factory: Cli) -> None:
    machine(factory)
    machine(factory, "M-2", installed="2026-03-01")
    job(factory, "JOB-1", "breakdown", "2026-01-10")
    complete(factory, "JOB-1", "2026-01-10", 60)
    job(factory, "JOB-2", "breakdown", "2026-02-09")
    complete(factory, "JOB-2", "2026-02-09", 120, cost="40.00")
    job(factory, "JOB-3", "preventive", "2026-03-15")
    board = factory.negative("machine", "board", "--as-of", "2026-03-20")
    assert board["verdict"] == "maintenance_due"
    assert board["preventive_due"] == ["M-1"]
    first = board["machines"][0]
    assert first["breakdowns"] == 2
    assert first["downtime_minutes"] == 180
    assert first["mttr_minutes"] == "90.00"
    assert first["mtbf_days"] == "30.00"
    assert first["maintenance_cost_cents"] == 6500
    assert first["days_since_preventive"] == 109
    assert board["open_jobs"] == 1
    assert board["overdue_jobs"] == 1
    complete(factory, "JOB-3", "2026-03-20", 45, cost="15.00")
    board = factory.ok("machine board", as_of="2026-03-20")
    assert board["verdict"] == "covered"
    assert board["machines"][0]["last_preventive"] == "2026-03-20"


def test_machine_history_and_reports(factory: Cli) -> None:
    machine(factory)
    history = factory.negative("machine", "history", "--key", "M-1")
    assert history["verdict"] == "no_history"
    job(factory, "JOB-1", "breakdown", "2026-03-01")
    complete(factory, "JOB-1", "2026-03-01", 75)
    job(factory, "JOB-2", "inspection", "2026-03-25")
    history = factory.ok("machine history", key="M-1")
    assert history["jobs_done"] == 1
    assert history["breakdowns"] == 1
    assert history["downtime_minutes"] == 75
    rows = report(factory, "maintenance-by-machine")["rows"]
    assert rows[0]["machine"] == "M-1"
    assert rows[0]["downtime_minutes"] == 75
    rows = report(factory, "open-maintenance-jobs")["rows"]
    assert rows[0]["code"] == "JOB-2"
    assert rows[0]["days_until_due"] == 5


def test_maintenance_calculators() -> None:
    maintenance_calculators_result = run_calc(
        "mtbf-mttr", {"operating_hours": "1000", "failures": 4, "repair_hours": "20"}
    )
    assert maintenance_calculators_result["mtbf_hours"] == Decimal("250.00")
    assert maintenance_calculators_result["mttr_hours"] == Decimal("5.00")
    assert maintenance_calculators_result["availability_pct"] == Decimal("98.04")
    assert maintenance_calculators_result["verdict"] == "reliable"
    plan = run_calc(
        "preventive-plan",
        {
            "machines": 10,
            "interval_days": 90,
            "cost_cents_per_job": 5000,
            "downtime_minutes_per_job": "60",
        },
    )
    assert plan["jobs_per_machine_year"] == Decimal("4.06")
    assert plan["total_jobs_year"] == 41
    assert plan["annual_cost_cents"] == 202778
