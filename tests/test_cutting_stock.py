"""Cutting-stock solver and board: exact lays, stranded remnants, shortfall."""

from __future__ import annotations

from decimal import Decimal

from tests.conftest import Cli, inspect_roll_ok, refused_call

from stitchledger.domain_cutting_stock import plan_cutting_stock


def candidates(*rolls: tuple[str, str]) -> list[tuple[str, str, Decimal]]:
    return [(code, "S1", Decimal(metres)) for code, metres in rolls]


def make_roll(factory: Cli, code: str, metres: str, shade: str = "S1") -> None:
    factory.fabric_roll(code, shade_lot=shade, length_m=metres, received_date="2026-01-10")
    inspect_roll_ok(factory, code, metres)


def test_solver_exact_plan_leaves_no_stranded_remnant() -> None:
    plan = plan_cutting_stock(
        candidates(("R-A", "62"), ("R-B", "55"), ("R-C", "45"), ("R-D", "40")), Decimal(10), 10
    )
    assert plan.method == "exact_search"
    assert plan.lays_planned == 10
    assert plan.shortfall_lays == 0
    assert plan.stranded_m == 0
    assert [(cut.code, cut.lays, str(cut.remnant_m)) for cut in plan.cuts] == [
        ("R-A", 5, "12"),
        ("R-B", 4, "15"),
        ("R-C", 1, "35"),
    ]
    assert plan.reusable_m == Decimal(62)
    assert plan.used_m == Decimal(100)


def test_solver_prefers_fewer_rolls_at_equal_stranding() -> None:
    plan = plan_cutting_stock(
        candidates(("R-A", "100"), ("R-B", "50"), ("R-C", "50")), Decimal(10), 10
    )
    assert [cut.code for cut in plan.cuts] == ["R-A"]
    assert plan.stranded_m == 0


def test_solver_shortfall_takes_every_available_lay() -> None:
    plan = plan_cutting_stock(
        candidates(("R-A", "62"), ("R-B", "55"), ("R-C", "45"), ("R-D", "40")), Decimal(10), 25
    )
    assert plan.lays_planned == 19
    assert plan.shortfall_lays == 6
    assert [(cut.code, cut.lays) for cut in plan.cuts] == [
        ("R-A", 6),
        ("R-B", 5),
        ("R-C", 4),
        ("R-D", 4),
    ]


def test_solver_end_loss_counts_against_remnant() -> None:
    plan = plan_cutting_stock(
        candidates(("R-A", "62"), ("R-B", "55"), ("R-C", "45"), ("R-D", "40")),
        Decimal(10),
        5,
        Decimal("0.5"),
    )
    assert plan.effective_lay_m == Decimal("10.5")
    assert plan.lays_planned == 5
    assert plan.stranded_m == 0
    assert plan.used_m == Decimal("52.5")


def test_solver_greedy_beyond_exact_limit_names_itself() -> None:
    many = [(f"R-{index:02d}", "S1", Decimal(35)) for index in range(25)]
    plan = plan_cutting_stock(many, Decimal(10), 10)
    assert plan.method == "best_fit_greedy"
    assert plan.lays_planned == 10
    assert len(plan.cuts) == 4
    assert plan.stranded_m == Decimal(15)


def test_solver_refuses_unusable_inputs() -> None:
    error = refused_call(plan_cutting_stock, candidates(("R-A", "50")), Decimal(0), 5)
    assert error.code == "out_of_range"
    error = refused_call(plan_cutting_stock, candidates(("R-A", "50")), Decimal(10), 0)
    assert error.code == "out_of_range"
    error = refused_call(
        plan_cutting_stock, candidates(("R-A", "50")), Decimal(10), 5, Decimal("-1")
    )
    assert error.code == "out_of_range"


def test_solver_rolls_shorter_than_one_lay_are_not_candidates() -> None:
    plan = plan_cutting_stock(candidates(("R-SHORT", "9"), ("R-A", "50")), Decimal(10), 5)
    assert [cut.code for cut in plan.cuts] == ["R-A"]
    assert plan.lays_planned == 5


def test_board_covered_plan(factory: Cli) -> None:
    make_roll(factory, "R-A", "62")
    make_roll(factory, "R-B", "55")
    make_roll(factory, "R-C", "45")
    make_roll(factory, "R-D", "40")
    payload = factory.ok(
        "fabric cutting-stock-plan",
        fabric_code="FAB-1",
        colour="navy",
        lay_length_m="10",
        lays_required=10,
    )
    assert payload["verdict"] == "covered"
    assert payload["method"] == "exact_search"
    assert payload["lays_planned"] == 10
    assert payload["candidate_rolls"] == 4
    assert payload["rolls_opened"] == 3
    assert payload["stranded_m"] == "0"
    assert payload["reusable_m"] == "62"
    assert payload["free_m"] == "202"
    assert payload["multi_lot"] is False
    assert [row["roll"] for row in payload["rolls"]] == ["R-A", "R-B", "R-C"]
    assert payload["rolls"][0]["remnant_state"] == "reusable"


def test_board_shortfall_is_negative_answer(factory: Cli) -> None:
    make_roll(factory, "R-A", "35")
    payload = factory.negative(
        "fabric cutting-stock-plan",
        fabric_code="FAB-1",
        colour="navy",
        lay_length_m="10",
        lays_required=5,
    )
    assert payload["verdict"] == "shortfall"
    assert payload["lays_planned"] == 3
    assert payload["shortfall_lays"] == 2
    assert payload["rolls"][0]["remnant_m"] == "5"
    assert payload["rolls"][0]["remnant_state"] == "stranded"


def test_board_fragmented_remnants_flagged(factory: Cli) -> None:
    make_roll(factory, "R-A", "19")
    make_roll(factory, "R-B", "19")
    make_roll(factory, "R-C", "19")
    payload = factory.negative(
        "fabric cutting-stock-plan",
        fabric_code="FAB-1",
        colour="navy",
        lay_length_m="10",
        lays_required=3,
    )
    assert payload["verdict"] == "fragmented_remnants"
    assert payload["lays_planned"] == 3
    assert payload["stranded_m"] == "27"
    assert payload["rolls_opened"] == 3


def test_board_held_metres_are_not_free(factory: Cli) -> None:
    make_roll(factory, "R-A", "100")
    factory.ok("reservation create", code="RES-1", po_id="PO-1", roll_id="R-A", metres="70")
    payload = factory.negative(
        "fabric cutting-stock-plan",
        fabric_code="FAB-1",
        colour="navy",
        lay_length_m="10",
        lays_required=5,
    )
    assert payload["verdict"] == "shortfall"
    assert payload["free_m"] == "30"
    assert payload["lays_planned"] == 3


def test_board_multi_lot_plan_is_named(factory: Cli) -> None:
    make_roll(factory, "R-A", "25", shade="S1")
    make_roll(factory, "R-B", "25", shade="S2")
    payload = factory.ok(
        "fabric cutting-stock-plan",
        fabric_code="FAB-1",
        colour="navy",
        lay_length_m="10",
        lays_required=4,
    )
    assert payload["verdict"] == "covered"
    assert payload["multi_lot"] is True
    assert payload["shade_lots"] == ["S1", "S2"]
    assert payload["stranded_m"] == "10"


def test_board_refuses_zero_lay(factory: Cli) -> None:
    payload = factory.unusable(
        "fabric cutting-stock-plan",
        fabric_code="FAB-1",
        colour="navy",
        lay_length_m="0",
        lays_required=5,
    )
    assert isinstance(payload, dict)
    assert payload["error"] == "out_of_range"
