"""Planning reports over seeded TNA, order, line and booking data."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, index_by, produce, rows

from stitchledger.insights_planning import PLANNING_REPORTS


def seed_tna(factory: Cli) -> None:
    # Rows state name, owner, planned date and outcome: a blocked
    # transition, a done date, or neither (still open).
    for name, owner, planned, outcome in (
        ("Fabric approval", "Merch", "2026-03-20", None),
        ("Lab dip", "Merch", "2026-03-25", "blocked"),
        ("PP sample", "QA", "2026-04-05", None),
        ("Trim card", None, "2026-05-15", None),
        ("Fit approval", "QA", "2026-03-10", "2026-03-15"),
        ("Size set", "QA", "2026-03-12", "2026-03-12"),
    ):
        task = factory.tna_task(name=name, owner=owner, planned_date=planned)
        if outcome == "blocked":
            factory.ok("tna-task transition", key=str(task["id"]), to="blocked")
        elif outcome is not None:
            factory.ok("tna-task update", key=str(task["id"]), done_date=outcome)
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
    owners = index_by(rows(factory, "plan-tna-owner-risk"), "owner")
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
    ageing = index_by(rows(factory, "plan-tna-overdue-ageing"), "age_bucket")
    assert ageing["1-7d_overdue"]["tasks"] == 1
    assert ageing["8-30d_overdue"]["tasks"] == 1
    assert ageing["not_due"]["tasks"] == 2
    horizon = index_by(rows(factory, "plan-tna-due-horizon"), "horizon")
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
        {
            "currency": "USD",
            "ship_month": "2026-04",
            "orders": 1,
            "pieces": 1000,
            "value_cents": 625000,
        }
    ]


def test_planning_reports_empty_factory(cli: Cli) -> None:
    for report in PLANNING_REPORTS:
        result = cli.ok("report run", name=report.name, as_of="2026-03-31")
        if report.name == "plan-capacity-cover-days":
            # The cover row always answers: zero booked, zero capacity.
            assert result["rows"] == [
                {"booked_minutes": "0", "daily_capacity_minutes": 0, "cover_days": None}
            ]
        else:
            assert result["rows"] == [], report.name


def seed_capacity_and_shipment(factory: Cli) -> None:
    factory.line_operator(operator_code="OP-01", name="Mona", efficiency_bp=9200)
    produce(factory, 500, defects=10)
    produce(factory, 300, entry_date="2026-03-21")
    factory.carton(quantity=600, gross_weight_kg="180")
    factory.carton("CTN-2", quantity=100, gross_weight_kg="30")
    accept_final(factory)
    factory.shipment(quantity=600, tracking_ref="MSKU-9")
    factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    factory.shipment_booking()


def test_line_capacity_and_booked_load(factory: Cli) -> None:
    seed_capacity_and_shipment(factory)
    assert rows(factory, "plan-line-capacity-minutes") == [
        {
            "line": "L-1",
            "operators": 25,
            "shift_minutes": 480,
            "capacity_minutes": 12000,
            "roster": 1,
            "roster_pct": "4.00",
        }
    ]
    assert rows(factory, "plan-booked-minutes-by-style") == [
        {
            "style": "ST-100",
            "orders": 1,
            "pieces": 1000,
            "smv_minutes": "12.5",
            "booked_minutes": "12500.0",
        }
    ]
    assert rows(factory, "plan-capacity-cover-days") == [
        {"booked_minutes": "12500", "daily_capacity_minutes": 12000, "cover_days": "1.04"}
    ]
    assert rows(factory, "plan-production-pace-by-line") == [
        {
            "line": "L-1",
            "entries": 2,
            "produced": 800,
            "defects": 10,
            "avg_produced_per_entry": "400.00",
            "defect_pct": "1.25",
        }
    ]


def test_booking_and_shipment_windows(factory: Cli) -> None:
    seed_capacity_and_shipment(factory)
    assert rows(factory, "plan-booking-window-by-carrier", as_of="2026-03-25") == [
        {
            "carrier": "Oceanic",
            "bookings": 1,
            "cutoff_7d": 1,
            "earliest_cutoff": "2026-03-28",
            "latest_eta": "2026-04-25",
        }
    ]
    assert rows(factory, "plan-booking-cutoff-slack", as_of="2026-03-25") == [
        {
            "po": "PO-1",
            "carrier": "Oceanic",
            "cutoff_date": "2026-03-28",
            "etd": "2026-03-30",
            "eta": "2026-04-25",
            "days_to_cutoff": 3,
            "cutoff_to_etd_days": 2,
            "transit_days": 26,
        }
    ]
    assert rows(factory, "plan-shipment-consolidation-load") == [
        {
            "ship_date": "2026-04-01",
            "method": "sea",
            "shipments": 1,
            "orders": 1,
            "pieces": 600,
            "cartons": 1,
        }
    ]
    assert rows(factory, "plan-order-shipment-cover") == [
        {
            "po": "PO-1",
            "quantity": 1000,
            "packed_pieces": 700,
            "shipped_pieces": 600,
            "shipped_pct": "60.00",
        }
    ]
    assert rows(factory, "plan-carton-readiness-by-status") == [
        {"status": "packed", "cartons": 1, "pieces": 100, "gross_kg": "30.0"},
        {"status": "shipped", "cartons": 1, "pieces": 600, "gross_kg": "180.0"},
    ]
