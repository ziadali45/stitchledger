"""Downtime Pareto, backlog ageing and replacement-score outcomes."""

from __future__ import annotations

from tests.conftest import Cli


def machine(factory: Cli, code: str, installed: str = "2025-01-01") -> None:
    factory.create("machine", code=code, name=f"Machine {code}", installed_date=installed)


def breakdown(
    factory: Cli, code: str, machine_code: str, downtime: int, cost: str = "100.00"
) -> None:
    factory.create(
        "maintenance-job",
        code,
        machine_id=machine_code,
        kind="breakdown",
        scheduled_date="2026-03-01",
    )
    factory.ok(
        "maintenance-job complete",
        key=code,
        completed_date="2026-03-02",
        downtime_minutes=downtime,
        cost=cost,
    )


def test_downtime_pareto_concentrated(factory: Cli) -> None:
    for downtime_pareto_code, downtime in (("M-1", 600), ("M-2", 200), ("M-3", 100), ("M-4", 100)):
        machine(factory, downtime_pareto_code)
        breakdown(factory, f"JOB-{downtime_pareto_code}", downtime_pareto_code, downtime)
    downtime_pareto_payload = factory.negative("machine downtime-pareto", period="2026-03")
    assert downtime_pareto_payload["verdict"] == "concentrated_downtime"
    assert downtime_pareto_payload["total_downtime_minutes"] == 1000
    assert downtime_pareto_payload["vital_few"] == ["M-1", "M-2"]
    assert [
        (row["machine"], row["share_pct"], row["cumulative_pct"], row["vital_few"])
        for row in downtime_pareto_payload["rows"]
    ] == [
        ("M-1", "60.00", "60.00", True),
        ("M-2", "20.00", "80.00", True),
        ("M-3", "10.00", "90.00", False),
        ("M-4", "10.00", "100.00", False),
    ]
    assert downtime_pareto_payload["rows"][0]["downtime_hours"] == "10.00"
    assert downtime_pareto_payload["total_cost_cents"] == 40000


def test_downtime_pareto_spread_and_empty(factory: Cli) -> None:
    downtime_pareto_payload = factory.ok("machine downtime-pareto", period="2026-03")
    assert downtime_pareto_payload["verdict"] == "no_downtime"
    assert downtime_pareto_payload["rows"] == []
    for index in range(1, 6):
        downtime_pareto_code = f"M-{index}"
        machine(factory, downtime_pareto_code)
        breakdown(factory, f"JOB-{index}", downtime_pareto_code, 100)
    downtime_pareto_payload = factory.ok("machine downtime-pareto", period="2026-03")
    assert downtime_pareto_payload["verdict"] == "spread_downtime"
    assert downtime_pareto_payload["vital_few"] == ["M-1", "M-2", "M-3", "M-4"]
    assert downtime_pareto_payload["rows"][0]["share_pct"] == "20.00"


def test_maintenance_backlog_ageing(factory: Cli) -> None:
    maintenance_backlog_payload = factory.ok("maintenance backlog", as_of="2026-03-31")
    assert maintenance_backlog_payload["verdict"] == "clear"
    assert maintenance_backlog_payload["open_jobs"] == 0
    machine(factory, "M-1")
    for maintenance_backlog_code, kind, scheduled in (
        ("JOB-OLD", "preventive", "2026-02-15"),
        ("JOB-MID", "breakdown", "2026-03-20"),
        ("JOB-NEW", "inspection", "2026-03-29"),
        ("JOB-FUTURE", "preventive", "2026-04-05"),
    ):
        factory.create(
            "maintenance-job",
            code=maintenance_backlog_code,
            machine_id="M-1",
            kind=kind,
            scheduled_date=scheduled,
        )
    maintenance_backlog_payload = factory.negative("maintenance backlog", as_of="2026-03-31")
    assert maintenance_backlog_payload["verdict"] == "backlog_stale"
    assert maintenance_backlog_payload["open_jobs"] == 4
    assert maintenance_backlog_payload["overdue_jobs"] == 3
    assert maintenance_backlog_payload["buckets"] == {
        "not_due": 1,
        "1_7": 1,
        "8_30": 1,
        "over_30": 1,
    }
    assert maintenance_backlog_payload["by_kind"] == {
        "preventive": 2,
        "breakdown": 1,
        "inspection": 1,
    }
    assert maintenance_backlog_payload["oldest_job"] == "JOB-OLD"
    assert maintenance_backlog_payload["oldest_age_days"] == 44
    assert [row["code"] for row in maintenance_backlog_payload["rows"]] == [
        "JOB-OLD",
        "JOB-MID",
        "JOB-NEW",
        "JOB-FUTURE",
    ]


