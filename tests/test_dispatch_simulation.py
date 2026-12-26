"""Dispatch what-if simulation outcomes on the seeded factory.

Seeded arithmetic, stated once: PO-1 is 1000 pieces at 12.5 SMV
minutes shipping 2026-04-01, so 12500 remaining minutes; line L-1
staffs 25 operators on a 480-minute shift, so baseline pooled
capacity at the default 8000bp efficiency is 25 * 480 * 0.8 = 9600
minutes a day. From 2026-03-31 the baseline finish is therefore
ceil(12500 / 9600) = 2 business days out, 2026-04-02, one business
day late; any simulated capacity above 12500 finishes 2026-04-01.
"""

from __future__ import annotations

import sqlite3

from tests.conftest import Cli, assert_fields, outcome_run


def sequence(factory: Cli, as_of: str, outcome: str = "ok", **fields: object) -> dict:
    return outcome_run(factory, outcome)("planning dispatch-sequence", as_of=as_of, **fields)


def test_plain_sequence_is_the_baseline_unflagged(factory: Cli) -> None:
    payload = sequence(factory, "2026-03-30")
    assert_fields(payload, verdict="on_time")
    assert payload["simulated"] is False
    assert_fields(
        payload,
        extra_operators=0,
        overtime_minutes=0,
        exclude_line="",
        baseline_daily_capacity_minutes="9600.00",
        simulated_daily_capacity_minutes="9600.00",
        daily_capacity_minutes="9600.00",
        baseline_verdict="on_time",
        simulated_verdict="on_time",
    )
    assert payload["verdict_changed"] is False
    assert_fields(payload, rescued_orders=[], newly_late_orders=[])
    (row,) = payload["rows"]
    assert row["simulated"] is False
    assert_fields(
        row,
        baseline_finish_date="2026-04-01",
        simulated_finish_date="2026-04-01",
        finish_date="2026-04-01",
        baseline_state="on_time",
        simulated_state="on_time",
        state_change="unchanged",
    )


def test_extra_operators_rescue_a_late_order(factory: Cli) -> None:
    baseline = sequence(factory, "2026-03-31", outcome="negative")
    assert baseline["verdict"] == "late"
    assert baseline["rows"][0]["finish_date"] == "2026-04-02"
    # 25 extra operators double the headcount at the same shift:
    # staffed 50 * 480 = 24000, capacity 24000 * 0.8 = 19200.
    payload = sequence(factory, "2026-03-31", extra_operators=25)
    assert_fields(payload, verdict="on_time")
    assert payload["simulated"] is True
    assert_fields(
        payload,
        extra_operators=25,
        baseline_daily_capacity_minutes="9600.00",
        simulated_daily_capacity_minutes="19200.00",
        daily_capacity_minutes="19200.00",
        baseline_verdict="late",
        simulated_verdict="on_time",
    )
    assert payload["verdict_changed"] is True
    assert_fields(
        payload,
        baseline_late_orders=["PO-1"],
        simulated_late_orders=[],
        late_orders=[],
        rescued_orders=["PO-1"],
        newly_late_orders=[],
        baseline_total_tardiness_business_days=1,
        simulated_total_tardiness_business_days=0,
    )
    (row,) = payload["rows"]
    assert row["simulated"] is True
    assert_fields(
        row,
        baseline_finish_date="2026-04-02",
        baseline_tardiness_business_days=1,
        baseline_state="late",
        simulated_finish_date="2026-04-01",
        finish_date="2026-04-01",
        simulated_tardiness_business_days=0,
        simulated_state="on_time",
        state_change="late_to_on_time",
    )


def test_overtime_minutes_lengthen_every_operators_day(factory: Cli) -> None:
    # 120 overtime minutes: staffed 25 * 600 = 15000, capacity
    # 12000 -- still short of the 12500 remaining, so still late and
    # the verdict honestly does not move.
    short = sequence(factory, "2026-03-31", outcome="negative", overtime_minutes=120)
    assert_fields(
        short, simulated_daily_capacity_minutes="12000.00", verdict="late", baseline_verdict="late"
    )
    assert short["verdict_changed"] is False
    assert short["rescued_orders"] == []
    assert short["rows"][0]["simulated_finish_date"] == "2026-04-02"
    # 240 overtime minutes: staffed 25 * 720 = 18000, capacity 14400,
    # which covers the remaining work inside one business day.
    payload = sequence(factory, "2026-03-31", overtime_minutes=240)
    assert_fields(payload, simulated_daily_capacity_minutes="14400.00", verdict="on_time")
    assert payload["verdict_changed"] is True
    assert payload["rescued_orders"] == ["PO-1"]
    assert payload["rows"][0]["simulated_finish_date"] == "2026-04-01"
    assert payload["rows"][0]["baseline_finish_date"] == "2026-04-02"


