"""Size-curve optimisation: history basis, demand simulation, grade checks."""

from __future__ import annotations

from fractions import Fraction
from itertools import product

import pytest
from tests.conftest import Cli

from stitchledger.domain_grading import propose_size_ratio


def seed_rules(factory: Cli) -> None:
    for size, chest in (("S", "96"), ("M", "100"), ("L", "104")):
        factory.grade_rule(
            size=size, measurement="chest", base_value=chest, grade_step="4", tolerance="0.5"
        )
        factory.grade_rule(
            size=size, measurement="length", base_value="70", grade_step="1", tolerance="2"
        )


def test_size_curve_from_order_history(factory: Cli) -> None:
    seed_rules(factory)
    # Seeded PO-1 matrix is S250/M500/L250: the history curve itself.
    curve = factory.ok("style size-curve", key="ST-100")
    assert curve["verdict"] == "consistent"
    assert curve["source"] == "history"
    assert curve["simulated"] is False
    assert curve["history_total"] == 1000
    assert curve["history_orders"] == 1
    assert curve["quantity"] == 1000
    assert curve["proposed_ratio"] == "S:250,M:500,L:250"
    assert curve["reduced_ratio"] == "S:1,M:2,L:1"
    assert curve["ratio_per_100"] == "S:25,M:50,L:25"
    assert curve["mismatch"] == "0.0000"
    # Equal split 334/333/333 wastes 84+167+83 against the curve.
    assert curve["baseline"] == "equal_split"
    assert curve["baseline_mismatch"] == "334.0000"
    assert curve["improvement"] == "334.0000"
    assert sum(row["share_bp"] for row in curve["rows"]) == 10_000
    assert curve["grade_issues"] == []


def test_size_curve_history_quantity_largest_remainder(factory: Cli) -> None:
    seed_rules(factory)
    curve = factory.ok("style size-curve", key="ST-100", quantity=999)
    # Exact shares 249.75/499.5/249.75; the two spare pieces go to the
    # largest remainders (S and L), never to the .5 remainder.
    assert curve["proposed_ratio"] == "S:250,M:499,L:250"
    assert [row["expected"] for row in curve["rows"]] == ["249.7500", "499.5000", "249.7500"]
    assert curve["leftover"] == "0.5000"
    assert curve["shortage"] == "0.5000"
    assert curve["mismatch"] == "1.0000"


def test_size_curve_demand_simulation_writes_nothing(factory: Cli) -> None:
    seed_rules(factory)
    curve = factory.ok(
        "style size-curve", key="ST-100", demand="S:100,M:100,L:400", quantity=600
    )
    assert curve["source"] == "demand"
    assert curve["simulated"] is True
    assert curve["proposed_ratio"] == "S:100,M:100,L:400"
    assert curve["mismatch"] == "0.0000"
    # Keeping the history ratio would cut 150/300/150: 250 leftover in
    # S/M and 250 short in L, all of it saved by re-curving.
    assert curve["baseline"] == "history_ratio"
    assert [row["baseline_allocated"] for row in curve["rows"]] == [150, 300, 150]
    assert curve["baseline_leftover"] == "250.0000"
    assert curve["baseline_shortage"] == "250.0000"
    assert curve["improvement"] == "500.0000"
    check = factory.ok("purchase-order matrix-check", key="PO-1")
    assert check["matrix_total"] == 1000
    assert check["balanced"] is True


@pytest.mark.parametrize(
    ("quantity", "ratio", "leftover", "shortage"),
    [(50, "S:15,M:35,L:0", "0.0000", "50.0000"), (120, "S:36,M:84,L:0", "20.0000", "0.0000")],
)
def test_size_curve_demand_quantity_bounds(
    factory: Cli, quantity: int, ratio: str, leftover: str, shortage: str
) -> None:
    seed_rules(factory)
    curve = factory.ok(
        "style size-curve", key="ST-100", demand="S:30,M:70", quantity=quantity
    )
    # A graded size with no stated demand is proposed at zero, and a
    # short run leaves no leftover while a long run leaves no shortage:
    # both bounds are the unavoidable |quantity - demand|.
    assert curve["proposed_ratio"] == ratio
    assert curve["leftover"] == leftover
    assert curve["shortage"] == shortage
    assert curve["zero_basis_sizes"] == ["L"]


