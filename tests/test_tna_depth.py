"""Resource-constrained TNA capacity simulation on the tna-status leaf.

``--capacity`` places every open order's remaining sewing work on the
shared active line/operator pool. The pure scheduler is pinned against
a hand-computed backfill/propagation oracle; the board outcomes run
through the real CLI against the seeded factory (PO-1: 1000 pieces at
12.5 SMV = 12500 minutes; L-1: 25 operators x 480 shift minutes, so
9600 pool minutes a day at the default 8000 bp efficiency).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from tests.conftest import Cli, refused_call, second_order

from stitchledger.domain_tna_schedule import CapacityJob, resource_constrained_schedule

JAN = date(2026, 1, 1)


def _job(code: str, ship: int, release: int, work: str, tail: int = 0) -> CapacityJob:
    return CapacityJob(
        code=code,
        ship_date=date(2026, 1, ship),
        release_date=date(2026, 1, release),
        work_minutes=Decimal(work),
        tail_days=tail,
    )


def test_scheduler_backfills_and_propagates_delay_oracle() -> None:
    # Pool 100 minutes/day. Priority is earliest ship date: B, A, C.
    # B (ship 9th, releases 3rd, 150) takes Jan 3 + half of Jan 4.
    # A (ship 10th, releases 1st, 250, tail 2) backfills Jan 1-2, is
    # shut out Jan 3, and finishes on B's leftover Jan 4 half-day:
    # projected ship Jan 6, one day later than alone (Jan 3 + tail).
    # C (ship 11th, releases 1st, 50) waits behind both to Jan 5.
    jobs = (_job("A", 10, 1, "250", tail=2), _job("B", 9, 3, "150"), _job("C", 11, 1, "50"))
    placed = {
        a.code: a for a in resource_constrained_schedule(jobs, daily_capacity_minutes=Decimal(100))
    }
    assert [
        (
            placed[c].start_date.day,
            placed[c].finish_date.day,
            placed[c].projected_ship_date.day,
            placed[c].wait_days,
            placed[c].ship_slip_days,
            placed[c].capacity_induced_slip_days,
        )
        for c in "ABC"
    ] == [(1, 4, 6, 0, 0, 1), (3, 4, 4, 0, 0, 0), (5, 5, 5, 4, 0, 4)]
    assert placed["A"].unconstrained_ship_date == date(2026, 1, 5)


def test_scheduler_zero_work_and_exact_decimal_days() -> None:
    # 9600.01 minutes on a 9600 pool needs a second day for the exact
    # Decimal remainder; a zero-work order starts and finishes at its
    # release and ships after its tail alone.
    jobs = (_job("A", 20, 1, "9600.01"), _job("B", 21, 5, "0", tail=3))
    placed = resource_constrained_schedule(jobs, daily_capacity_minutes=Decimal(9600))
    assert [(a.start_date.day, a.finish_date.day, a.projected_ship_date.day) for a in placed] == [
        (1, 2, 2),
        (5, 5, 8),
    ]


@pytest.mark.parametrize(
    ("jobs", "pool", "code"),
    [
        ((_job("A", 10, 1, "10"), _job("A", 11, 1, "10")), "100", "capacity_duplicate_order"),
        ((_job("A", 10, 1, "-1"),), "100", "out_of_range"),
        ((_job("A", 10, 1, "10", tail=-1),), "100", "out_of_range"),
        ((_job("A", 10, 1, "10"),), "0", "no_sewing_capacity"),
        # 400000 minutes at 100/day cannot finish inside the horizon.
        ((_job("A", 10, 1, "400000"),), "100", "capacity_horizon_exceeded"),
    ],
)
def test_scheduler_refuses_malformed_books(jobs: tuple, pool: str, code: str) -> None:
    error = refused_call(resource_constrained_schedule, jobs, daily_capacity_minutes=Decimal(pool))
    assert error.code == code


def test_capacity_alone_on_pool_states_no_slip(factory: Cli) -> None:
    status = factory.ok("purchase-order tna-status", key="PO-1", as_of="2026-03-30", capacity=True)
    simulation = status["capacity_simulation"]
    assert simulation["active_lines"] == ["L-1"]
    assert simulation["operators"] == 25
    assert simulation["daily_capacity_minutes"] == "9600.00"
    assert simulation["orders_scheduled"] == 1
    assert simulation["orders_breaking_ship_date"] == 0
    # 12500 minutes from Mar 30: 9600 + 2900, sewing done Mar 31.
    assert simulation["target"] == {
        "po": "PO-1",
        "ship_date": "2026-04-01",
        "release_date": "2026-03-30",
        "quantity": 1000,
        "remaining_pieces": 1000,
        "smv_minutes": "12.5",
        "work_minutes": "12500.00",
        "tail_days": 0,
        "sewing_start": "2026-03-30",
        "sewing_finish": "2026-03-31",
        "wait_days": 0,
        "projected_ship_date": "2026-03-31",
        "unconstrained_ship_date": "2026-03-31",
        "ship_slip_days": 0,
        "capacity_induced_slip_days": 0,
        "ship_date_breaks": False,
        "is_target": True,
    }
    # Without --capacity the board carries no simulation.
    plain = factory.ok("purchase-order tna-status", key="PO-1", as_of="2026-03-30")
    assert plain["capacity_simulation"] is None


def test_shared_pool_propagates_earlier_order_into_target_slip(factory: Cli) -> None:
    # PO-2 ships first, so it takes the pool first: 25000 minutes from
    # Mar 30 fills Mar 30-31 and 5800 of Apr 1, breaking its Mar 31
    # ship date by one day. PO-1 gets Apr 1's remaining 3800 plus
    # 8700 on Apr 2 — projected Apr 2, one day past its ship date and
    # two days later than it would ship alone on the pool.
    second_order(factory, quantity=2000, ship_date="2026-03-31")
    before = factory.ok("purchase-order list", limit=50)["rows"]
    status = factory.ok("purchase-order tna-status", key="PO-1", as_of="2026-03-30", capacity=True)
    simulation = status["capacity_simulation"]
    assert simulation["orders_scheduled"] == 2
    assert simulation["orders_breaking_ship_date"] == 2
    assert simulation["worst_ship_slip_days"] == 1
    assert [
        (
            r["po"],
            r["sewing_start"],
            r["sewing_finish"],
            r["projected_ship_date"],
            r["ship_slip_days"],
            r["capacity_induced_slip_days"],
            r["wait_days"],
        )
        for r in simulation["rows"]
    ] == [
        ("PO-2", "2026-03-30", "2026-04-01", "2026-04-01", 1, 0, 0),
        ("PO-1", "2026-04-01", "2026-04-02", "2026-04-02", 1, 2, 2),
    ]
    assert simulation["target"]["po"] == "PO-1"
    # The simulation writes nothing.
    assert factory.ok("purchase-order list", limit=50)["rows"] == before


def test_release_tail_and_delay_compose_into_capacity(factory: Cli) -> None:
    # sewing_start gates the release at Mar 20; finishing_complete
    # Mar 27 against an Apr 1 ship date states a five-day tail.
    factory.tna_task(name="sewing_start", planned_date="2026-03-20")
    factory.tna_task(name="finishing_complete", planned_date="2026-03-27")
    simulation = factory.ok(
        "purchase-order tna-status", key="PO-1", as_of="2026-03-18", capacity=True
    )["capacity_simulation"]
    target = simulation["target"]
    assert (
        target["release_date"],
        target["sewing_finish"],
        target["tail_days"],
        target["projected_ship_date"],
        target["ship_slip_days"],
    ) == ("2026-03-20", "2026-03-21", 5, "2026-03-26", 0)
    # Delaying sewing_start ten days shifts the release to Mar 30;
    # sewing finishes Mar 31 and the tail pushes projected ship to
    # Apr 5, four days past the ship date.
    delayed = factory.ok(
        "purchase-order tna-status",
        key="PO-1",
        as_of="2026-03-18",
        capacity=True,
        delay_milestone="sewing_start",
        delay_days=10,
    )
    assert delayed["critical_path"]["simulation"]["delay_days"] == 10
    target = delayed["capacity_simulation"]["target"]
    assert (
        target["release_date"],
        target["sewing_finish"],
        target["projected_ship_date"],
        target["ship_slip_days"],
        target["ship_date_breaks"],
    ) == ("2026-03-30", "2026-03-31", "2026-04-05", 4, True)


def test_produced_pieces_net_off_remaining_work(factory: Cli) -> None:
    # 400 good pieces already sewn leave 600 x 12.5 = 7500 minutes,
    # inside one pool day.
    factory.production_entry(produced=420, defects=20, operators_present=25)
    target = factory.ok("purchase-order tna-status", key="PO-1", as_of="2026-03-30", capacity=True)[
        "capacity_simulation"
    ]["target"]
    assert (target["remaining_pieces"], target["work_minutes"], target["sewing_finish"]) == (
        600,
        "7500.00",
        "2026-03-30",
    )


def test_efficiency_scales_pool_exactly(factory: Cli) -> None:
    # 10000 bp: the full 12000 gross minutes, so 12500 of work still
    # needs Mar 30 plus 500 minutes on Mar 31.
    simulation = factory.ok(
        "purchase-order tna-status",
        key="PO-1",
        as_of="2026-03-30",
        capacity=True,
        efficiency_bp=10000,
    )["capacity_simulation"]
    assert simulation["daily_capacity_minutes"] == "12000.00"
    assert simulation["target"]["sewing_finish"] == "2026-03-31"


@pytest.mark.parametrize(
    ("fields", "expect", "code"),
    [
        ({"efficiency_bp": 9000}, 2, "capacity_pair_required"),
        ({"capacity": True, "efficiency_bp": 10001}, 2, "out_of_range"),
        ({"capacity": True, "efficiency_bp": 0}, 1, "no_sewing_capacity"),
    ],
)
def test_capacity_flag_refusals(factory: Cli, fields: dict, expect: int, code: str) -> None:
    factory.refused(
        "purchase-order tna-status",
        key="PO-1",
        as_of="2026-03-30",
        expect=expect,
        error=code,
        **fields,
    )


def test_no_active_line_refuses_capacity(factory: Cli) -> None:
    factory.ok("sewing-line transition", key="L-1", to="maintenance")
    factory.refused(
        "purchase-order tna-status",
        key="PO-1",
        as_of="2026-03-30",
        capacity=True,
        error="no_sewing_capacity",
    )
