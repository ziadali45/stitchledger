"""Critical-path analysis on the TNA status board and its delay simulation.

The stored TNA model has no dependency/duration columns, so the board
runs CPM over the declared planned-date sequence (see the assumption
stated in the payload). The generic pass engine is pinned against a
hand-computed branching network; the board outcomes are table-driven
through the real CLI against the seeded PO-1 (ship date 2026-04-01).
"""

from __future__ import annotations

import pytest

from stitchledger.domain_tna_schedule import MilestoneNode, critical_path
from tests.conftest import Cli, refused_call

# Hand-computed network: A(3) -> B(2) and A -> C(4), both -> D(1).
# Forward: A 0-3, B 3-5, C 3-7, D 7-8 (projected finish day 8).
# Backward from day 8: D LS 7, C LF 7/LS 3, B LF 7/LS 5, A LF 3/LS 0.
# Float: A 0, B 2, C 0, D 0 — the driving path is A-C-D.
BRANCHING = (
    MilestoneNode("A", 3),
    MilestoneNode("B", 2, ("A",)),
    MilestoneNode("C", 4, ("A",)),
    MilestoneNode("D", 1, ("B", "C")),
)


@pytest.mark.parametrize(
    ("deadline", "expected"),
    [
        (
            8,
            {
                "A": (0, 3, 0, 3, 0, True),
                "B": (3, 5, 5, 7, 2, False),
                "C": (3, 7, 3, 7, 0, True),
                "D": (7, 8, 7, 8, 0, True),
            },
        ),
        # A deadline two days past the projected finish adds two days of
        # float everywhere; the driving path is unchanged.
        (
            10,
            {
                "A": (0, 3, 2, 5, 2, True),
                "B": (3, 5, 7, 9, 4, False),
                "C": (3, 7, 5, 9, 2, True),
                "D": (7, 8, 9, 10, 2, True),
            },
        ),
        # A deadline before the projected finish drives float negative.
        (
            6,
            {
                "A": (0, 3, -2, 1, -2, True),
                "B": (3, 5, 3, 5, 0, False),
                "C": (3, 7, 1, 5, -2, True),
                "D": (7, 8, 5, 6, -2, True),
            },
        ),
    ],
)
def test_critical_path_branching_network_oracle(deadline: int, expected: dict) -> None:
    schedule = critical_path(BRANCHING, deadline_day=deadline)
    assert [s.name for s in schedule] == ["A", "B", "C", "D"]
    for entry in schedule:
        assert (
            entry.earliest_start_day,
            entry.earliest_finish_day,
            entry.latest_start_day,
            entry.latest_finish_day,
            entry.total_float_days,
            entry.critical,
        ) == expected[entry.name]


def test_critical_path_release_floor_shifts_start_with_finish() -> None:
    # A needs 2 days but cannot finish before day 5, so it runs 3-5;
    # B follows for 3 days to the day-8 deadline. Both are critical.
    schedule = critical_path(
        (MilestoneNode("A", 2, release_finish_day=5), MilestoneNode("B", 3, ("A",))), deadline_day=8
    )
    assert [
        (s.earliest_start_day, s.earliest_finish_day, s.total_float_days, s.critical)
        for s in schedule
    ] == [(3, 5, 0, True), (5, 8, 0, True)]


@pytest.mark.parametrize(
    ("nodes", "code"),
    [
        ((MilestoneNode("A", 1, ("B",)), MilestoneNode("B", 1, ("A",))), "cpm_cycle"),
        ((MilestoneNode("A", 1, ("ghost",)),), "cpm_unknown_predecessor"),
        ((MilestoneNode("A", 1), MilestoneNode("A", 2)), "cpm_duplicate_milestone"),
        ((MilestoneNode("A", -1),), "out_of_range"),
        (
            (MilestoneNode("A", 1, release_finish_day=2, fixed_finish_day=3),),
            "cpm_conflicting_finish",
        ),
    ],
)
def test_critical_path_refuses_malformed_networks(nodes: tuple, code: str) -> None:
    error = refused_call(critical_path, nodes, deadline_day=10)
    assert error.code == code


