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
    board_feasible_payload = board(factory, "2026-03-30")
    assert board_feasible_payload["verdict"] == "feasible"
    assert board_feasible_payload["active_lines"] == 1
    assert board_feasible_payload["daily_capacity_minutes"] == "9600.00"
    assert board_feasible_payload["open_orders"] == 1
    assert board_feasible_payload["finished_orders"] == []
    assert board_feasible_payload["expedite_orders"] == []
    assert board_feasible_payload["total_remaining_minutes"] == "12500.00"
    (board_feasible_row,) = board_feasible_payload["rows"]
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
    board_expedite_payload = factory.negative("planning dispatch-board", as_of="2026-03-31")
    assert board_expedite_payload["verdict"] == "expedite"
    assert board_expedite_payload["expedite_orders"] == ["PO-1"]
    (board_expedite_row,) = board_expedite_payload["rows"]
    assert board_expedite_row["business_days_left"] == 1
    # 1 / 1.302083... = 0.768.
    assert board_expedite_row["critical_ratio"] == "0.768"
    assert board_expedite_row["state"] == "expedite"


def test_board_tight_band(factory: Cli) -> None:
    # At 10000bp efficiency capacity is 12000/day: work days 1.042,
    # one day left gives ratio 0.960 (expedite); two days gives
    # 1.920 (feasible). The tight band needs ratio in [1, 1.5):
    # 7000bp -> 8400/day, work days 1.488, two days -> 1.344 tight.
    board_tight_payload = factory.negative(
        "planning dispatch-board", as_of="2026-03-30", efficiency_bp=7000
    )
    assert board_tight_payload["verdict"] == "tight"
    assert board_tight_payload["daily_capacity_minutes"] == "8400.00"
    (board_tight_row,) = board_tight_payload["rows"]
    assert board_tight_row["critical_ratio"] == "1.344"
    assert board_tight_row["state"] == "tight"
    assert board_tight_payload["expedite_orders"] == []


def test_production_reduces_remaining_work(factory: Cli) -> None:
    produce(factory, 500, entry_date="2026-03-30")
    production_reduces_payload = board(factory, "2026-03-31")
    (production_reduces_row,) = production_reduces_payload["rows"]
    assert production_reduces_row["remaining_pieces"] == 500
    assert production_reduces_row["remaining_minutes"] == "6250.00"
    # 1 / (6250 / 9600) = 1.536, feasible again.
    assert production_reduces_row["critical_ratio"] == "1.536"
    assert production_reduces_payload["verdict"] == "feasible"


def test_finished_order_leaves_the_ranking(factory: Cli) -> None:
    produce(factory, 1000, entry_date="2026-03-30")
    finished_order_payload = board(factory, "2026-03-31")
    assert finished_order_payload["verdict"] == "clear"
    assert finished_order_payload["rows"] == []
    assert finished_order_payload["finished_orders"] == ["PO-1"]
    assert finished_order_payload["total_remaining_minutes"] == "0.00"


def test_overproduction_never_negative_remaining(factory: Cli) -> None:
    produce(factory, 1100, entry_date="2026-03-30")
    overproduction_never_payload = board(factory, "2026-03-31")
    assert overproduction_never_payload["finished_orders"] == ["PO-1"]
    assert overproduction_never_payload["rows"] == []


def second_order(factory: Cli) -> None:
    # PO-2: 2000 pieces of the same style shipping 2026-04-08, so
    # 25000 remaining minutes and 7 business days from 2026-03-30.
    factory.create("purchase-order", code="PO-2", quantity=2000, ship_date="2026-04-08")


def test_board_ranks_most_urgent_first(factory: Cli) -> None:
    second_order(factory)
    board_ranks_payload = board(factory, "2026-03-30")
    assert [row["po"] for row in board_ranks_payload["rows"]] == ["PO-1", "PO-2"]
    po2 = board_ranks_payload["rows"][1]
    assert po2["remaining_minutes"] == "25000.00"
    assert po2["business_days_left"] == 7
    # 7 / (25000 / 9600 = 2.604) = 2.688.
    assert po2["critical_ratio"] == "2.688"
    assert board_ranks_payload["total_remaining_minutes"] == "37500.00"
    assert board_ranks_payload["open_orders"] == 2


def test_sequence_critical_ratio_finishes_both_on_time(factory: Cli) -> None:
    second_order(factory)
    sequence_critical_payload = factory.ok("planning dispatch-sequence", as_of="2026-03-30")
    assert sequence_critical_payload["verdict"] == "on_time"
    assert sequence_critical_payload["rule"] == "critical_ratio"
    assert sequence_critical_payload["late_orders"] == []
    assert sequence_critical_payload["total_tardiness_business_days"] == 0
    first, second = sequence_critical_payload["rows"]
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
    sequence_largest_payload = factory.negative(
        "planning dispatch-sequence", as_of="2026-03-30", rule="largest_work"
    )
    assert sequence_largest_payload["verdict"] == "late"
    assert sequence_largest_payload["late_orders"] == ["PO-1"]
    assert sequence_largest_payload["total_tardiness_business_days"] == 2
    assert sequence_largest_payload["worst_tardiness_business_days"] == 2
    first, second = sequence_largest_payload["rows"]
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
        sequence_earliest_payload = factory.ok(
            "planning dispatch-sequence", as_of="2026-03-30", rule=rule
        )
        assert [row["po"] for row in sequence_earliest_payload["rows"]] == ["PO-1", "PO-2"], rule
        assert sequence_earliest_payload["verdict"] == "on_time", rule