def test_size_curve_grade_inconsistencies(factory: Cli) -> None:
    # Chest step disagrees on L (chart reads only the base row's step),
    # length has no L row, and the demand curve asks for ungraded XL.
    for size, chest, step in (("S", "96", "4"), ("M", "100", "4"), ("L", "104", "5")):
        factory.grade_rule(
            size=size, measurement="chest", base_value=chest, grade_step=step, tolerance="0.5"
        )
    for size in ("S", "M"):
        factory.grade_rule(
            size=size, measurement="length", base_value="70", grade_step="1", tolerance="2"
        )
    curve = factory.negative(
        "style size-curve", key="ST-100", demand="S:10,M:10,L:10,XL:10"
    )
    assert curve["verdict"] == "inconsistent"
    kinds = {issue["kind"] for issue in curve["grade_issues"]}
    assert kinds == {"inconsistent_grade_step", "size_set_mismatch", "ungraded_size"}
    assert curve["ungraded_sizes"] == ["XL"]
    # The curve is still proposed, exactly, despite the verdict.
    assert curve["proposed_ratio"] == "S:10,M:10,L:10,XL:10"


def test_size_curve_more_grade_inconsistencies(factory: Cli) -> None:
    seed_rules(factory)
    # Waist graded largest-first, and a sleeve measurement with no
    # base-size row to anchor on.
    for size, waist in (("L", "78"), ("M", "80"), ("S", "82")):
        factory.grade_rule(
            size=size, measurement="waist", base_value=waist, grade_step="2", tolerance="0.5"
        )
    for size in ("S", "L"):
        factory.grade_rule(
            size=size, measurement="sleeve", base_value="60", grade_step="1", tolerance="2"
        )
    curve = factory.negative("style size-curve", key="ST-100", quantity=100)
    kinds = {issue["kind"] for issue in curve["grade_issues"]}
    assert {"size_order_mismatch", "base_size_missing"} <= kinds
    assert sum(row["allocated"] for row in curve["rows"]) == 100


def test_size_curve_no_history_needs_demand(factory: Cli) -> None:
    factory.style("ST-200", name="Plain hoodie", category="knit_top")
    refused = factory.refused("style size-curve", key="ST-200")
    assert refused["error"] == "no_size_history"
    curve = factory.negative("style size-curve", key="ST-200", demand="S:5,M:5")
    assert curve["proposed_ratio"] == "S:5,M:5"
    assert {issue["kind"] for issue in curve["grade_issues"]} == {
        "no_grade_rules",
        "ungraded_size",
    }


def test_size_curve_refusals(factory: Cli) -> None:
    seed_rules(factory)
    bad = factory.refused(
        "style size-curve", key="ST-100", demand="S:0,M:0", expect=2
    )
    assert bad["error"] == "bad_demand"
    zero = factory.refused("style size-curve", key="ST-100", quantity=0, expect=2)
    assert zero["error"] == "out_of_range"


@pytest.mark.parametrize(
    ("weights", "quantity"),
    [([1, 2, 1], 7), ([3, 5, 7, 11], 13), ([30, 70], 50), ([5, 1, 9], 4), ([1, 1, 1], 10)],
)
def test_propose_size_ratio_is_brute_force_optimal(weights: list[int], quantity: int) -> None:
    # Oracle: enumerate every integer split of the run and confirm no
    # split beats the proposal on leftover plus shortage, against both
    # absolute stated demand and fractional history-share expectation.
    total = sum(weights)
    for expected in (
        [Fraction(weight) for weight in weights],
        [Fraction(quantity * weight, total) for weight in weights],
    ):
        allocated, leftover, shortage = propose_size_ratio(weights, quantity, expected)
        assert sum(allocated) == quantity
        best = min(
            sum(abs(Fraction(pieces) - want) for pieces, want in zip(split, expected, strict=True))
            for split in product(range(quantity + 1), repeat=len(weights))
            if sum(split) == quantity
        )
        assert leftover + shortage == best