def _chain(factory: Cli, *rows: dict) -> None:
    """Custom three-milestone chain ending 10 days before the ship date."""
    defaults = (
        {"name": "alpha", "planned_date": "2026-03-02"},
        {"name": "beta", "planned_date": "2026-03-12"},
        {"name": "gamma", "planned_date": "2026-03-22"},
    )
    for default, override in zip(defaults, rows, strict=False):
        fields = {**default, **override}
        status = fields.pop("status", None)
        created = factory.tna_task(**fields)
        if status is not None:
            factory.ok("tna-task transition", key=str(created["id"]), to=status)
    for default in defaults[len(rows) :]:
        factory.tna_task(**default)


def test_generated_tna_on_plan_has_zero_float_and_names_every_milestone(factory: Cli) -> None:
    factory.ok("purchase-order tna-generate", key="PO-1")
    status = factory.ok("purchase-order tna-status", key="PO-1", as_of="2025-11-01")
    board = status["critical_path"]
    assert board["projected_finish"] == "2026-04-01"
    assert board["ship_date"] == "2026-04-01"
    assert board["buffer_days"] == 0
    assert board["ship_date_breaks"] is False
    assert board["simulation"] is None
    assert len(board["critical_milestones"]) == 12
    assert board["critical_milestones"][0] == "order_confirmation"
    assert board["critical_milestones"][-1] == "shipment"
    assert {m["total_float_days"] for m in board["milestones"]} == {0}
    assert all(m["critical"] for m in board["milestones"])


def test_custom_chain_float_is_the_buffer_to_ship(factory: Cli) -> None:
    _chain(factory)
    board = factory.ok("purchase-order tna-status", key="PO-1", as_of="2026-02-01")["critical_path"]
    assert board["projected_finish"] == "2026-03-22"
    assert board["buffer_days"] == 10
    assert board["critical_milestones"] == ["alpha", "beta", "gamma"]
    assert [
        (m["name"], m["lead_days"], m["total_float_days"], m["latest_finish"])
        for m in board["milestones"]
    ] == [
        ("alpha", 0, 10, "2026-03-12"),
        ("beta", 10, 10, "2026-03-22"),
        ("gamma", 10, 10, "2026-04-01"),
    ]


@pytest.mark.parametrize(
    ("delay_days", "projected", "buffer", "breaks", "slipped"),
    [
        (4, "2026-03-26", 6, False, [("beta", "2026-03-16", 4), ("gamma", "2026-03-26", 4)]),
        (12, "2026-04-03", -2, True, [("beta", "2026-03-24", 12), ("gamma", "2026-04-03", 12)]),
    ],
)
def test_delay_simulation_slips_successors_and_judges_ship_date(
    factory: Cli, delay_days: int, projected: str, buffer: int, breaks: bool, slipped: list
) -> None:
    _chain(factory)
    before = factory.ok("tna-task list", limit=50)["rows"]
    status = factory.ok(
        "purchase-order tna-status",
        key="PO-1",
        as_of="2026-02-01",
        delay_milestone="beta",
        delay_days=delay_days,
    )
    simulation = status["critical_path"]["simulation"]
    assert simulation["delay_milestone"] == "beta"
    assert simulation["delay_days"] == delay_days
    assert simulation["baseline_projected_finish"] == "2026-03-22"
    assert simulation["projected_finish"] == projected
    assert simulation["buffer_days"] == buffer
    assert simulation["ship_date_breaks"] is breaks
    assert simulation["absorbed_days"] == 0
    assert [
        (s["name"], s["projected_finish"], s["slip_days"]) for s in simulation["slipped_milestones"]
    ] == slipped
    # The simulation writes nothing: stored milestones are untouched.
    assert factory.ok("tna-task list", limit=50)["rows"] == before