def test_extra_operators_and_overtime_combine_exactly(factory: Cli) -> None:
    # Headcount 30, each day 480 + 60 overtime: staffed 30 * 540 =
    # 16200, capacity 16200 * 0.8 = 12960, just over the 12500 left.
    payload = sequence(factory, "2026-03-31", extra_operators=5, overtime_minutes=60)
    assert_fields(
        payload,
        simulated_daily_capacity_minutes="12960.00",
        verdict="on_time",
        rescued_orders=["PO-1"],
    )


def test_extra_operators_work_the_floors_average_shift(factory: Cli) -> None:
    # A second, shorter line makes the average shift a real question:
    # staffed 25 * 480 + 25 * 240 = 18000 over 50 operators is a
    # 360-minute average day, so 10 extra operators add 3600 staffed
    # minutes and capacity is 21600 * 0.8 = 17280.
    factory.sewing_line("L-2", name="Line 2", operators=25, shift_minutes=240)
    payload = sequence(factory, "2026-03-31", extra_operators=10)
    assert_fields(
        payload,
        baseline_daily_capacity_minutes="14400.00",
        simulated_daily_capacity_minutes="17280.00",
        active_lines=2,
        simulated_active_lines=2,
    )


def test_exclude_line_makes_an_on_time_order_late(factory: Cli) -> None:
    factory.sewing_line("L-2", name="Line 2", operators=25, shift_minutes=480)
    baseline = sequence(factory, "2026-03-31")
    assert_fields(baseline, daily_capacity_minutes="19200.00", verdict="on_time")
    # Without L-2 the floor is L-1 alone again: capacity 9600, the
    # finish slips past the ship date, and the movement is stated
    # in the losing direction, not only the rescuing one.
    payload = sequence(factory, "2026-03-31", outcome="negative", exclude_line="L-2")
    assert_fields(payload, verdict="late")
    assert payload["simulated"] is True
    assert_fields(
        payload,
        exclude_line="L-2",
        active_lines=2,
        simulated_active_lines=1,
        baseline_daily_capacity_minutes="19200.00",
        simulated_daily_capacity_minutes="9600.00",
        baseline_verdict="on_time",
        simulated_verdict="late",
    )
    assert payload["verdict_changed"] is True
    assert_fields(
        payload,
        baseline_late_orders=[],
        simulated_late_orders=["PO-1"],
        rescued_orders=[],
        newly_late_orders=["PO-1"],
    )
    (row,) = payload["rows"]
    assert row["simulated"] is True
    assert_fields(
        row,
        baseline_finish_date="2026-04-01",
        simulated_finish_date="2026-04-02",
        state_change="on_time_to_late",
    )


def test_simulation_keeps_sequence_order_and_moves_one_order(factory: Cli) -> None:
    # PO-2 is 25000 minutes shipping 2026-04-08. Largest-work runs it
    # first; baseline PO-1 then finishes 2026-04-03, two days late.
    # Doubling capacity moves both finishes earlier but cannot
    # reorder the sequence, and only PO-1 changes state.
    factory.purchase_order("PO-2", quantity=2000, ship_date="2026-04-08")
    payload = sequence(factory, "2026-03-30", rule="largest_work", extra_operators=25)
    assert_fields(
        payload,
        verdict="on_time",
        baseline_verdict="late",
        rescued_orders=["PO-1"],
        newly_late_orders=[],
    )
    first, second = payload["rows"]
    assert [first["po"], second["po"]] == ["PO-2", "PO-1"]
    assert [first["position"], second["position"]] == [1, 2]
    # ceil(25000 / 19200) = 2 business days; baseline ceil(/9600) = 3.
    assert_fields(
        first,
        baseline_finish_date="2026-04-02",
        simulated_finish_date="2026-04-01",
        state_change="unchanged",
    )
    # Cumulative 37500: ceil(/19200) = 2, baseline ceil(/9600) = 4.
    assert_fields(
        second,
        baseline_finish_date="2026-04-03",
        baseline_tardiness_business_days=2,
        simulated_finish_date="2026-04-01",
        state_change="late_to_on_time",
    )


