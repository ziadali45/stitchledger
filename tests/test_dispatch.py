"""Finite-capacity dispatch outcomes on the seeded factory.

Seeded arithmetic, stated once: PO-1 is 1000 pieces of ST-100 at
12.5 SMV minutes shipping 2026-04-01 (Wednesday); line L-1 staffs
25 operators on a 480-minute shift, so pooled capacity at the
default 8000bp efficiency is 25 * 480 * 0.8 = 9600 minutes a day.
Full remaining work is 1000 * 12.5 = 12500 minutes.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from tests.conftest import Cli, produce

from stitchledger.domain_dispatch import OpenWork


def board(factory: Cli, as_of: str, **fields: object) -> dict:
    return factory.ok("planning dispatch-board", as_of=as_of, **fields)


def test_board_feasible_two_business_days_out(factory: Cli) -> None:
    payload = board(factory, "2026-03-30")
    assert payload["verdict"] == "feasible"
    assert payload["active_lines"] == 1
    assert payload["daily_capacity_minutes"] == "9600.00"
    assert payload["open_orders"] == 1
    assert payload["finished_orders"] == []
    assert payload["expedite_orders"] == []
    assert payload["total_remaining_minutes"] == "12500.00"
    (board_feasible_row,) = payload["rows"]
    assert board_feasible_row["po"] == "PO-1"
    assert board_feasible_row["buyer"] == "B-01"
    assert board_feasible_row["style"] == "ST-100"
    assert board_feasible_row["ship_date"] == "2026-04-01"
    assert board_feasible_row["remaining_pieces"] == 1000
    assert board_feasible_row["remaining_minutes"] == "12500.00"
    assert board_feasible_row["business_days_left"] == 2
    # 2 days left / (12500 / 9600 = 1.302 work days) = 1.536.
    assert board_feasible_row["critical_ratio"] == "1.536"
    assert board_feasible_row["state"] == "feasible"


def test_board_expedite_one_business_day_out(factory: Cli) -> None:
    payload = factory.negative("planning dispatch-board", as_of="2026-03-31")
    assert payload["verdict"] == "expedite"
    assert payload["expedite_orders"] == ["PO-1"]
    (board_expedite_row,) = payload["rows"]
    assert board_expedite_row["business_days_left"] == 1
    # 1 / 1.302083... = 0.768.
    assert board_expedite_row["critical_ratio"] == "0.768"
    assert board_expedite_row["state"] == "expedite"


def test_board_tight_band(factory: Cli) -> None:
    # At 10000bp efficiency capacity is 12000/day: work days 1.042,
    # one day left gives ratio 0.960 (expedite); two days gives
    # 1.920 (feasible). The tight band needs ratio in [1, 1.5):
    # 7000bp -> 8400/day, work days 1.488, two days -> 1.344 tight.
    payload = factory.negative("planning dispatch-board", as_of="2026-03-30", efficiency_bp=7000)
    assert payload["verdict"] == "tight"
    assert payload["daily_capacity_minutes"] == "8400.00"
    (board_tight_row,) = payload["rows"]
    assert board_tight_row["critical_ratio"] == "1.344"
    assert board_tight_row["state"] == "tight"
    assert payload["expedite_orders"] == []


def test_production_reduces_remaining_work(factory: Cli) -> None:
    produce(factory, 500, entry_date="2026-03-30")
    payload = board(factory, "2026-03-31")
    (production_reduces_row,) = payload["rows"]
    assert production_reduces_row["remaining_pieces"] == 500
    assert production_reduces_row["remaining_minutes"] == "6250.00"
    # 1 / (6250 / 9600) = 1.536, feasible again.
    assert production_reduces_row["critical_ratio"] == "1.536"
    assert payload["verdict"] == "feasible"


def test_finished_order_leaves_the_ranking(factory: Cli) -> None:
    produce(factory, 1000, entry_date="2026-03-30")
    payload = board(factory, "2026-03-31")
    assert payload["verdict"] == "clear"
    assert payload["rows"] == []
    assert payload["finished_orders"] == ["PO-1"]
    assert payload["total_remaining_minutes"] == "0.00"


def test_overproduction_never_negative_remaining(factory: Cli) -> None:
    produce(factory, 1100, entry_date="2026-03-30")
    payload = board(factory, "2026-03-31")
    assert payload["finished_orders"] == ["PO-1"]
    assert payload["rows"] == []


def second_order(factory: Cli) -> None:
    # PO-2: 2000 pieces of the same style shipping 2026-04-08, so
    # 25000 remaining minutes and 7 business days from 2026-03-30.
    factory.create("purchase-order", code="PO-2", quantity=2000, ship_date="2026-04-08")


def test_board_ranks_most_urgent_first(factory: Cli) -> None:
    second_order(factory)
    payload = board(factory, "2026-03-30")
    assert [row["po"] for row in payload["rows"]] == ["PO-1", "PO-2"]
    po2 = payload["rows"][1]
    assert po2["remaining_minutes"] == "25000.00"
    assert po2["business_days_left"] == 7
    # 7 / (25000 / 9600 = 2.604) = 2.688.
    assert po2["critical_ratio"] == "2.688"
    assert payload["total_remaining_minutes"] == "37500.00"
    assert payload["open_orders"] == 2


def test_sequence_critical_ratio_finishes_both_on_time(factory: Cli) -> None:
    second_order(factory)
    payload = factory.ok("planning dispatch-sequence", as_of="2026-03-30")
    assert payload["verdict"] == "on_time"
    assert payload["rule"] == "critical_ratio"
    assert payload["late_orders"] == []
    assert payload["total_tardiness_business_days"] == 0
    first, second = payload["rows"]
    assert first["po"] == "PO-1"
    assert first["position"] == 1
    # ceil(12500 / 9600) = 2 business days from Mon 2026-03-30.
    assert first["finish_date"] == "2026-04-01"
    assert first["tardiness_business_days"] == 0
    assert second["po"] == "PO-2"
    assert second["cumulative_minutes"] == "37500.00"
    # ceil(37500 / 9600) = 4 business days: Mar 31, Apr 1, 2, 3.
    assert second["finish_date"] == "2026-04-03"
    assert second["state"] == "on_time"


def test_sequence_largest_work_makes_small_order_late(factory: Cli) -> None:
    second_order(factory)
    payload = factory.negative(
        "planning dispatch-sequence", as_of="2026-03-30", rule="largest_work"
    )
    assert payload["verdict"] == "late"
    assert payload["late_orders"] == ["PO-1"]
    assert payload["total_tardiness_business_days"] == 2
    assert payload["worst_tardiness_business_days"] == 2
    first, second = payload["rows"]
    assert first["po"] == "PO-2"
    # ceil(25000 / 9600) = 3 business days.
    assert first["finish_date"] == "2026-04-02"
    assert second["po"] == "PO-1"
    assert second["finish_date"] == "2026-04-03"
    # Ship 2026-04-01, finish 2026-04-03: two business days late.
    assert second["tardiness_business_days"] == 2
    assert second["state"] == "late"


def test_sequence_earliest_ship_and_shortest_work_agree_here(factory: Cli) -> None:
    second_order(factory)
    for rule in ("earliest_ship", "shortest_work"):
        payload = factory.ok("planning dispatch-sequence", as_of="2026-03-30", rule=rule)
        assert [row["po"] for row in payload["rows"]] == ["PO-1", "PO-2"], rule
        assert payload["verdict"] == "on_time", rule


def test_sequence_unknown_rule_is_unusable(factory: Cli) -> None:
    payload = factory.unusable("planning dispatch-sequence", as_of="2026-03-30", rule="random")
    assert isinstance(payload, dict)
    assert payload["error"] == "bad_choice"


def test_expedite_plan_shortfall_and_uplift(factory: Cli) -> None:
    payload = factory.negative("planning expedite-plan", as_of="2026-03-31")
    assert payload["verdict"] == "overtime_short"
    assert payload["expedite_orders"] == 1
    assert payload["overdue_orders"] == []
    # Shortfall 12500 - 9600 = 2900; uplift 2900/9600 = 3020.83bp,
    # rounded up to 3021bp so the stated figure actually covers it.
    assert payload["worst_required_uplift_bp"] == 3021
    (expedite_plan_row,) = payload["rows"]
    assert expedite_plan_row["po"] == "PO-1"
    assert expedite_plan_row["shortfall_minutes"] == "2900.00"
    assert expedite_plan_row["required_uplift_bp"] == 3021
    assert expedite_plan_row["state"] == "short"
    assert expedite_plan_row["critical_ratio"] == "0.768"


def test_expedite_plan_overtime_boundary(factory: Cli) -> None:
    covered = factory.ok("planning expedite-plan", as_of="2026-03-31", overtime_bp=3021)
    assert covered["verdict"] == "covered_by_overtime"
    assert covered["rows"][0]["state"] == "recoverable"
    short = factory.negative("planning expedite-plan", as_of="2026-03-31", overtime_bp=3020)
    assert short["verdict"] == "overtime_short"


def test_expedite_plan_overdue_has_no_uplift_figure(factory: Cli) -> None:
    payload = factory.negative("planning expedite-plan", as_of="2026-04-02")
    assert payload["verdict"] == "overdue_present"
    assert payload["overdue_orders"] == ["PO-1"]
    assert payload["worst_required_uplift_bp"] is None
    (expedite_plan_row,) = payload["rows"]
    assert expedite_plan_row["state"] == "overdue"
    assert expedite_plan_row["business_days_left"] == -1
    assert expedite_plan_row["required_uplift_bp"] is None
    assert expedite_plan_row["shortfall_minutes"] == "12500.00"


def test_expedite_plan_none_needed(factory: Cli) -> None:
    payload = factory.ok("planning expedite-plan", as_of="2026-03-30")
    assert payload["verdict"] == "no_expedite"
    assert payload["rows"] == []
    assert payload["expedite_orders"] == 0


def test_zero_efficiency_refused(factory: Cli) -> None:
    payload = factory.refused("planning dispatch-board", as_of="2026-03-30", efficiency_bp=0)
    assert payload["error"] == "zero_efficiency"


def test_efficiency_above_10000bp_unusable(factory: Cli) -> None:
    payload = factory.unusable("planning dispatch-board", as_of="2026-03-30", efficiency_bp=10001)
    assert isinstance(payload, dict)
    assert payload["error"] == "out_of_range"


def test_no_active_lines_refused(factory: Cli) -> None:
    factory.ok("sewing-line transition", key="L-1", to="idle")
    payload = factory.refused("planning dispatch-board", as_of="2026-03-30")
    assert payload["error"] == "no_active_lines"


def test_second_line_pools_capacity(factory: Cli) -> None:
    factory.create("sewing-line", code="L-2", name="Line 2", operators=25, shift_minutes=480)
    payload = board(factory, "2026-03-31")
    assert payload["active_lines"] == 2
    assert payload["daily_capacity_minutes"] == "19200.00"
    (second_line_row,) = payload["rows"]
    # 1 / (12500 / 19200) = 1.536: the second line rescues the date.
    assert second_line_row["critical_ratio"] == "1.536"
    assert payload["verdict"] == "feasible"


def test_open_work_ratio_none_when_finished() -> None:
    work = OpenWork(
        po="PO-X",
        buyer="B-01",
        style="ST-100",
        ship_date=date(2026, 4, 1),
        quantity=100,
        produced=100,
        smv_minutes=Decimal("12.5"),
    )
    assert work.remaining_pieces == 0
    assert work.remaining_minutes == 0
    assert work.critical_ratio(date(2026, 3, 30), Decimal(9600)) is None


def test_dispatch_commands_require_actor(factory: Cli) -> None:
    payload = factory.unusable("planning dispatch-board", as_of="2026-03-30", actor=None)
    # --actor is a required argument: argparse usage text, exit 2.
    assert isinstance(payload, str)
    assert "--actor" in payload


def report(factory: Cli, name: str, as_of: str = "2026-03-30") -> dict:
    return factory.ok("report run", name=name, as_of=as_of)


def test_remaining_work_report(factory: Cli) -> None:
    payload = report(factory, "remaining-work-by-order")
    assert payload["total"] == 1
    (row,) = payload["rows"]
    assert row["po"] == "PO-1"
    assert row["buyer"] == "B-01"
    assert row["quantity"] == 1000
    assert row["produced"] == 0
    assert row["remaining_pieces"] == 1000
    assert row["remaining_minutes"] == 12500.0
    assert row["days_to_ship"] == 2
    produce(factory, 500, entry_date="2026-03-30")
    (row,) = report(factory, "remaining-work-by-order")["rows"]
    assert row["produced"] == 500
    assert row["remaining_pieces"] == 500
    assert row["remaining_minutes"] == 6250.0


def test_line_capacity_book_report(factory: Cli) -> None:
    payload = report(factory, "line-capacity-book")
    (line_capacity_row,) = payload["rows"]
    assert line_capacity_row["line"] == "L-1"
    assert line_capacity_row["operators"] == 25
    assert line_capacity_row["shift_minutes"] == 480
    assert line_capacity_row["staffed_minutes"] == 12000
    assert line_capacity_row["status"] == "active"


def test_production_recent_days_window(factory: Cli) -> None:
    produce(factory, 500, entry_date="2026-03-30", defects=10)
    produce(factory, 300, entry_date="2026-03-01", hour=10, defects=3)
    payload = report(factory, "production-recent-days")
    # The 2026-03-01 entry is outside the fourteen-day window ending
    # 2026-03-30, so only the recent day reports.
    assert payload["total"] == 1
    (production_recent_row,) = payload["rows"]
    assert production_recent_row["entry_date"] == "2026-03-30"
    assert production_recent_row["produced"] == 500
    assert production_recent_row["defects"] == 10
    assert production_recent_row["lines_reporting"] == 1