def test_delay_on_generated_tna_breaks_ship_date(factory: Cli) -> None:
    factory.ok("purchase-order tna-generate", key="PO-1")
    status = factory.ok(
        "purchase-order tna-status",
        key="PO-1",
        as_of="2025-11-01",
        delay_milestone="fabric_inhouse",
        delay_days=5,
    )
    simulation = status["critical_path"]["simulation"]
    assert simulation["projected_finish"] == "2026-04-06"
    assert simulation["buffer_days"] == -5
    assert simulation["ship_date_breaks"] is True
    assert [s["name"] for s in simulation["slipped_milestones"]] == [
        "fabric_inhouse",
        "trim_inhouse",
        "pp_sample_approval",
        "cutting_start",
        "sewing_start",
        "inline_inspection",
        "finishing_complete",
        "final_audit",
        "shipment",
    ]
    assert {s["slip_days"] for s in simulation["slipped_milestones"]} == {5}


@pytest.mark.parametrize(
    ("rows", "as_of", "projected", "buffer", "critical"),
    [
        # Alpha done five days late pushes beta and gamma five days out;
        # the remaining float is the surviving buffer, alpha is not named.
        (
            ({"status": "done", "done_date": "2026-03-07"},),
            "2026-03-08",
            "2026-03-27",
            5,
            ["beta", "gamma"],
        ),
        # Alpha still open three days past plan cannot finish in the past,
        # so the chain re-projects from as_of.
        ((), "2026-03-05", "2026-03-25", 7, ["alpha", "beta", "gamma"]),
        # A waived alpha passes the chain through at no lead time.
        (({"status": "waived"},), "2026-02-01", "2026-03-22", 10, ["beta", "gamma"]),
    ],
)
def test_actuals_and_as_of_reproject_the_chain(
    factory: Cli, rows: tuple, as_of: str, projected: str, buffer: int, critical: list
) -> None:
    _chain(factory, *rows)
    board = factory.ok("purchase-order tna-status", key="PO-1", as_of=as_of)["critical_path"]
    assert board["projected_finish"] == projected
    assert board["buffer_days"] == buffer
    assert board["ship_date_breaks"] is False
    assert board["critical_milestones"] == critical
    assert {m["total_float_days"] for m in board["milestones"]} == {buffer}


def test_no_tna_board_is_none_and_delay_refuses(factory: Cli) -> None:
    status = factory.ok("purchase-order tna-status", key="PO-1", as_of="2026-02-01")
    assert status["critical_path"] is None
    factory.refused(
        "purchase-order tna-status",
        key="PO-1",
        as_of="2026-02-01",
        delay_milestone="beta",
        delay_days=3,
        error="unknown_milestone",
    )


@pytest.mark.parametrize(
    ("fields", "expect", "code"),
    [
        ({"delay_milestone": "ghost", "delay_days": 3}, 1, "unknown_milestone"),
        ({"delay_milestone": "beta"}, 2, "delay_pair_required"),
        ({"delay_days": 3}, 2, "delay_pair_required"),
        ({"delay_milestone": "beta", "delay_days": -3}, 2, "out_of_range"),
        ({"delay_milestone": "beta", "delay_days": 3651}, 2, "out_of_range"),
    ],
)
def test_delay_flag_refusals(factory: Cli, fields: dict, expect: int, code: str) -> None:
    _chain(factory)
    factory.refused(
        "purchase-order tna-status",
        key="PO-1",
        as_of="2026-02-01",
        expect=expect,
        error=code,
        **fields,
    )


@pytest.mark.parametrize("status", ["done", "waived"])
def test_delaying_a_closed_milestone_refuses(factory: Cli, status: str) -> None:
    _chain(factory, {"status": status})
    payload = factory.refused(
        "purchase-order tna-status",
        key="PO-1",
        as_of="2026-02-01",
        delay_milestone="alpha",
        delay_days=3,
        error="milestone_not_delayable",
    )
    assert payload["details"]["status"] == status