def test_sequence_unknown_rule_is_unusable(factory: Cli) -> None:
    sequence_unknown_payload = factory.unusable(
        "planning dispatch-sequence", as_of="2026-03-30", rule="random"
    )
    assert isinstance(sequence_unknown_payload, dict)
    assert sequence_unknown_payload["error"] == "bad_choice"


def test_expedite_plan_shortfall_and_uplift(factory: Cli) -> None:
    expedite_plan_payload = factory.negative("planning expedite-plan", as_of="2026-03-31")
    assert expedite_plan_payload["verdict"] == "overtime_short"
    assert expedite_plan_payload["expedite_orders"] == 1
    assert expedite_plan_payload["overdue_orders"] == []
    # Shortfall 12500 - 9600 = 2900; uplift 2900/9600 = 3020.83bp,
    # rounded up to 3021bp so the stated figure actually covers it.
    assert expedite_plan_payload["worst_required_uplift_bp"] == 3021
    (expedite_plan_row,) = expedite_plan_payload["rows"]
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
    expedite_plan_payload = factory.negative("planning expedite-plan", as_of="2026-04-02")
    assert expedite_plan_payload["verdict"] == "overdue_present"
    assert expedite_plan_payload["overdue_orders"] == ["PO-1"]
    assert expedite_plan_payload["worst_required_uplift_bp"] is None
    (expedite_plan_row,) = expedite_plan_payload["rows"]
    assert expedite_plan_row["state"] == "overdue"
    assert expedite_plan_row["business_days_left"] == -1
    assert expedite_plan_row["required_uplift_bp"] is None
    assert expedite_plan_row["shortfall_minutes"] == "12500.00"


def test_expedite_plan_none_needed(factory: Cli) -> None:
    expedite_plan_payload = factory.ok("planning expedite-plan", as_of="2026-03-30")
    assert expedite_plan_payload["verdict"] == "no_expedite"
    assert expedite_plan_payload["rows"] == []
    assert expedite_plan_payload["expedite_orders"] == 0


def test_zero_efficiency_refused(factory: Cli) -> None:
    zero_efficiency_payload = factory.refused(
        "planning dispatch-board", as_of="2026-03-30", efficiency_bp=0
    )
    assert zero_efficiency_payload["error"] == "zero_efficiency"


def test_efficiency_above_10000bp_unusable(factory: Cli) -> None:
    efficiency_above_payload = factory.unusable(
        "planning dispatch-board", as_of="2026-03-30", efficiency_bp=10001
    )
    assert isinstance(efficiency_above_payload, dict)
    assert efficiency_above_payload["error"] == "out_of_range"


def test_no_active_lines_refused(factory: Cli) -> None:
    factory.ok("sewing-line transition", key="L-1", to="idle")
    no_active_payload = factory.refused("planning dispatch-board", as_of="2026-03-30")
    assert no_active_payload["error"] == "no_active_lines"


def test_second_line_pools_capacity(factory: Cli) -> None:
    factory.create("sewing-line", code="L-2", name="Line 2", operators=25, shift_minutes=480)
    second_line_payload = board(factory, "2026-03-31")
    assert second_line_payload["active_lines"] == 2
    assert second_line_payload["daily_capacity_minutes"] == "19200.00"
    (second_line_row,) = second_line_payload["rows"]
    # 1 / (12500 / 19200) = 1.536: the second line rescues the date.
    assert second_line_row["critical_ratio"] == "1.536"
    assert second_line_payload["verdict"] == "feasible"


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
    dispatch_commands_payload = factory.unusable(
        "planning dispatch-board", as_of="2026-03-30", actor=None
    )
    # --actor is a required argument: argparse usage text, exit 2.
    assert isinstance(dispatch_commands_payload, str)
    assert "--actor" in dispatch_commands_payload


def report(factory: Cli, name: str, as_of: str = "2026-03-30") -> dict:
    return factory.ok("report run", name=name, as_of=as_of)


def test_remaining_work_report(factory: Cli) -> None:
    remaining_work_payload = report(factory, "remaining-work-by-order")
    assert remaining_work_payload["total"] == 1
    (row,) = remaining_work_payload["rows"]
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
    line_capacity_payload = report(factory, "line-capacity-book")
    (line_capacity_row,) = line_capacity_payload["rows"]
    assert line_capacity_row["line"] == "L-1"
    assert line_capacity_row["operators"] == 25
    assert line_capacity_row["shift_minutes"] == 480
    assert line_capacity_row["staffed_minutes"] == 12000
    assert line_capacity_row["status"] == "active"


def test_production_recent_days_window(factory: Cli) -> None:
    produce(factory, 500, entry_date="2026-03-30", defects=10)
    produce(factory, 300, entry_date="2026-03-01", hour=10, defects=3)
    production_recent_payload = report(factory, "production-recent-days")
    # The 2026-03-01 entry is outside the fourteen-day window ending
    # 2026-03-30, so only the recent day reports.
    assert production_recent_payload["total"] == 1
    (production_recent_row,) = production_recent_payload["rows"]
    assert production_recent_row["entry_date"] == "2026-03-30"
    assert production_recent_row["produced"] == 500
    assert production_recent_row["defects"] == 10
    assert production_recent_row["lines_reporting"] == 1
