"""Planning reports over seeded TNA, order, line and booking data."""

from __future__ import annotations

from tests.conftest import Cli

from stitchledger.insights_planning import PLANNING_REPORTS


def rows(factory: Cli, name: str, as_of: str = "2026-03-31") -> list[dict]:
    return factory.ok("report run", name=name, as_of=as_of, limit=50)["rows"]


def seed_tna(factory: Cli) -> None:
    factory.tna_task(name="Fabric approval", owner="Merch", planned_date="2026-03-20")
    blocked = factory.tna_task(name="Lab dip", owner="Merch", planned_date="2026-03-25")
    factory.ok("tna-task transition", key=str(blocked["id"]), to="blocked")
    factory.tna_task(name="PP sample", owner="QA", planned_date="2026-04-05")
    factory.tna_task(name="Trim card", planned_date="2026-05-15")
    for name, planned, done in (
        ("Fit approval", "2026-03-10", "2026-03-15"),
        ("Size set", "2026-03-12", "2026-03-12"),
    ):
        task = factory.tna_task(name=name, owner="QA", planned_date=planned)
        factory.ok("tna-task update", key=str(task["id"]), done_date=done)
        factory.ok("tna-task transition", key=str(task["id"]), to="done")


def test_planning_report_catalogue_names_are_distinct() -> None:
    names = [report.name for report in PLANNING_REPORTS]
    assert len(names) == len(set(names))
    assert all(name.startswith("plan-") for name in names)


def test_tna_order_and_owner_risk(factory: Cli) -> None:
    seed_tna(factory)
    assert rows(factory, "plan-tna-order-risk") == [
        {
            "po": "PO-1",
            "ship_date": "2026-04-01",
            "days_to_ship": 1,
            "tasks": 6,
            "done": 2,
            "overdue": 2,
            "blocked": 1,
            "completion_pct": "33.33",
        }
    ]
    owners = {row["owner"]: row for row in rows(factory, "plan-tna-owner-risk")}
    assert owners["Merch"] == {
        "owner": "Merch",
        "open_tasks": 2,
        "overdue": 2,
        "blocked": 1,
        "overdue_pct": "100.00",
    }
    assert owners["QA"]["overdue_pct"] == "0.00"
    assert owners["unassigned"]["open_tasks"] == 1
    blocked = rows(factory, "plan-tna-blocked-age")
    assert blocked == [
        {
            "po": "PO-1",
            "name": "Lab dip",
            "owner": "Merch",
            "planned_date": "2026-03-25",
            "days_past_planned": 6,
        }
    ]


def test_tna_ageing_horizon_and_completion(factory: Cli) -> None:
    seed_tna(factory)
    ageing = {row["age_bucket"]: row for row in rows(factory, "plan-tna-overdue-ageing")}
    assert ageing["1-7d_overdue"]["tasks"] == 1
    assert ageing["8-30d_overdue"]["tasks"] == 1
    assert ageing["not_due"]["tasks"] == 2
    horizon = {row["horizon"]: row for row in rows(factory, "plan-tna-due-horizon")}
    assert horizon["overdue"]["tasks"] == 2
    assert horizon["due_7d"]["tasks"] == 1
    assert horizon["due_later"]["tasks"] == 1
    assert rows(factory, "plan-tna-completion-by-status") == [
        {"status": "confirmed", "tasks": 6, "done": 2, "waived": 0, "completion_pct": "33.33"}
    ]
    slip = rows(factory, "plan-milestone-slip-by-name")
    assert slip[0] == {
        "name": "Fit approval",
        "done": 1,
        "avg_slip_days": "5.00",
        "worst_slip_days": 5,
    }
    assert slip[1]["avg_slip_days"] == "0.00"


def test_order_lead_window_and_ship_horizon(factory: Cli) -> None:
    assert rows(factory, "plan-order-lead-window") == [
        {
            "po": "PO-1",
            "order_date": "2026-01-05",
            "ship_date": "2026-04-01",
            "lead_days": 86,
            "days_to_ship": 1,
            "quantity": 1000,
            "value_cents": 625000,
        }
    ]
    assert rows(factory, "plan-ship-horizon-load") == [
        {"ship_month": "2026-04", "orders": 1, "pieces": 1000, "value_cents": 625000}
    ]


def test_planning_reports_empty_factory(cli: Cli) -> None:
    for report in PLANNING_REPORTS:
        result = cli.ok("report run", name=report.name, as_of="2026-03-31")
        assert result["rows"] == [], report.name