def test_replacement_candidates_scoring(factory: Cli) -> None:
    machine(factory, "M-OLD", installed="2016-04-01")
    machine(factory, "M-NEW", installed="2026-01-01")
    for index in range(4):
        breakdown(factory, f"JOB-{index}", "M-OLD", 150)
    replacement_candidates_payload = factory.negative(
        "machine replacement-candidates", as_of="2026-03-31"
    )
    assert replacement_candidates_payload["verdict"] == "replacement_due"
    assert replacement_candidates_payload["replace_soon"] == ["M-OLD"]
    old, new = replacement_candidates_payload["rows"]
    assert old["machine"] == "M-OLD"
    assert old["age_years"] == "10.00"
    assert old["breakdowns"] == 4
    assert old["downtime_hours"] == "10.00"
    assert old["repair_cost_cents"] == 40000
    # Age 19.99 + breakdowns 20 + downtime 10 + cost 4 = 53.99.
    assert old["components"] == {
        "age_points": "19.99",
        "breakdown_points": "20",
        "downtime_points": "10.00",
        "cost_points": "4.00",
    }
    assert old["score"] == "53.99"
    assert old["state"] == "replace_soon"
    assert new["state"] == "keep"
    assert new["breakdowns"] == 0


def test_replacement_candidates_watch_and_healthy(factory: Cli) -> None:
    replacement_candidates_payload = factory.ok(
        "machine replacement-candidates", as_of="2026-03-31"
    )
    assert replacement_candidates_payload["verdict"] == "no_machines"
    machine(factory, "M-MID", installed="2021-04-01")
    for index in range(3):
        breakdown(factory, f"JOB-{index}", "M-MID", 100, cost="66.67")
    replacement_candidates_payload = factory.negative(
        "machine replacement-candidates", as_of="2026-03-31"
    )
    assert replacement_candidates_payload["verdict"] == "watch_present"
    (replacement_candidates_row,) = replacement_candidates_payload["rows"]
    # Age ~5y = 9.99 + breakdowns 15 + downtime 5 + cost 2.00 = 31.99.
    assert replacement_candidates_row["score"] == "31.99"
    assert replacement_candidates_row["state"] == "watch"
    machine(factory, "M-NEW", installed="2026-03-01")
    replacement_candidates_payload = factory.negative(
        "machine replacement-candidates", as_of="2026-03-31"
    )
    assert replacement_candidates_payload["rows"][-1]["machine"] == "M-NEW"
    assert replacement_candidates_payload["rows"][-1]["state"] == "keep"


def test_reliability_reports(factory: Cli) -> None:
    machine(factory, "M-OLD", installed="2016-04-01")
    machine(factory, "M-NEW", installed="2026-01-01")
    breakdown(factory, "JOB-DOWN", "M-OLD", 600)
    for reliability_reports_code, kind, scheduled in (
        ("JOB-PREV", "preventive", "2026-02-15"),
        ("JOB-BREAK", "breakdown", "2026-03-20"),
    ):
        factory.create(
            "maintenance-job",
            code=reliability_reports_code,
            machine_id="M-OLD",
            kind=kind,
            scheduled_date=scheduled,
        )
    downtime = factory.ok("report run", name="downtime-by-machine-month", as_of="2026-03-31")
    (reliability_reports_row,) = downtime["rows"]
    assert reliability_reports_row["machine"] == "M-OLD"
    assert reliability_reports_row["month"] == "2026-03"
    assert reliability_reports_row["breakdowns"] == 1
    assert reliability_reports_row["downtime_minutes"] == 600
    assert reliability_reports_row["downtime_hours"] == 10.0
    assert reliability_reports_row["cost_cents"] == 10000
    backlog = factory.ok("report run", name="maintenance-backlog-by-kind", as_of="2026-03-31")
    assert [
        (
            reliability_reports_row["kind"],
            reliability_reports_row["open_jobs"],
            reliability_reports_row["overdue_jobs"],
            reliability_reports_row["avg_age_days"],
        )
        for reliability_reports_row in backlog["rows"]
    ] == [("breakdown", 1, 1, 11.0), ("preventive", 1, 1, 44.0)]
    assert backlog["rows"][1]["oldest_scheduled"] == "2026-02-15"
    bands = factory.ok("report run", name="machines-by-age-band", as_of="2026-03-31")
    assert [
        (reliability_reports_row["age_band"], reliability_reports_row["machines"])
        for reliability_reports_row in bands["rows"]
    ] == [("under_2_years", 1), ("5_to_10_years", 1)]
    assert bands["rows"][1]["oldest_installed"] == "2016-04-01"