def test_efficiency_applies_to_baseline_and_simulation_alike(factory: Cli) -> None:
    # Efficiency is the plan's assumption, not the change questioned:
    # at 10000bp the baseline is 12000 and 25 extra operators make
    # the simulated floor 24000, both at that same efficiency.
    payload = sequence(factory, "2026-03-31", efficiency_bp=10000, extra_operators=25)
    assert_fields(
        payload,
        efficiency_bp=10000,
        baseline_daily_capacity_minutes="12000.00",
        simulated_daily_capacity_minutes="24000.00",
        baseline_verdict="late",
        verdict="on_time",
    )


def _table_counts(factory: Cli) -> dict[str, int]:
    queries = {
        "audit_log": "SELECT COUNT(*) FROM audit_log",
        "sewing_lines": "SELECT COUNT(*) FROM sewing_lines",
        "purchase_orders": "SELECT COUNT(*) FROM purchase_orders",
        "production_entries": "SELECT COUNT(*) FROM production_entries",
    }
    with sqlite3.connect(factory.db_path) as conn:
        return {table: conn.execute(query).fetchone()[0] for table, query in queries.items()}


def test_simulation_writes_nothing_and_baseline_is_unchanged(factory: Cli) -> None:
    factory.sewing_line("L-2", name="Line 2", operators=25, shift_minutes=480)
    before_payload = sequence(factory, "2026-03-31")
    before_counts = _table_counts(factory)
    # Every simulation lever at once, in both directions.
    sequence(factory, "2026-03-31", extra_operators=25, overtime_minutes=120)
    sequence(factory, "2026-03-31", outcome="negative", exclude_line="L-2")
    # No rows written, no audit rows appended, and the plain answer
    # afterwards is byte-for-byte the answer from before: the
    # questioned floor never became the real one.
    assert _table_counts(factory) == before_counts
    assert sequence(factory, "2026-03-31") == before_payload


def test_out_of_range_simulation_arguments_are_unusable(factory: Cli) -> None:
    for fields in (
        {"extra_operators": -1},
        {"extra_operators": 1001},
        {"overtime_minutes": -5},
        {"overtime_minutes": 481},
    ):
        payload = factory.unusable("planning dispatch-sequence", as_of="2026-03-31", **fields)
        assert isinstance(payload, dict), fields
        assert payload["error"] == "out_of_range", fields


def test_exclude_line_must_name_an_active_line(factory: Cli) -> None:
    unknown = sequence(factory, "2026-03-31", outcome="refused", exclude_line="L-99")
    assert unknown["error"] == "exclude_line_not_active"
    # A line that exists but is idle is not on the floor to exclude.
    factory.sewing_line("L-2", name="Line 2", operators=25, shift_minutes=480)
    factory.ok("sewing-line transition", key="L-2", to="idle")
    idle = sequence(factory, "2026-03-31", outcome="refused", exclude_line="L-2")
    assert idle["error"] == "exclude_line_not_active"


def test_excluding_the_only_line_refuses_no_capacity(factory: Cli) -> None:
    payload = sequence(factory, "2026-03-31", outcome="refused", exclude_line="L-1")
    assert payload["error"] == "no_active_lines"
    # Extra operators join a line's shift; they do not replace the
    # only line, so the refusal stands with them stated too.
    with_extras = sequence(
        factory, "2026-03-31", outcome="refused", exclude_line="L-1", extra_operators=25
    )
    assert with_extras["error"] == "no_active_lines"


def test_zero_efficiency_simulation_still_refused(factory: Cli) -> None:
    payload = sequence(
        factory, "2026-03-31", outcome="refused", efficiency_bp=0, extra_operators=25
    )
    assert payload["error"] == "zero_efficiency"


def test_simulation_still_requires_an_actor(factory: Cli) -> None:
    payload = factory.unusable(
        "planning dispatch-sequence", as_of="2026-03-31", extra_operators=25, actor=None
    )
    # --actor is a required argument: argparse usage text, exit 2,
    # exactly as on the plain sequence.
    assert isinstance(payload, str)
    assert "--actor" in payload
