"""Supplier scorecard and board outcomes."""

from __future__ import annotations

from tests.conftest import Cli, fabric_roll, inspect_roll_ok


def lab_test(factory: Cli, code: str, roll_code: str, result: str) -> None:
    factory.create(
        "fabric-test",
        code,
        roll_id=roll_code,
        kind="shrinkage",
        result_value=result,
        limit_value="4",
    )
    factory.ok("fabric-test verdict", key=code)


def seed_acme(factory: Cli) -> None:
    for index in range(1, 5):
        fabric_roll(factory, f"R-A{index}", supplier="Acme Textiles")
    for index in range(1, 4):
        inspect_roll_ok(factory, code=f"R-A{index}")
    factory.ok(
        "fabric-roll inspect",
        key="R-A4",
        inspected_m="1500",
        points="2000",
        length_yards="1640",
        width_inches="71",
    )
    lab_test(factory, "FT-1", "R-A1", "-2")
    lab_test(factory, "FT-2", "R-A2", "-9")


def test_supplier_scorecard_quality_risk(factory: Cli) -> None:
    seed_acme(factory)
    supplier_scorecard_result = factory.refused(
        "fabric supplier-scorecard", supplier="Acme Textiles"
    )
    assert supplier_scorecard_result["verdict"] == "quality_risk"
    assert supplier_scorecard_result["rolls"] == 4
    assert supplier_scorecard_result["metres"] == "6000.00"
    assert supplier_scorecard_result["passed_rolls"] == 3
    assert supplier_scorecard_result["rejected_rolls"] == 1
    assert supplier_scorecard_result["rejection_rate_pct"] == "25.00"
    assert supplier_scorecard_result["avg_points_per_passed_roll"] == "30.00"
    assert supplier_scorecard_result["tests_passed"] == 1
    assert supplier_scorecard_result["tests_failed"] == 1


def test_supplier_board_ranks_worst_first(factory: Cli) -> None:
    seed_acme(factory)
    fabric_roll(factory, "R-B1", supplier="Beta Mills")
    inspect_roll_ok(factory, code="R-B1")
    board = factory.refused("fabric supplier-board")
    assert board["verdict"] == "risk_present"
    assert board["quality_risk_suppliers"] == ["Acme Textiles"]
    assert board["rows"][0]["supplier"] == "Acme Textiles"
    beta = next(row for row in board["rows"] if row["supplier"] == "Beta Mills")
    assert beta["verdict"] == "reliable"
    assert beta["rejection_rate_pct"] == "0.00"
    unspecified = next(row for row in board["rows"] if row["supplier"] == "unspecified")
    assert unspecified["awaiting_rolls"] == 1


def test_supplier_unknown_and_watch(factory: Cli) -> None:
    factory.refused("fabric supplier-scorecard", supplier="Ghost Ltd", error="unknown_supplier")
    fabric_roll(factory, "R-G1", supplier="Gamma Weaving")
    inspect_roll_ok(factory, code="R-G1")
    lab_test(factory, "FT-1", "R-G1", "-2")
    lab_test(factory, "FT-2", "R-G1", "-9")
    supplier_unknown_result = factory.ok("fabric supplier-scorecard", supplier="Gamma Weaving")
    assert supplier_unknown_result["verdict"] == "watch"
    assert supplier_unknown_result["tests_passed"] == 1
    assert supplier_unknown_result["tests_failed"] == 1
